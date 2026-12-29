"""Scoring payments: gather the facts, run the rules, rank with the model, apply the policy."""

import logging
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from countersign.config import Settings
from countersign.db.models import Event, Payment, Rule, RuleHit
from countersign.db.session import lock_payers
from countersign.domain.errors import Conflict, RuleError
from countersign.domain.policy import CaseStatus, Decision, Effect, decide
from countersign.domain.rules import Condition, Facts, compile_condition
from countersign.ml.features import RawFeatures
from countersign.ml.predictor import Assessment, Predictor
from countersign.observability import BROKEN_RULES, PAYMENTS
from countersign.services.outbox import enqueue
from countersign.services.schemas import PaymentFields, PaymentIn

log = logging.getLogger(__name__)

HOUR = timedelta(hours=1)
OUT_OF_ORDER = timedelta(minutes=5)
#: With the amount and the time, what makes two payments the same one.
REPEATED = ("channel", "payment_mode", "gateway_bank", "browser", "payer_id", "payee_id")
CHUNK = 500


@dataclass(frozen=True, slots=True)
class Scored:
    occurred_at: datetime
    payer_count_1h: int
    rules_checked: int
    hits: list[Rule]
    assessment: Assessment
    decision: Decision


def chunks[T](items: Sequence[T], size: int = CHUNK) -> Iterator[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


class ScoringService:
    def __init__(self, session: Session, predictor: Predictor, settings: Settings) -> None:
        self._session = session
        self._predictor = predictor
        self._settings = settings

    @property
    def review_threshold(self) -> float:
        return 1 - self._settings.review_budget

    def score(self, payments: Sequence[PaymentFields], *, to_save: bool = False) -> list[Scored]:
        """Score without saving anything. ``to_save`` also holds back other payments by the same payers."""
        times = [self._when(p) for p in payments]
        features: list[RawFeatures] = [
            {
                "amount": float(p.amount),
                "hour": t.astimezone(self._settings.tz).hour,
                "browser": p.browser,
                "channel": p.channel,
                "payment_mode": p.payment_mode,
                "gateway_bank": p.gateway_bank,
            }
            for p, t in zip(payments, times, strict=True)
        ]
        # The slow part comes first, so that the lock is held only for the counting and the saving.
        assessments = self._predictor.assess(features)
        if to_save:
            lock_payers(self._session, {p.payer_id for p in payments if p.payer_id})
        counts = self._payer_counts(payments, times)
        rules = self._active_rules()

        scored = []
        for raw, time, count, assessment in zip(features, times, counts, assessments, strict=True):
            facts: Facts = {**raw, "payer_count_1h": count}  # type: ignore[dict-item]
            hits = [rule for rule, condition in rules if condition.matches(facts)]
            decision = decide((Effect(r.effect) for r in hits), assessment.rank, self.review_threshold)
            scored.append(Scored(time, count, len(rules), hits, assessment, decision))
        return scored

    def record(self, payments: Sequence[PaymentIn]) -> list[Payment]:
        """Score and save. Ids that already exist raise :class:`Conflict`."""
        rows = [self._row(p, s) for p, s in zip(payments, self.score(payments, to_save=True), strict=True)]
        self._session.add_all(rows)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise Conflict("A payment with this id has already been recorded.") from exc
        events = [
            Event(
                subject_type="payment",
                subject_id=row.id,
                kind="flagged",
                detail={"outcome": row.outcome, "source": row.source},
            )
            for row in rows
            if row.case_status
        ]
        self._session.add_all(events)
        enqueue(self._session, events)
        self._session.commit()
        for row in rows:
            PAYMENTS.labels(row.outcome, row.source).inc()
        return rows

    def record_once(self, payment: PaymentIn) -> bool:
        """Record a payment, unless this very payment is already there. Returns whether it is new.

        A caller whose connection dropped cannot know whether the payment was saved. It can simply send it again.
        """
        if self._is_repeat(payment):
            return False
        try:
            self.record([payment])
        except Conflict:  # Saved by someone else since we looked.
            if self._is_repeat(payment):
                return False
            raise
        return True

    def _is_repeat(self, payment: PaymentIn) -> bool:
        saved = self._session.get(Payment, payment.id)
        if saved is None:
            return False
        same = all(getattr(saved, field) == getattr(payment, field) for field in REPEATED) and (
            saved.amount_minor == int(payment.amount * 100)
            and (payment.occurred_at is None or saved.occurred_at == self._when(payment))
        )
        if not same:
            raise Conflict("A different payment has already been recorded with this id.")
        return True

    def _row(self, payment: PaymentIn, scored: Scored) -> Payment:
        return Payment(
            id=payment.id,
            amount_minor=int(payment.amount * 100),
            channel=payment.channel,
            payment_mode=payment.payment_mode,
            gateway_bank=payment.gateway_bank,
            browser=payment.browser,
            payer_id=payment.payer_id,
            payee_id=payment.payee_id,
            occurred_at=scored.occurred_at,
            payer_count_1h=scored.payer_count_1h,
            outcome=scored.decision.outcome,
            source=scored.decision.source,
            model_rank=scored.assessment.rank,
            model_version=self._predictor.version,
            factors=[asdict(f) for f in scored.assessment.factors],
            case_status=CaseStatus.OPEN if scored.decision.opens_case else None,
            hits=[RuleHit(rule_id=r.id, name=r.name, condition=r.condition, effect=r.effect) for r in scored.hits],
        )

    def _when(self, payment: PaymentFields) -> datetime:
        when = payment.occurred_at or datetime.now(UTC)
        return (when.replace(tzinfo=self._settings.tz) if when.tzinfo is None else when).astimezone(UTC)

    def _active_rules(self) -> list[tuple[Rule, Condition]]:
        rules = self._session.scalars(select(Rule).where(Rule.enabled).order_by(Rule.id))
        usable = []
        for rule in rules:
            try:
                usable.append((rule, compile_condition(rule.condition)))
            except RuleError as exc:
                # Rules are checked when they are saved, so this means the language changed under an old rule. One bad
                # rule must not stop every payment, but someone has to know.
                BROKEN_RULES.inc()
                log.error("Skipped rule %d (%s), which cannot be read: %s", rule.id, rule.name, exc.detail)
        return usable

    def _payer_counts(self, payments: Sequence[PaymentFields], times: Sequence[datetime]) -> list[int]:
        """Payments by the same payer in the hour up to each payment, itself included.

        Saved payments dated slightly later count too. Payments that happen together do not always arrive in order, and
        the one that arrives last should still see the others.
        """
        payers = sorted({p.payer_id for p in payments if p.payer_id})
        saved: dict[str, list[datetime]] = defaultdict(list)
        arriving: dict[str, list[datetime]] = defaultdict(list)
        for some in chunks(payers):
            stored = self._session.execute(
                select(Payment.payer_id, Payment.occurred_at).where(
                    Payment.payer_id.in_(some),
                    Payment.occurred_at > min(times) - HOUR,
                    Payment.occurred_at <= max(times) + OUT_OF_ORDER,
                )
            )
            for payer, at in stored:
                if payer:
                    saved[payer].append(at)
        for payment, at in zip(payments, times, strict=True):
            if payment.payer_id:
                arriving[payment.payer_id].append(at)
        for seen in (*saved.values(), *arriving.values()):
            seen.sort()

        def between(seen: list[datetime], start: datetime, end: datetime) -> int:
            return bisect_right(seen, end) - bisect_right(seen, start)

        return [
            between(saved[p.payer_id], t - HOUR, t + OUT_OF_ORDER) + between(arriving[p.payer_id], t - HOUR, t)
            if p.payer_id
            else 1
            for p, t in zip(payments, times, strict=True)
        ]
