"""What happens when requests overlap, repeat, or are not what they should be."""

import base64
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError

from countersign.api.auth import Guesses
from countersign.api.limits import JSON_MAX_BYTES
from countersign.config import Settings
from countersign.db.backup import back_up
from countersign.db.models import Rule
from countersign.main import create_app
from countersign.services.scoring import ScoringService

API = "/api/v1"
Json = dict[str, Any]


# Overlapping and repeated requests


@pytest.mark.parametrize("dated", [True, False])
def test_payments_that_arrive_together_count_each_other(client: TestClient, payment: Json, dated: bool) -> None:
    """They used to count each other before any was saved, so the burst rule missed every burst that was quick."""
    client.post(f"{API}/rules", json={"name": "Burst", "condition": "payer_count_1h >= 4", "effect": "review"})
    start = datetime(2024, 11, 4, 9, tzinfo=UTC)

    def send(n: int) -> Json:
        when = (start - timedelta(seconds=n)).isoformat() if dated else None
        body: Json = client.post(f"{API}/payments", json={**payment, "id": f"B{n}", "occurred_at": when}).json()
        return body

    with ThreadPoolExecutor(8) as pool:
        saved = list(pool.map(send, range(8)))
    assert sorted(p["payer_count_1h"] for p in saved) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert sum(p["reason"] == "Burst" for p in saved) == 5


def test_sending_a_payment_again_returns_the_first_decision(client: TestClient, payment: Json) -> None:
    first = client.post(f"{API}/payments", json=payment)
    # A rule added in between does not change what was decided.
    client.post(f"{API}/rules", json={"name": "All", "condition": "amount > 0", "effect": "block"})
    again = client.post(f"{API}/payments", json=payment)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()

    undated = {**payment, "occurred_at": None}
    assert client.post(f"{API}/payments", json=undated).status_code == 200
    assert client.post(f"{API}/payments", json={**payment, "payee_id": "Other"}).status_code == 409


def test_the_same_payment_sent_twice_at_once_is_saved_once(client: TestClient, payment: Json) -> None:
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: client.post(f"{API}/payments", json=payment).status_code, range(6)))
    assert sorted(codes) == [200] * 5 + [201]


def test_an_import_survives_a_payment_recorded_meanwhile(
    client: TestClient, payment: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    record, calls = ScoringService.record, 0

    def slow(self: ScoringService, payments: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            client.post(f"{API}/payments", json={**payment, "id": "A"})  # call 2, between the check and the save
        return record(self, payments)

    monkeypatch.setattr(ScoringService, "record", slow)
    content = "id,amount,channel,payment_mode,gateway_bank,browser\nA,10,web,0,6,12\nB,10,web,0,6,12\n"
    body = client.post(f"{API}/payments/import", files={"file": ("p.csv", content, "text/csv")}).json()
    assert (body["accepted"], body["rejected"]) == (1, 1)


def test_two_people_editing_a_rule_do_not_overwrite_each_other(client: TestClient, high_value: Json) -> None:
    url, opened = f"{API}/rules/{high_value['id']}", high_value["updated_at"]
    assert client.patch(url, json={"condition": "amount > 5", "seen": opened}).status_code == 200
    late = client.patch(url, json={"condition": "amount > 7", "seen": opened})
    assert late.status_code == 409
    assert client.get(f"{API}/rules").json()[0]["condition"] == "amount > 5"


# Input nobody should send


@pytest.mark.parametrize("when", ["0001-01-01T00:00:00+05:30", "1999-12-31T00:00:00Z", "2099-01-01T00:00:00Z"])
def test_impossible_dates_are_refused(client: TestClient, payment: Json, when: str) -> None:
    response = client.post(f"{API}/payments", json={**payment, "occurred_at": when})
    assert response.status_code == 422
    assert response.json()["fields"][0]["field"] == "occurred_at"


def test_numbers_too_large_to_store_are_refused(client: TestClient) -> None:
    assert client.patch(f"{API}/rules/{10**22}", json={"enabled": True}).status_code == 422
    assert client.get(f"{API}/payments", params={"offset": 10**30}).status_code == 422


def test_zero_bytes_do_no_harm(client: TestClient, payment: Json) -> None:
    """SQLite stores them. Postgres refuses them."""
    assert client.get(f"{API}/payments", params={"q": "\x00"}).status_code in {200, 422}
    assert client.post(f"{API}/payments", json={**payment, "payer_id": "a\x00"}).status_code in {201, 422}


@pytest.mark.parametrize("announced", [True, False])
def test_large_bodies_are_refused(client: TestClient, announced: bool) -> None:
    body = b" " * (JSON_MAX_BYTES + 1)
    content = body if announced else iter([body[:60_000], body[60_000:]])
    response = client.post(f"{API}/payments", content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert client.post(f"{API}/payments/import", content=b" " * 6_000_000).status_code == 413


@pytest.mark.parametrize(("host", "status"), [("evil.example", 400), ("", 400), ("TESTSERVER:8000", 200)])
def test_only_known_host_names_are_answered(client: TestClient, host: str, status: int) -> None:
    assert client.get(f"{API}/rules", headers={"Host": host}).status_code == status
    assert client.get(f"{API}/health", headers={"Host": host}).status_code == 200


# Things that break


def test_a_rule_that_cannot_be_read_does_not_stop_payments(client: TestClient, payment: Json, high_value: Json) -> None:
    with client.app.state.sessions() as session:  # type: ignore[attr-defined]
        session.add(Rule(name="Old", condition="country == 'IN'", effect="review"))
        session.commit()
    body = client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    assert (body.status_code, body.json()["outcome"]) == (201, "blocked")
    assert "countersign_broken_rules_total" in client.get("/metrics").text


def test_a_database_that_is_away_is_a_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def locked(*_: Any, **__: Any) -> None:
        raise OperationalError("SELECT 1", {}, Exception("database is locked"))

    monkeypatch.setattr("sqlalchemy.orm.Session.execute", locked)
    monkeypatch.setattr("sqlalchemy.orm.Session.scalar", locked)
    response = client.get(f"{API}/payments")
    assert (response.status_code, response.headers["retry-after"]) == (503, "5")
    assert "locked" not in response.text
    assert client.get(f"{API}/health").status_code == 503
    assert client.get(f"{API}/health/live").status_code == 200


def test_a_crash_can_be_traced(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def crash(*_: Any, **__: Any) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("countersign.services.insights.alerts", crash)
    response = client.get(f"{API}/alerts", headers={"X-Request-ID": "trace-me-123"})
    assert response.status_code == 500
    assert response.headers["x-request-id"] == "trace-me-123"
    assert "trace-me-123" in response.json()["detail"]
    assert "secret" not in response.text


def test_history_cannot_be_rewritten(client: TestClient, high_value: Json) -> None:
    for change in ("UPDATE events SET kind = 'x'", "DELETE FROM events"):
        with client.app.state.sessions() as session, pytest.raises(DBAPIError, match="history cannot be changed"):  # type: ignore[attr-defined]
            session.execute(text(change))


# Watching it


def test_request_ids(client: TestClient) -> None:
    assert len(client.get(f"{API}/rules").headers["x-request-id"]) == 32
    forged = client.get(f"{API}/rules", headers={"X-Request-ID": "no spaces allowed"})
    assert forged.headers["x-request-id"] != "no spaces allowed"


def test_metrics_use_the_route_and_not_the_address(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    client.get(f"{API}/payments/PAY-1")
    body = client.get("/metrics").text
    assert 'route="/api/v1/payments/{payment_id}"' in body
    assert "PAY-1" not in body
    assert "countersign_open_cases 1.0" in body
    assert 'countersign_payments_total{outcome="blocked",source="rule"}' in body


# Sign-in


@pytest.fixture
def guarded(client: TestClient, settings: Settings) -> Iterator[TestClient]:
    values = {**settings.model_dump(), "users": "asha:one", "partners": "City Bank:two"}
    with TestClient(create_app(Settings(**values, _env_file=None))) as test_client:
        yield test_client


def test_a_partner_can_only_report_and_only_as_itself(guarded: TestClient, payment: Json) -> None:
    desk, partner = ("asha", "one"), ("City Bank", "two")
    guarded.post(f"{API}/payments", json=payment, auth=desk)
    report = {"payment_id": "PAY-1", "reporter": "Another Bank", "details": "Card stolen"}
    saved = guarded.post(f"{API}/reports", json=report, auth=partner)
    assert (saved.status_code, saved.json()["reporter"]) == (201, "City Bank")

    for method, path in [
        ("GET", f"{API}/reports"),
        ("GET", f"{API}/payments/PAY-1"),
        ("POST", f"{API}/payments"),
        ("DELETE", f"{API}/rules/1"),
        ("GET", "/metrics"),
        ("GET", "/docs"),
    ]:
        assert guarded.request(method, path, auth=partner).status_code == 403, path


def test_guessing_passwords_is_slowed_down(guarded: TestClient) -> None:
    codes = [guarded.get(f"{API}/rules", auth=("asha", f"guess{n}")).status_code for n in range(12)]
    assert codes == [401] * 10 + [429] * 2
    right = guarded.get(f"{API}/rules", auth=("asha", "one"))
    assert right.status_code == 429  # or the guesser would learn when it is right
    assert int(right.headers["retry-after"]) <= 60


def test_guesses_are_forgotten_after_a_minute() -> None:
    now = 0.0
    guesses = Guesses(clock=lambda: now)
    for _ in range(10):
        guesses.wrong("a")
    assert (guesses.wait("a"), guesses.wait("b")) == (60, 0)
    now = 61.0
    assert guesses.wait("a") == 0


def test_opening_the_app_without_a_password_is_not_a_guess(guarded: TestClient) -> None:
    for _ in range(12):
        assert guarded.get(f"{API}/rules").status_code == 401
    token = base64.b64encode(b"asha:one").decode()
    assert guarded.get(f"{API}/rules", headers={"Authorization": f"Basic {token}"}).status_code == 200


@pytest.mark.parametrize("values", [{"partners": "Bank:x"}, {"users": "a:x", "partners": "a:y"}, {"webhook_url": "x"}])
def test_unsafe_settings_stop_the_app(values: Json) -> None:
    with pytest.raises(ValueError, match=r"COUNTERSIGN_USERS|as a partner|https://"):
        Settings(**values, _env_file=None)


# Backups


def test_backup_while_in_use(client: TestClient, settings: Settings, high_value: Json, tmp_path: Path) -> None:
    if not settings.database_url.startswith("sqlite"):
        pytest.skip("Postgres has pg_dump")
    copy = back_up(settings.database_url, tmp_path / "copy.db")
    restored = Settings(**{**settings.model_dump(), "database_url": f"sqlite:///{copy}"}, _env_file=None)
    with TestClient(create_app(restored)) as other:
        assert other.get(f"{API}/rules").json()[0]["name"] == "High value"
    with pytest.raises(SystemExit, match="already exists"):
        back_up(settings.database_url, copy)
