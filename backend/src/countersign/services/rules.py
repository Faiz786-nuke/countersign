"""Managing rules, and trying them out before they go live."""

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import FunctionFilter

from countersign.config import Settings
from countersign.db.models import Event, Payment, Rule, RuleHit
from countersign.db.session import begin_write
from countersign.domain.errors import Conflict, NotFound
from countersign.domain.policy import CaseStatus, Outcome
from countersign.domain.rules import Facts, compile_condition
from countersign.services.payments import WITH_REASON, summarise
from countersign.services.schemas import BacktestOut, RuleIn, RuleOut, RulePatch

BACKTEST_LIMIT = 20_000
SAMPLE = 5


class RuleService:
    def __init__(self, session: Session, settings: Settings, actor: str = "analyst") -> None:
        self._session = session
        self._settings = settings
        self._actor = actor

    def list(self) -> list[RuleOut]:
        return [self._out(row) for row in self._session.execute(self._with_results().order_by(Rule.id))]

    def create(self, data: RuleIn) -> RuleOut:
        compile_condition(data.condition)
        rule = Rule(**data.model_dump())
        self._session.add(rule)
        self._session.flush()
        self._log(rule, "created", data.model_dump(mode="json"))
        return RuleOut.model_validate(rule)

    def update(self, rule_id: int, patch: RulePatch) -> RuleOut:
        rule = self._find(rule_id, for_update=True)
        if patch.seen and patch.seen != rule.updated_at:
            raise Conflict("Someone changed this rule after you opened it. Close this and look at their version first.")
        wanted = patch.model_dump(mode="json", exclude_none=True, exclude={"seen"})
        changes = {k: v for k, v in wanted.items() if getattr(rule, k) != v}
        if "condition" in changes:
            compile_condition(changes["condition"])
        if changes:
            before = {k: getattr(rule, k) for k in changes}
            for key, value in changes.items():
                setattr(rule, key, value)
            self._log(rule, "updated", {"from": before, "to": changes})
        return self._out(self._session.execute(self._with_results().where(Rule.id == rule_id)).one())

    def delete(self, rule_id: int) -> None:
        rule = self._find(rule_id)
        self._session.delete(rule)
        self._log(rule, "deleted", {"name": rule.name, "condition": rule.condition, "effect": rule.effect})

    def backtest(self, source: str) -> BacktestOut:
        """Run a condition over the stored payments without changing any of them."""
        condition = compile_condition(source)
        total = matched = flagged = fraud = fraud_total = 0
        sample: list[str] = []
        columns = (
            Payment.id,
            Payment.amount_minor,
            Payment.occurred_at,
            Payment.browser,
            Payment.channel,
            Payment.payment_mode,
            Payment.gateway_bank,
            Payment.payer_count_1h,
            Payment.case_status,
            Payment.outcome,
        )
        recent = select(*columns).order_by(Payment.occurred_at.desc()).limit(BACKTEST_LIMIT)
        for row in self._session.execute(recent):
            total += 1
            is_fraud = row.case_status == CaseStatus.CONFIRMED_FRAUD
            fraud_total += is_fraud
            facts: Facts = {
                "amount": row.amount_minor / 100,
                "hour": row.occurred_at.astimezone(self._settings.tz).hour,
                "browser": row.browser,
                "channel": row.channel,
                "payment_mode": row.payment_mode,
                "gateway_bank": row.gateway_bank,
                "payer_count_1h": row.payer_count_1h,
            }
            if condition.matches(facts):
                matched += 1
                flagged += row.outcome != Outcome.PASSED
                fraud += is_fraud
                if len(sample) < SAMPLE:
                    sample.append(row.id)
        examples = self._session.scalars(
            select(Payment).where(Payment.id.in_(sample)).options(*WITH_REASON).order_by(Payment.occurred_at.desc())
        )
        return BacktestOut(
            matched=matched,
            total=total,
            already_flagged=flagged,
            confirmed_fraud=fraud,
            confirmed_fraud_total=fraud_total,
            sample=[summarise(p) for p in examples],
        )

    def _find(self, rule_id: int, *, for_update: bool = False) -> Rule:
        if for_update:
            begin_write(self._session)
        rule = self._session.get(Rule, rule_id, with_for_update=for_update)
        if rule is None:
            raise NotFound("This rule no longer exists.")
        return rule

    def _log(self, rule: Rule, kind: str, detail: dict[str, object]) -> None:
        self._session.add(
            Event(subject_type="rule", subject_id=str(rule.id), kind=kind, detail={**detail, "actor": self._actor})
        )
        self._session.commit()

    @staticmethod
    def _with_results() -> Select[Rule, int, int, int, int]:
        def cases(status: CaseStatus) -> FunctionFilter[int]:
            return func.count(Payment.id).filter(Payment.case_status == status)

        return (
            select(
                Rule,
                func.count(RuleHit.id),
                cases(CaseStatus.OPEN),
                cases(CaseStatus.CONFIRMED_FRAUD),
                cases(CaseStatus.RELEASED),
            )
            .outerjoin(RuleHit, RuleHit.rule_id == Rule.id)
            .outerjoin(Payment, Payment.id == RuleHit.payment_id)
            .group_by(Rule.id)
        )

    @staticmethod
    def _out(row: Row[Rule, int, int, int, int]) -> RuleOut:
        rule, hits, still_open, confirmed, released = row
        results = {"hits": hits, "open": still_open, "confirmed": confirmed, "released": released}
        return RuleOut.model_validate(rule).model_copy(update=results)
