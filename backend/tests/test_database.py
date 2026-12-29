from datetime import datetime

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from countersign.config import Settings
from countersign.db.migrate import upgrade
from countersign.db.models import Base, UTCDateTime
from countersign.db.session import make_engine, make_sessions
from countersign.ml.predictor import Predictor
from countersign.seed import seed, seed_reports
from countersign.services.payments import PaymentService
from countersign.services.reports import ReportService


def test_migrations_match_the_models(database_url: str) -> None:
    upgrade(database_url)
    engine = make_engine(database_url)
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    engine.dispose()


def test_times_must_have_a_zone() -> None:
    with pytest.raises(ValueError, match="timezone"):
        UTCDateTime().process_bind_param(datetime(2024, 1, 1), None)  # type: ignore[arg-type]


def test_demo_data(settings: Settings) -> None:
    upgrade(settings.database_url)
    predictor = Predictor(settings.model_dir)
    engine = make_engine(settings.database_url)
    with make_sessions(engine)() as session:
        assert seed(session, predictor, settings, size=1_000) > 100
        assert seed(session, predictor, settings, size=1_000) == 0
        cases = PaymentService(session)
        assert cases.list("open", "risk", None, 50, 0).total > 0
        closed = cases.list("confirmed_fraud", "newest", None, 50, 0)
        history = cases.get(closed.items[0].id).events
        assert history[-1].detail["actor"] == "dataset label"

        assert seed_reports(session, settings) == 11
        assert seed_reports(session, settings) == 0
        reports = ReportService(session).list(waiting=False, limit=50, offset=0)
        assert reports.total == 11
        assert 0 < reports.waiting < 11
    engine.dispose()
