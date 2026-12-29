"""Sign-in, which is off unless COUNTERSIGN_USERS is set."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from countersign.config import Settings
from countersign.db.migrate import upgrade
from countersign.main import create_app

API = "/api/v1"


@pytest.fixture
def locked(settings: Settings) -> Iterator[TestClient]:
    upgrade(settings.database_url)
    guarded = Settings(**{**settings.model_dump(), "users": "asha:one:two, ravi:three"}, _env_file=None)
    with TestClient(create_app(guarded), raise_server_exceptions=False) as client:
        yield client


def test_everything_but_health_needs_a_password(locked: TestClient) -> None:
    refused = locked.get(f"{API}/payments")
    assert refused.status_code == 401
    assert refused.headers["www-authenticate"].startswith("Basic")
    assert refused.headers["x-content-type-options"] == "nosniff"
    for path in ("/docs", "/openapi.json", f"{API}/rules"):
        assert locked.get(path).status_code == 401
    assert locked.get(f"{API}/health").status_code == 200


@pytest.mark.parametrize(
    ("name", "password", "status"),
    [("asha", "one:two", 200), ("ravi", "three", 200), ("asha", "three", 401), ("asha", "", 401), ("nobody", "", 401)],
)
def test_passwords(locked: TestClient, name: str, password: str, status: int) -> None:
    assert locked.get(f"{API}/payments", auth=(name, password)).status_code == status


@pytest.mark.parametrize("header", ["Basic", "Basic !!!", "Basic /w==", "Bearer abc"])
def test_malformed_headers_are_refused(locked: TestClient, header: str) -> None:
    assert locked.get(f"{API}/payments", headers={"Authorization": header}).status_code == 401


def test_history_names_the_person(locked: TestClient, payment: dict[str, Any]) -> None:
    locked.auth = ("asha", "one:two")
    locked.post(f"{API}/rules", json={"name": "Any", "condition": "amount > 1", "effect": "review"})
    locked.post(f"{API}/payments", json=payment)
    decided = locked.post(f"{API}/payments/PAY-1/decision", json={"decision": "release"}, auth=("ravi", "three"))
    assert decided.json()["events"][-1]["detail"]["actor"] == "ravi"
    assert [a["actor"] for a in locked.get(f"{API}/activity").json()] == ["ravi", "asha"]


def test_other_sites_cannot_make_changes(client: TestClient, payment: dict[str, Any]) -> None:
    headers = {"Sec-Fetch-Site": "cross-site"}
    assert client.post(f"{API}/payments", json=payment, headers=headers).status_code == 403
    assert client.get(f"{API}/payments", headers=headers).status_code == 200


@pytest.mark.parametrize("users", ["asha", "asha:", ":secret", "asha:one,ravi"])
def test_a_malformed_user_list_stops_the_app(users: str) -> None:
    with pytest.raises(ValidationError):
        Settings(users=users, _env_file=None)
