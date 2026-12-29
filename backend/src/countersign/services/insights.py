"""Numbers for the overview page, and the alerts every page watches for."""

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from countersign.config import Settings
from countersign.db.models import Event, FraudReport, Payment, Rule
from countersign.domain.policy import CaseStatus, Outcome, Source
from countersign.services.payments import WITH_REASON, summarise
from countersign.services.schemas import (
    Activity,
    Alert,
    Alerts,
    Breakdown,
    BreakdownRow,
    DayCount,
    Detection,
    HourCount,
    Insights,
    SourceQuality,
)

type Dimension = Literal["channel", "payment_mode", "gateway_bank", "browser", "payer_id", "payee_id"]

MODEL_NAME = "Ranking model"
REPORT_NAME = "Fraud reports"
BREAKDOWN_ROWS = 6


def _window(session: Session, settings: Settings, days: int) -> tuple[date, date, datetime] | None:
    """The last ``days`` local days that have data, counted back from the newest payment."""
    oldest, newest = session.execute(select(func.min(Payment.occurred_at), func.max(Payment.occurred_at))).one()
    if newest is None:
        return None
    last = newest.astimezone(settings.tz).date()
    first = max(last - timedelta(days=days - 1), oldest.astimezone(settings.tz).date())
    return first, last, datetime.combine(first, time.min, tzinfo=settings.tz)


def _sources(payment: Payment) -> set[str]:
    """What opened the case."""
    if payment.outcome == Outcome.PASSED:
        return {REPORT_NAME}
    if payment.source == Source.MODEL:
        return {MODEL_NAME}
    return {h.name for h in payment.hits if h.effect != "allow"}


def build(session: Session, settings: Settings, days: int) -> Insights:
    window = _window(session, settings, days)
    if window is None:
        return Insights(
            payments=0,
            flagged=0,
            open_cases=0,
            open_amount=0,
            confirmed_amount=0,
            days=[],
            hours=[],
            sources=[],
            detection=Detection(caught=0, false_alarms=0, missed=0, undecided=0, passed=0),
        )
    first, last, since = window

    totals: Counter[str] = Counter()
    hours: Counter[int] = Counter()
    for (at,) in session.execute(select(Payment.occurred_at).where(Payment.occurred_at >= since)):
        local = at.astimezone(settings.tz)
        totals[local.date().isoformat()] += 1
        hours[local.hour] += 1

    cases = session.scalars(
        select(Payment).where(Payment.occurred_at >= since, Payment.case_status.is_not(None)).options(*WITH_REASON)
    ).all()
    outcomes: Counter[tuple[str, str]] = Counter()
    flagged_hours: Counter[int] = Counter()
    sources: dict[str, Counter[str]] = defaultdict(Counter)
    amounts: Counter[str] = Counter()
    results: Counter[tuple[bool, str]] = Counter()
    for payment in cases:
        status = payment.case_status or ""
        flagged = payment.outcome != Outcome.PASSED
        local = payment.occurred_at.astimezone(settings.tz)
        results[flagged, status] += 1
        amounts[status] += payment.amount_minor
        if flagged:
            outcomes[local.date().isoformat(), payment.outcome] += 1
            flagged_hours[local.hour] += 1
        for name in _sources(payment):
            sources[name][status] += 1

    payments = totals.total()
    flagged_count = flagged_hours.total()
    calendar = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
    return Insights(
        payments=payments,
        flagged=flagged_count,
        open_cases=sum(p.case_status == CaseStatus.OPEN for p in cases),
        open_amount=amounts[CaseStatus.OPEN] / 100,
        confirmed_amount=amounts[CaseStatus.CONFIRMED_FRAUD] / 100,
        days=[
            DayCount(
                day=day,
                total=totals[day],
                blocked=outcomes[day, Outcome.BLOCKED],
                review=outcomes[day, Outcome.REVIEW],
            )
            for day in calendar
        ],
        hours=[HourCount(hour=h, total=hours[h], flagged=flagged_hours[h]) for h in range(24)],
        sources=sorted(
            (
                SourceQuality(
                    name=name,
                    flagged=count.total(),
                    open=count[CaseStatus.OPEN],
                    confirmed=count[CaseStatus.CONFIRMED_FRAUD],
                    released=count[CaseStatus.RELEASED],
                )
                for name, count in sources.items()
            ),
            key=lambda s: (-s.flagged, s.name),
        ),
        detection=Detection(
            caught=results[True, CaseStatus.CONFIRMED_FRAUD],
            false_alarms=results[True, CaseStatus.RELEASED],
            missed=results[False, CaseStatus.CONFIRMED_FRAUD],
            undecided=results[True, CaseStatus.OPEN],
            passed=payments - flagged_count,
        ),
    )


def breakdown(session: Session, settings: Settings, by: Dimension, days: int) -> Breakdown:
    """Where flags concentrate, by one property of the payment."""
    window = _window(session, settings, days)
    if window is None:
        return Breakdown(rows=[], groups=0)
    column = getattr(Payment, by)
    count = func.count(Payment.id)
    flagged = count.filter(Payment.outcome != Outcome.PASSED)
    confirmed = count.filter(Payment.case_status == CaseStatus.CONFIRMED_FRAUD)
    grouped = (
        select(column, count, flagged, confirmed, func.sum(Payment.amount_minor))
        .where(Payment.occurred_at >= window[2])
        .group_by(column)
    )
    rows = session.execute(grouped.order_by(flagged.desc(), count.desc(), column).limit(BREAKDOWN_ROWS))
    return Breakdown(
        rows=[
            BreakdownRow(
                value=None if value is None else str(value),
                payments=n,
                flagged=hit,
                confirmed=bad,
                amount=float(total) / 100,
            )
            for value, n, hit, bad, total in rows
        ],
        groups=session.scalar(select(func.count()).select_from(grouped.subquery())) or 0,
    )


def activity(session: Session, subject: Literal["payment", "rule"] | None, limit: int) -> list[Activity]:
    """What people did, newest first. Automatic flags are left out: the queue already shows those."""
    where = [Event.kind != "flagged"] + ([Event.subject_type == subject] if subject else [])
    events = session.scalars(select(Event).where(*where).order_by(Event.id.desc()).limit(limit)).all()
    ids = {e.subject_id for e in events if e.subject_type == "payment"}
    found = session.execute(select(Payment.id, Payment.amount_minor).where(Payment.id.in_(ids)))
    amounts = {payment_id: minor for payment_id, minor in found}
    names = {str(rule_id): name for rule_id, name in session.execute(select(Rule.id, Rule.name))}
    return [
        Activity.model_validate(
            {
                "id": e.id,
                "kind": e.kind,
                "subject_type": e.subject_type,
                "subject_id": e.subject_id,
                "name": (e.detail.get("name") or names.get(e.subject_id)) if e.subject_type == "rule" else None,
                "amount": amounts[e.subject_id] / 100 if e.subject_id in amounts else None,
                "actor": e.detail.get("reporter") or e.detail.get("actor"),
                "at": e.at,
            }
        )
        for e in events
    ]


def alerts(session: Session) -> Alerts:
    """Small enough to ask for every few seconds."""
    is_open = Payment.case_status == CaseStatus.OPEN
    event = session.scalar(
        select(Event).where(Event.kind.in_(("flagged", "reported"))).order_by(Event.id.desc()).limit(1)
    )
    payment = session.get(Payment, event.subject_id, options=WITH_REASON) if event else None
    return Alerts(
        open_cases=session.scalar(select(func.count()).select_from(Payment).where(is_open)) or 0,
        waiting_reports=session.scalar(
            select(func.count(FraudReport.id)).join(FraudReport.payment).where(is_open),
        )
        or 0,
        latest=Alert.model_validate({"id": event.id, "kind": event.kind, "payment": summarise(payment)})
        if event and payment
        else None,
    )
