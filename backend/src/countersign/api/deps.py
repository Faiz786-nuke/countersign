"""Wiring services to requests."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from countersign.config import Account, Settings
from countersign.ml.predictor import Predictor
from countersign.services.imports import ImportService
from countersign.services.payments import PaymentService
from countersign.services.reports import ReportService
from countersign.services.rules import RuleService
from countersign.services.scoring import ScoringService


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_predictor(request: Request) -> Predictor:
    predictor: Predictor = request.app.state.predictor
    return predictor


def get_account(request: Request) -> Account:
    account: Account = request.state.account
    return account


def get_actor(request: Request) -> str:
    """Who is asking, for the history."""
    return get_account(request).name


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
PredictorDep = Annotated[Predictor, Depends(get_predictor)]
AccountDep = Annotated[Account, Depends(get_account)]
ActorDep = Annotated[str, Depends(get_actor)]


def get_scoring(session: SessionDep, predictor: PredictorDep, settings: SettingsDep) -> ScoringService:
    return ScoringService(session, predictor, settings)


ScoringDep = Annotated[ScoringService, Depends(get_scoring)]


def get_payments(session: SessionDep) -> PaymentService:
    return PaymentService(session)


def get_reports(session: SessionDep) -> ReportService:
    return ReportService(session)


def get_rules(session: SessionDep, settings: SettingsDep, actor: ActorDep) -> RuleService:
    return RuleService(session, settings, actor)


def get_imports(session: SessionDep, scoring: ScoringDep, settings: SettingsDep) -> ImportService:
    return ImportService(session, scoring, settings)


PaymentsDep = Annotated[PaymentService, Depends(get_payments)]
ReportsDep = Annotated[ReportService, Depends(get_reports)]
RulesDep = Annotated[RuleService, Depends(get_rules)]
ImportsDep = Annotated[ImportService, Depends(get_imports)]
