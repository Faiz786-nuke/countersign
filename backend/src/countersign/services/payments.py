"""Reading payments and working cases."""

from typing import Literal

from sqlalchemy import CursorResult, case, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from countersign.db.models import Event, Payment, utcnow
from countersign.domain.errors import Conflict, InvalidInput, NotFound
from countersign.domain.policy import CaseStatus, Outcome, Source
from countersign.services.schemas import (
    DecisionIn,
    EventOut,
    FactorOut,
    HitOut,
    PaymentDetail,
    PaymentPage,
    PaymentSummary,
    ReportOut,
)

type StatusFilter = Literal["open", "confirmed_fraud", "released", "all"]
type Sort = Literal["risk", "newest", "amount"]

FIELD_NAMES = {
    "amount": "amount",
    "hour": "time of day",
    "browser": "browser",
    "channel": "channel",
    "payment_mode": "payment mode",
    "gateway_bank": "bank",
}


def reason(payment: Payment) -> str:
    """One line saying why the payment stands where it does."""
    if payment.source == Source.RULE:
        order = {"block": 0, "allow": 1, "review": 2}
        return min(payment.hits, key=lambda h: (order[h.effect], h.id)).name
    if payment.source == Source.MODEL:
        names = [FIELD_NAMES[f["field"]] for f in payment.factors[:2]]
        return f"Unusual {' and '.join(names)}" if names else "Unusual combination of details"
    if payment.reports:
        return f"Passed, then reported by {payment.reports[0].reporter}"
    return "Nothing unusual found"


def summarise(payment: Payment) -> PaymentSummary:
    return PaymentSummary.model_validate(_common(payment))


def _common(payment: Payment) -> dict[str, object]:
    return {
        "id": payment.id,
        "amount": payment.amount_minor / 100,
        "channel": payment.channel,
        "occurred_at": payment.occurred_at,
        "outcome": payment.outcome,
        "source": payment.source,
        "model_rank": payment.model_rank,
        "case_status": payment.case_status,
        "reason": reason(payment),
        "reports": len(payment.reports),
    }


#: What a summary needs, loaded up front.
WITH_REASON = (selectinload(Payment.hits), selectinload(Payment.reports))


class PaymentService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list(self, status: StatusFilter, sort: Sort, query: str | None, limit: int, offset: int) -> PaymentPage:
        where = []
        if status != "all":
            where.append(Payment.case_status == status)
        if query:
            term = query.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
            like = f"%{term}%"
            where.append(or_(*(c.ilike(like, escape="\\") for c in (Payment.id, Payment.payer_id, Payment.payee_id))))
        order = {
            "risk": (
                # A person saying it was fraud outranks anything the model thinks.
                case((Payment.outcome == Outcome.BLOCKED, 0), (Payment.reports.any(), 1), else_=2),
                Payment.model_rank.desc(),
            ),
            "newest": (Payment.occurred_at.desc(),),
            "amount": (Payment.amount_minor.desc(),),
        }[sort]
        total = self._session.scalar(select(func.count()).select_from(Payment).where(*where)) or 0
        rows = self._session.scalars(
            select(Payment).where(*where).options(*WITH_REASON).order_by(*order, Payment.id).limit(limit).offset(offset)
        )
        return PaymentPage(items=[summarise(p) for p in rows], total=total)

    def get(self, payment_id: str) -> PaymentDetail:
        payment = self._session.get(Payment, payment_id, options=WITH_REASON, populate_existing=True)
        if payment is None:
            raise NotFound(f"There is no payment with the id {payment_id}.")
        events = self._session.scalars(
            select(Event).where(Event.subject_type == "payment", Event.subject_id == payment_id).order_by(Event.id)
        )
        related: list[Payment] = []
        if payment.payer_id:
            related = list(
                self._session.scalars(
                    select(Payment)
                    .where(Payment.payer_id == payment.payer_id, Payment.id != payment.id)
                    .options(*WITH_REASON)
                    .order_by(Payment.occurred_at.desc())
                    .limit(6)
                )
            )
        return PaymentDetail.model_validate(
            {
                **_common(payment),
                "payment_mode": payment.payment_mode,
                "gateway_bank": payment.gateway_bank,
                "browser": payment.browser,
                "payer_id": payment.payer_id,
                "payee_id": payment.payee_id,
                "payer_count_1h": payment.payer_count_1h,
                "model_version": payment.model_version,
                "case_note": payment.case_note,
                "decided_at": payment.decided_at,
                "hits": [HitOut.model_validate(h) for h in payment.hits],
                "factors": [FactorOut.model_validate(f) for f in payment.factors],
                "events": [EventOut.model_validate(e) for e in events],
                "fraud_reports": [ReportOut.model_validate(r) for r in payment.reports],
                "related": [summarise(p) for p in related],
            }
        )

    def decide(self, payment_id: str, decision: DecisionIn, *, actor: str = "analyst") -> PaymentDetail:
        payment = self._session.get(Payment, payment_id)
        if payment is None:
            raise NotFound(f"There is no payment with the id {payment_id}.")
        if payment.case_status is None:
            raise InvalidInput(
                "This payment passed, so there is no case to decide. Report it if you think it was fraud."
            )

        reopening = decision.decision == "reopen"
        target = {
            "confirm_fraud": CaseStatus.CONFIRMED_FRAUD,
            "release": CaseStatus.RELEASED,
            "reopen": CaseStatus.OPEN,
        }[decision.decision]
        expected = Payment.case_status != CaseStatus.OPEN if reopening else Payment.case_status == CaseStatus.OPEN
        # The status check is part of the UPDATE, so of two people deciding at once only one can win.
        result = self._session.execute(
            update(Payment)
            .where(Payment.id == payment_id, expected)
            .values(
                case_status=target,
                case_note=None if reopening else decision.note or None,
                decided_at=None if reopening else utcnow(),
            )
        )
        assert isinstance(result, CursorResult)  # noqa: S101
        if result.rowcount == 0:
            self._session.rollback()
            raise Conflict("This case is already open." if reopening else "Someone has already decided this case.")
        detail = {"actor": actor} | ({"note": decision.note} if decision.note else {})
        self._session.add(Event(subject_type="payment", subject_id=payment_id, kind=decision.decision, detail=detail))
        self._session.commit()
        return self.get(payment_id)
