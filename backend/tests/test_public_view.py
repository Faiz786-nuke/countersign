"""The public, read-only view, which is off unless COUNTERSIGN_PUBLIC_VIEW is set."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import ValidationError

from countersign.api.auth import VISITOR_CAN
from countersign.api.routes import router
from countersign.config import Settings
from countersign.db.migrate import upgrade
from countersign.main import create_app

API = "/api/v1"
ASHA = ("asha", "one")
RULE = {"name": "Any", "condition": "amount > 1", "effect": "review"}


@pytest.fixture
def public(settings: Settings, payment: dict[str, Any]) -> Iterator[TestClient]:
    upgrade(settings.database_url)
    shown = Settings(
        **{**settings.model_dump(), "users": "asha:one", "partners": "City Bank:two", "public_view": True},
        _env_file=None,
    )
    with TestClient(create_app(shown), raise_server_exceptions=False, follow_redirects=False) as client:
        assert client.post(f"{API}/rules", json=RULE, auth=ASHA).status_code == 201
        assert client.post(f"{API}/payments", json=payment, auth=ASHA).status_code == 201
        yield client


def _everything(client: TestClient) -> list[Any]:
    paths = ("payments?status=all", "payments/PAY-1", "rules", "reports", "activity")
    return [client.get(f"{API}/{path}").json() for path in paths]


@pytest.mark.parametrize(
    "path",
    ["payments", "payments/PAY-1", "rules", "rules/fields", "reports", "insights", "activity", "alerts", "model"],
)
def test_visitors_can_look(public: TestClient, path: str) -> None:
    assert public.get(f"{API}/{path}").status_code == 200


def test_every_request_that_changes_something_is_refused(public: TestClient) -> None:
    before = _everything(public)
    tried = 0
    for route in router.routes:
        assert isinstance(route, APIRoute)
        path = route.path.replace("{payment_id}", "PAY-1").replace("{rule_id}", "1")
        for method in route.methods - {"GET", "HEAD", "OPTIONS"}:
            if (method, path) in VISITOR_CAN:
                continue
            refused = public.request(method, path, json={"decision": "release"})
            assert refused.status_code == 403, (method, path)
            assert "read-only" in refused.json()["detail"]
            tried += 1
    assert tried >= 7
    assert _everything(public) == before


def test_trying_things_out_saves_nothing(public: TestClient, payment: dict[str, Any]) -> None:
    before = _everything(public)
    fields = {k: v for k, v in payment.items() if k != "id"}
    assert public.post(f"{API}/payments/preview", json=fields).status_code == 200
    assert public.post(f"{API}/rules/backtest", json={"condition": "amount > 5"}).json()["matched"] == 1
    assert _everything(public) == before


def test_the_api_says_who_may_change_things(public: TestClient) -> None:
    assert public.get(f"{API}/me").json() == {"name": "visitor", "can_change": False}
    assert public.get(f"{API}/me", auth=ASHA).json() == {"name": "asha", "can_change": True}


def test_signing_in_still_works(public: TestClient) -> None:
    asked = public.get("/sign-in")
    assert asked.status_code == 401
    assert asked.headers["www-authenticate"].startswith("Basic")
    entered = public.get("/sign-in", auth=ASHA)
    assert (entered.status_code, entered.headers["location"]) == (303, "/")
    decided = public.post(f"{API}/payments/PAY-1/decision", json={"decision": "release"}, auth=ASHA)
    assert decided.json()["events"][-1]["detail"]["actor"] == "asha"


def test_a_wrong_password_is_not_treated_as_a_visitor(public: TestClient) -> None:
    for _ in range(10):
        assert public.get(f"{API}/payments", auth=("asha", "no")).status_code == 401
    assert public.get("/sign-in", auth=ASHA).status_code == 429
    # Guessing locks sign-in, not the public view.
    assert public.get(f"{API}/payments").status_code == 200


def test_partners_gain_nothing(public: TestClient) -> None:
    assert public.get(f"{API}/payments", auth=("City Bank", "two")).status_code == 403


def test_operating_figures_stay_private(public: TestClient) -> None:
    assert public.get("/metrics").status_code == 401
    assert public.get("/metrics", auth=ASHA).status_code == 200


def test_other_sites_cannot_use_the_visitor(public: TestClient) -> None:
    headers = {"Sec-Fetch-Site": "cross-site"}
    assert public.post(f"{API}/rules/backtest", json={"condition": "amount > 5"}, headers=headers).status_code == 403


def test_it_needs_accounts() -> None:
    with pytest.raises(ValidationError, match="COUNTERSIGN_USERS"):
        Settings(public_view=True, _env_file=None)
