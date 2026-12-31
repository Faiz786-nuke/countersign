"""What goes in and out of the API. Validation happens here, once."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from countersign.domain.channels import Channel, normalise_channel
from countersign.domain.policy import CaseStatus, Effect, Outcome, Source

PaymentId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_.:\-]{1,64}$")]
PartyId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Code = Annotated[int, Field(ge=0, le=1_000_000)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


def _plausible(when: datetime) -> datetime:
    """One payment dated 2099 would move the overview, which counts back from the newest, away from all the others."""
    aware = when if when.tzinfo else when.replace(tzinfo=UTC)
    if when.year < 2000:
        raise ValueError("must be after the year 2000")
    if aware > datetime.now(UTC) + timedelta(days=1):
        raise ValueError("must not be in the future")
    return when


class PaymentFields(Strict):
    amount: Decimal = Field(gt=0, le=Decimal("10000000000"), decimal_places=2)
    channel: Annotated[Literal["web", "mobile", "other"], BeforeValidator(normalise_channel)]
    payment_mode: Code
    gateway_bank: Code
    browser: Code
    payer_id: PartyId | None = None
    payee_id: PartyId | None = None
    #: Without a zone this is read as local time in the configured timezone. Defaults to now.
    occurred_at: Annotated[datetime, AfterValidator(_plausible)] | None = None


class PaymentIn(PaymentFields):
    id: PaymentId


class HitOut(Out):
    rule_id: int
    name: str
    condition: str
    effect: Effect


class FactorOut(Out):
    field: str
    value: float | str
    typical: float | str
    share: float


class ScoreOut(Out):
    outcome: Outcome
    source: Source
    model_rank: float
    review_threshold: float
    payer_count_1h: int
    hits: list[HitOut]
    factors: list[FactorOut]
    #: How many rules were on, whether or not they matched.
    rules_checked: int


class PaymentSummary(Out):
    id: str
    amount: float
    channel: Channel
    occurred_at: datetime
    outcome: Outcome
    source: Source
    model_rank: float
    case_status: CaseStatus | None
    reason: str
    #: How many people have reported this payment as fraud.
    reports: int


class EventOut(Out):
    kind: str
    detail: dict[str, Any]
    at: datetime


class PaymentDetail(PaymentSummary):
    payment_mode: int
    gateway_bank: int
    browser: int
    payer_id: str | None
    payee_id: str | None
    payer_count_1h: int
    model_version: str
    case_note: str | None
    decided_at: datetime | None
    hits: list[HitOut]
    factors: list[FactorOut]
    events: list[EventOut]
    fraud_reports: list["ReportOut"]
    related: list[PaymentSummary]


class PaymentPage(Out):
    items: list[PaymentSummary]
    total: int


class ReportIn(Strict):
    payment_id: PaymentId
    reporter: PartyId
    details: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ReportOut(Out):
    id: int
    payment_id: str
    reporter: str
    details: str
    created_at: datetime


class ReportRow(ReportOut):
    """A report, and where its payment stands now."""

    payment: PaymentSummary


class ReportPage(Out):
    items: list[ReportRow]
    total: int
    #: Reports whose payment nobody has decided yet.
    waiting: int


class DecisionIn(Strict):
    decision: Literal["confirm_fraud", "release", "reopen"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class ImportProblem(Out):
    line: int
    message: str


class ImportResult(Out):
    accepted: int
    blocked: int
    review: int
    passed: int
    rejected: int
    problems: list[ImportProblem]


Condition = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
RuleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class RuleIn(Strict):
    name: RuleName
    condition: Condition
    effect: Effect
    enabled: bool = True


class RulePatch(Strict):
    name: RuleName | None = None
    condition: Condition | None = None
    effect: Effect | None = None
    enabled: bool | None = None
    #: The ``updated_at`` of the version being changed. If someone has changed the rule since, the answer is 409.
    seen: datetime | None = None


class RuleOut(Out):
    id: int
    name: str
    condition: str
    effect: Effect
    enabled: bool
    updated_at: datetime
    #: Payments it matched, and how the cases among them turned out.
    hits: int = 0
    open: int = 0
    confirmed: int = 0
    released: int = 0


class FieldOut(Out):
    name: str
    kind: str
    description: str
    example: str


class BacktestIn(Strict):
    condition: Annotated[str, StringConstraints(max_length=500)]


class BacktestOut(Out):
    matched: int
    total: int
    already_flagged: int
    confirmed_fraud: int
    confirmed_fraud_total: int
    sample: list[PaymentSummary]


class DayCount(Out):
    day: str
    total: int
    blocked: int
    review: int


class SourceQuality(Out):
    name: str
    flagged: int
    open: int
    confirmed: int
    released: int


class HourCount(Out):
    hour: int
    total: int
    flagged: int


class Detection(Out):
    """Flags compared with what people decided. A payment nobody has decided or reported is not counted as right."""

    caught: int
    false_alarms: int
    missed: int
    undecided: int
    passed: int


class Insights(Out):
    payments: int
    flagged: int
    open_cases: int
    open_amount: float
    confirmed_amount: float
    days: list[DayCount]
    hours: list[HourCount]
    sources: list[SourceQuality]
    detection: Detection


class BreakdownRow(Out):
    value: str | None
    payments: int
    flagged: int
    confirmed: int
    amount: float


class Breakdown(Out):
    rows: list[BreakdownRow]
    #: How many different values there are, of which ``rows`` holds the most flagged.
    groups: int


class Activity(Out):
    id: int
    kind: str
    subject_type: Literal["payment", "rule"]
    subject_id: str
    #: The rule's name, or nothing for a payment.
    name: str | None
    amount: float | None
    actor: str | None
    at: datetime


class Alert(Out):
    #: Grows with every alert, so a client can tell which ones it has already shown.
    id: int
    kind: Literal["flagged", "reported"]
    payment: PaymentSummary


class Me(Out):
    name: str
    can_change: bool


class Alerts(Out):
    open_cases: int
    waiting_reports: int
    latest: Alert | None
