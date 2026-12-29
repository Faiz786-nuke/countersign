"""Demo data, made from real rows of the hackathon dataset and scored by the real pipeline.

Dates are moved so the newest day is yesterday. Cases older than the last two days are closed using the
dataset's own fraud labels, and their history says so.

The sample is not a test of the model. It deliberately contains every known fraud and every very large payment,
and the final model was trained on those frauds. The figures on the Model page come from cross-validation.
"""

import logging
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from countersign.config import Settings
from countersign.db.models import FraudReport, Payment, Rule
from countersign.domain.policy import CaseStatus, Effect
from countersign.ml.dataset import load
from countersign.ml.predictor import Predictor
from countersign.services.payments import PaymentService
from countersign.services.reports import ReportService
from countersign.services.schemas import DecisionIn, PaymentIn, ReportIn, RuleIn
from countersign.services.scoring import ScoringService, chunks

log = logging.getLogger(__name__)

RULES = [
    RuleIn(name="Amount above 10 lakh", condition="amount > 1000000", effect=Effect.BLOCK),
    RuleIn(name="Large payment at night", condition="amount > 1000 and hour < 5", effect=Effect.REVIEW),
    RuleIn(
        name="Large payment, uncommon mode",
        condition="amount > 20000 and payment_mode in [3, 6, 7]",
        effect=Effect.REVIEW,
    ),
    RuleIn(name="Burst of payments", condition="payer_count_1h >= 4 and amount > 1000", effect=Effect.REVIEW),
    # From the prototype. Off, because a backtest shows it matches nearly everything.
    RuleIn(name="Unusual browser (prototype)", condition="browser > 5", effect=Effect.REVIEW, enabled=False),
]

#: Who the history names for decisions and reports that come from the dataset.
LABELLER = "dataset label"

#: A payer id with more payments than this in six days is a placeholder, not a person.
SHARED_ID = 200


def seed(session: Session, predictor: Predictor, settings: Settings, size: int = 6_000) -> int:
    if session.scalar(select(func.count()).select_from(Payment)):
        log.info("Payments already exist, leaving them alone")
        return 0
    if not session.scalar(select(func.count()).select_from(Rule)):
        session.add_all(Rule(**r.model_dump()) for r in RULES)
        session.commit()

    data = load(settings.dataset_path)
    # Whole payers, not single payments, so bursts by one payer survive the sampling. The exception is ids that
    # stand for many people at once (one of them covers most of the dataset): from those, take single
    # payments and record the payer as unknown, or the burst rule would fire on all of them.
    share = size / len(data)
    rng = np.random.default_rng(7)
    shared = data.groupby("payer_id")["id"].transform("size") > SHARED_ID
    payers = data.loc[~shared, "payer_id"].unique()
    whole = data["payer_id"].isin(rng.choice(payers, round(len(payers) * share), replace=False))
    fraud_payers = data["payer_id"].isin(data.loc[data["is_fraud"] == 1, "payer_id"]) & ~shared
    single = shared & (rng.random(len(data)) < share)
    notable = (data["is_fraud"] == 1) | (data["amount"] > 1_000_000)
    sample = data.assign(shared=shared)[whole | fraud_payers | single | notable].sort_values("occurred_at")

    yesterday = datetime.now(settings.tz).date() - timedelta(days=1)
    shift = timedelta(days=(yesterday - sample["occurred_at"].max().date()).days)
    payments = [
        PaymentIn(
            id=row.id.replace("ANON_", "PAY-"),
            amount=round(row.amount, 2),
            channel=row.channel,
            payment_mode=row.payment_mode,
            gateway_bank=row.gateway_bank,
            browser=row.browser,
            payer_id=None if row.shared else row.payer_id[:12],
            payee_id=row.payee_id.replace("ANON_", "MER-"),
            occurred_at=(row.occurred_at + shift).to_pydatetime(),
        )
        for row in sample.itertuples()
    ]
    scoring = ScoringService(session, predictor, settings)
    for batch in chunks(payments, 2_000):
        scoring.record(batch)

    frauds = {i.replace("ANON_", "PAY-") for i in sample.loc[sample["is_fraud"] == 1, "id"]}
    cutoff = datetime.combine(yesterday - timedelta(days=1), datetime.min.time(), tzinfo=settings.tz)
    old = session.scalars(
        select(Payment.id).where(Payment.case_status == CaseStatus.OPEN, Payment.occurred_at < cutoff)
    ).all()
    cases = PaymentService(session)
    for payment_id in old:
        verdict = DecisionIn(decision="confirm_fraud" if payment_id in frauds else "release")
        cases.decide(payment_id, verdict, actor=LABELLER)
    return len(payments)


def seed_reports(session: Session, settings: Settings) -> int:
    """File a report for each demo payment that the dataset labels as fraud, unless there are reports already."""
    if session.scalar(select(func.count()).select_from(FraudReport)):
        return 0
    data = load(settings.dataset_path)
    labelled = [i.replace("ANON_", "PAY-") for i in data.loc[data["is_fraud"] == 1, "id"]]
    present = session.scalars(select(Payment.id).where(Payment.id.in_(labelled)).order_by(Payment.occurred_at)).all()
    reports = ReportService(session)
    for payment_id in present:
        details = "This payment is marked as fraud in the hackathon dataset."
        reports.create(ReportIn(payment_id=payment_id, reporter=LABELLER.capitalize(), details=details), actor=LABELLER)
    return len(present)
