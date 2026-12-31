"""The entry point that Vercel runs. It lives at the top of the repository."""

import runpy
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from countersign.config import get_settings

PROJECT = Path(__file__).resolve().parents[2]
ENTRY = PROJECT / "app.py"


@pytest.fixture
def hosted(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_URL", "postgres://someone:secret@db.invalid/countersign")
    monkeypatch.setenv("COUNTERSIGN_DATABASE_URL", "replaced by app.py")
    monkeypatch.setenv("COUNTERSIGN_USERS", "asha:one")
    monkeypatch.setenv("COUNTERSIGN_ALLOWED_HOSTS", "testserver")
    monkeypatch.syspath_prepend(str(ENTRY.parent))  # restores sys.path afterwards
    get_settings.cache_clear()
    yield TestClient(runpy.run_path(str(ENTRY))["app"], raise_server_exceptions=False)
    get_settings.cache_clear()


def test_the_database_address_names_the_driver(hosted: TestClient) -> None:
    assert hosted.app.state.settings.database_url == "postgresql+psycopg://someone:secret@db.invalid/countersign"  # type: ignore[attr-defined]


def test_wrong_passwords_are_counted_for_each_visitor(hosted: TestClient) -> None:
    def guess(visitor: str) -> int:
        return hosted.get("/api/v1/me", auth=("asha", "wrong"), headers={"X-Real-IP": visitor}).status_code

    assert 429 in [guess("203.0.113.1") for _ in range(12)]
    assert guess("203.0.113.2") == 401


def test_vercel_installs_the_versions_that_were_tested() -> None:
    def pins(path: str) -> set[str]:
        return {line for line in (PROJECT / path).read_text().splitlines() if line and not line.startswith("#")}

    assert pins("requirements.txt") - pins("backend/constraints.txt") == set()
