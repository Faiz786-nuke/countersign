"""Tables."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, Integer, String, TypeDecorator, UniqueConstraint
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Stores UTC and always returns aware datetimes, including on SQLite, which drops the zone."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Refusing to store a datetime without a timezone")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    pass


class Rule(Base):
    __tablename__ = "rules"
    # AUTOINCREMENT: an id is never used twice, so a hit recorded against a deleted rule stays truthful.
    __table_args__ = {"sqlite_autoincrement": True}  # noqa: RUF012

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    condition: Mapped[str] = mapped_column(String(500))
    effect: Mapped[str] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_payer_time", "payer_id", "occurred_at"),
        Index("ix_payments_status_time", "case_status", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    #: Integer paise. Floats are not money. 64 bits, because 32 would stop at about 2.1 crore rupees.
    amount_minor: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"))
    channel: Mapped[str] = mapped_column(String(16))
    payment_mode: Mapped[int]
    gateway_bank: Mapped[int]
    browser: Mapped[int]
    payer_id: Mapped[str | None] = mapped_column(String(80))
    payee_id: Mapped[str | None] = mapped_column(String(80))
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    # What was decided, and from what, at the moment of scoring.
    payer_count_1h: Mapped[int]
    outcome: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    model_rank: Mapped[float]
    model_version: Mapped[str] = mapped_column(String(16))
    factors: Mapped[list[dict[str, Any]]] = mapped_column(JSON)

    # The case. Null when the payment passed and nobody has reported it since.
    case_status: Mapped[str | None] = mapped_column(String(20))
    case_note: Mapped[str | None] = mapped_column(String(500))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    hits: Mapped[list["RuleHit"]] = relationship(
        back_populates="payment", order_by="RuleHit.id", cascade="all, delete-orphan"
    )
    reports: Mapped[list["FraudReport"]] = relationship(
        back_populates="payment", order_by="FraudReport.id", cascade="all, delete-orphan"
    )


class RuleHit(Base):
    """A copy of the rule as it was when it matched. Later edits do not rewrite history."""

    __tablename__ = "rule_hits"

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[int] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(80))
    condition: Mapped[str] = mapped_column(String(500))
    effect: Mapped[str] = mapped_column(String(16))

    payment: Mapped[Payment] = relationship(back_populates="hits")


class FraudReport(Base):
    """Someone outside the desk (a customer, a bank, a merchant) saying that a payment was fraud."""

    __tablename__ = "fraud_reports"
    __table_args__ = (UniqueConstraint("payment_id", "reporter", name="uq_fraud_reports_payment_reporter"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), index=True)
    reporter: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    payment: Mapped[Payment] = relationship(back_populates="reports")


class Event(Base):
    """History of cases and rules. The database refuses to change or delete a row (migration 0003)."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_subject", "subject_type", "subject_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(16))
    subject_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Delivery(Base):
    """An alert that has to reach the webhook. See ``services/outbox.py``."""

    __tablename__ = "deliveries"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_deliveries_event"),
        Index("ix_deliveries_due", "delivered_at", "next_attempt_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    delivered_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    gave_up_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_error: Mapped[str | None] = mapped_column(String(200))
