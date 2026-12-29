"""Fraud reported from outside: by customers, banks or merchants.

A report is how the desk learns about fraud that passed. It never decides anything. It opens the case, or opens it
again, and a person takes it from there.
"""

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from countersign.db.models import Event, FraudReport, Payment
from countersign.domain.errors import Conflict, NotFound
from countersign.domain.policy import CaseStatus
from countersign.services.outbox import enqueue
from countersign.services.payments import summarise
from countersign.services.schemas import ReportIn, ReportOut, ReportPage, ReportRow


class ReportService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, data: ReportIn, *, actor: str = "analyst") -> ReportOut:
        if self._session.get(Payment, data.payment_id) is None:
            raise NotFound(f"There is no payment with the id {data.payment_id}.")
        report = FraudReport(**data.model_dump())
        self._session.add(report)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise Conflict(f"{data.reporter} has already reported this payment.") from exc

        # Open and confirmed cases stay as they are. The condition is in the UPDATE, so a decision made at the same
        # moment is not overwritten by a stale read.
        self._session.execute(
            update(Payment)
            .where(
                Payment.id == data.payment_id,
                Payment.case_status.is_(None) | (Payment.case_status == CaseStatus.RELEASED),
            )
            .values(case_status=CaseStatus.OPEN, case_note=None, decided_at=None)
        )
        detail = {"actor": actor, "reporter": data.reporter, "note": data.details}
        event = Event(subject_type="payment", subject_id=data.payment_id, kind="reported", detail=detail)
        self._session.add(event)
        enqueue(self._session, [event])
        self._session.commit()
        return ReportOut.model_validate(report)

    def list(self, *, waiting: bool, limit: int, offset: int) -> ReportPage:
        is_waiting = Payment.case_status == CaseStatus.OPEN
        count = select(func.count(FraudReport.id)).join(FraudReport.payment)
        still = self._session.scalar(count.where(is_waiting)) or 0
        rows = self._session.scalars(
            select(FraudReport)
            .join(FraudReport.payment)
            .where(*([is_waiting] if waiting else []))
            .options(
                selectinload(FraudReport.payment).selectinload(Payment.hits),
                selectinload(FraudReport.payment).selectinload(Payment.reports),
            )
            .order_by(FraudReport.id.desc())
            .limit(limit)
            .offset(offset)
        )
        total = still if waiting else self._session.scalar(count) or 0
        return ReportPage(items=[self._row(r) for r in rows], total=total, waiting=still)

    @staticmethod
    def _row(report: FraudReport) -> ReportRow:
        return ReportRow(**ReportOut.model_validate(report).model_dump(), payment=summarise(report.payment))
