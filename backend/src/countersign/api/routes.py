"""HTTP endpoints. They translate between HTTP and the services, and decide nothing themselves."""

from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Query, Request, Response, UploadFile
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select

from countersign.api.auth import VISITOR
from countersign.api.deps import (
    AccountDep,
    ActorDep,
    ImportsDep,
    PaymentsDep,
    PredictorDep,
    ReportsDep,
    RulesDep,
    ScoringDep,
    SessionDep,
    SettingsDep,
)
from countersign.db.models import Delivery, Payment
from countersign.domain.errors import InvalidInput
from countersign.domain.policy import CaseStatus
from countersign.domain.rules import FIELDS
from countersign.observability import OPEN_CASES, WAITING_WEBHOOKS
from countersign.services import insights
from countersign.services.payments import Sort, StatusFilter
from countersign.services.schemas import (
    Activity,
    Alerts,
    BacktestIn,
    BacktestOut,
    Breakdown,
    DecisionIn,
    FactorOut,
    FieldOut,
    HitOut,
    ImportResult,
    Insights,
    Me,
    PaymentDetail,
    PaymentFields,
    PaymentIn,
    PaymentPage,
    ReportIn,
    ReportOut,
    ReportPage,
    RuleIn,
    RuleOut,
    RulePatch,
    ScoreOut,
)

router = APIRouter(prefix="/api/v1")
metrics = APIRouter()

#: What the id column can hold.
RuleId = Annotated[int, Path(ge=1, le=2**31 - 1)]
Offset = Annotated[int, Query(ge=0, le=10_000_000)]


@router.get("/health/live", tags=["system"])
def live() -> dict[str, str]:
    """Is the process answering? If not, restart it. Does not touch the database, which a restart would not fix."""
    return {"status": "ok"}


@router.get("/health", tags=["system"])
def health(session: SessionDep, predictor: PredictorDep) -> dict[str, str]:
    """Can it do its work? If not, send traffic elsewhere until it can."""
    session.execute(select(Payment.id).limit(1))
    return {"status": "ok", "model": predictor.version}


@router.get("/me", tags=["system"])
def me(account: AccountDep) -> Me:
    """Who is asking, so that a client can leave out what they may not do."""
    return Me(name=account.name, can_change=account is not VISITOR)


@metrics.get("/metrics", include_in_schema=False)
def prometheus(session: SessionDep) -> Response:
    is_open = Payment.case_status == CaseStatus.OPEN
    waiting = Delivery.delivered_at.is_(None) & Delivery.gave_up_at.is_(None)
    OPEN_CASES.set(session.scalar(select(func.count(Payment.id)).where(is_open)) or 0)
    WAITING_WEBHOOKS.set(session.scalar(select(func.count(Delivery.id)).where(waiting)) or 0)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.post("/payments", status_code=201, tags=["payments"])
def record_payment(payment: PaymentIn, scoring: ScoringDep, payments: PaymentsDep, response: Response) -> PaymentDetail:
    """Score a payment, save it, and open a case if it is flagged.

    Safe to repeat. Sending the same payment again answers 200 with the first decision. Sending different details
    under an id that is taken answers 409.
    """
    if not scoring.record_once(payment):
        response.status_code = 200
    return payments.get(payment.id)


@router.post("/payments/preview", tags=["payments"])
def preview_payment(payment: PaymentFields, scoring: ScoringDep) -> ScoreOut:
    """Score a payment without saving it."""
    [scored] = scoring.score([payment])
    return ScoreOut(
        outcome=scored.decision.outcome,
        source=scored.decision.source,
        model_rank=scored.assessment.rank,
        review_threshold=scoring.review_threshold,
        payer_count_1h=scored.payer_count_1h,
        hits=[
            HitOut.model_validate({"rule_id": r.id, "name": r.name, "condition": r.condition, "effect": r.effect})
            for r in scored.hits
        ],
        factors=[FactorOut.model_validate(asdict(f)) for f in scored.assessment.factors],
        rules_checked=scored.rules_checked,
    )


@router.post("/payments/import", tags=["payments"])
def import_payments(file: UploadFile, imports: ImportsDep, settings: SettingsDep) -> ImportResult:
    """Score and save a CSV. Good rows are saved even if others are rejected."""
    content = file.file.read(settings.import_max_bytes + 1)
    if len(content) > settings.import_max_bytes:
        raise InvalidInput(f"The file is larger than {settings.import_max_bytes // 1_000_000} MB.")
    return imports.run(content)


@router.get("/payments", tags=["payments"])
def list_payments(
    payments: PaymentsDep,
    status: StatusFilter = "open",
    sort: Sort = "risk",
    q: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Offset = 0,
) -> PaymentPage:
    return payments.list(status, sort, q.strip() if q else None, limit, offset)


@router.get("/payments/{payment_id}", tags=["payments"])
def get_payment(payment_id: str, payments: PaymentsDep) -> PaymentDetail:
    return payments.get(payment_id)


@router.post("/payments/{payment_id}/decision", tags=["payments"])
def decide_case(payment_id: str, decision: DecisionIn, payments: PaymentsDep, actor: ActorDep) -> PaymentDetail:
    return payments.decide(payment_id, decision, actor=actor)


@router.post("/reports", status_code=201, tags=["reports"])
def report_fraud(report: ReportIn, reports: ReportsDep, account: AccountDep) -> ReportOut:
    """Say that a recorded payment was fraud. Opens a case if there is none, or if it had been released.

    A partner account always reports under its own name, whatever ``reporter`` says.
    """
    if account.partner:
        report = report.model_copy(update={"reporter": account.name})
    return reports.create(report, actor=account.name)


@router.get("/reports", tags=["reports"])
def list_reports(
    reports: ReportsDep,
    waiting: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Offset = 0,
) -> ReportPage:
    return reports.list(waiting=waiting, limit=limit, offset=offset)


@router.get("/rules", tags=["rules"])
def list_rules(rules: RulesDep) -> list[RuleOut]:
    return rules.list()


@router.get("/rules/fields", tags=["rules"])
def rule_fields() -> list[FieldOut]:
    return [FieldOut.model_validate(f) for f in FIELDS.values()]


@router.post("/rules/backtest", tags=["rules"])
def backtest_rule(body: BacktestIn, rules: RulesDep) -> BacktestOut:
    """Show what a condition would have matched, without saving it."""
    return rules.backtest(body.condition)


@router.post("/rules", status_code=201, tags=["rules"])
def create_rule(rule: RuleIn, rules: RulesDep) -> RuleOut:
    return rules.create(rule)


@router.patch("/rules/{rule_id}", tags=["rules"])
def update_rule(rule_id: RuleId, patch: RulePatch, rules: RulesDep) -> RuleOut:
    return rules.update(rule_id, patch)


@router.delete("/rules/{rule_id}", status_code=204, tags=["rules"])
def delete_rule(rule_id: RuleId, rules: RulesDep) -> None:
    rules.delete(rule_id)


@router.get("/insights", tags=["insights"])
def get_insights(session: SessionDep, settings: SettingsDep, days: Annotated[int, Query(ge=1, le=90)] = 7) -> Insights:
    return insights.build(session, settings, days)


@router.get("/insights/breakdown", tags=["insights"])
def get_breakdown(
    session: SessionDep,
    settings: SettingsDep,
    by: insights.Dimension = "channel",
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> Breakdown:
    """The values of one field that attract the most flags."""
    return insights.breakdown(session, settings, by, days)


@router.get("/activity", tags=["insights"])
def get_activity(
    session: SessionDep,
    subject: Literal["payment", "rule"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> list[Activity]:
    return insights.activity(session, subject, limit)


@router.get("/alerts", tags=["insights"])
def get_alerts(session: SessionDep) -> Alerts:
    """Counts for the menu, and the newest case, so that a client can announce it."""
    return insights.alerts(session)


@router.get("/model", tags=["model"])
def get_model(request: Request, predictor: PredictorDep, settings: SettingsDep) -> dict[str, Any]:
    """The model card."""
    public = {k: v for k, v in predictor.metadata.items() if k != "sha256"}
    return {**public, "review_budget": settings.review_budget}
