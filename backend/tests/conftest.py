import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from countersign.config import Settings
from countersign.db.migrate import upgrade
from countersign.main import create_app

#: Set to a Postgres address to run the same tests there. Each test gets a database of its own.
SERVER = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def database_url(tmp_path: Path) -> Iterator[str]:
    if not SERVER:
        yield f"sqlite:///{tmp_path / 'test.db'}"
        return
    name = f"test_{uuid4().hex}"
    admin = create_engine(SERVER, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    yield make_url(SERVER).set(database=name).render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture
def settings(tmp_path: Path, database_url: str) -> Settings:
    return Settings(database_url=database_url, static_dir=tmp_path / "none", allowed_hosts="testserver", _env_file=None)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    upgrade(settings.database_url)
    with TestClient(create_app(settings), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def payment() -> dict[str, Any]:
    """An unremarkable payment."""
    return {
        "id": "PAY-1",
        "amount": 250,
        "channel": "web",
        "payment_mode": 0,
        "gateway_bank": 6,
        "browser": 12,
        "payer_id": "payer-1",
        "payee_id": "MER-1",
        "occurred_at": "2024-11-04T14:00:00+05:30",
    }


@pytest.fixture
def high_value(client: TestClient) -> dict[str, Any]:
    rule = {"name": "High value", "condition": "amount > 1000000", "effect": "block"}
    created: dict[str, Any] = client.post("/api/v1/rules", json=rule).json()
    return created
