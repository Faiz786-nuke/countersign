from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"
Json = dict[str, Any]


def test_model_path_saves_the_payment(client: TestClient, payment: Json) -> None:
    """Prototype: every payment that reached the model failed to save and answered 200."""
    assert client.post(f"{API}/payments", json=payment).status_code == 201
    stored = client.get(f"{API}/payments/PAY-1").json()
    assert stored["outcome"] == "passed"
    assert stored["case_status"] is None
    assert stored["amount"] == 250


def test_blocked_payment_opens_a_case(client: TestClient, payment: Json, high_value: Json) -> None:
    body = client.post(f"{API}/payments", json={**payment, "amount": 5_000_000}).json()
    assert (body["outcome"], body["source"], body["case_status"]) == ("blocked", "rule", "open")
    assert body["reason"] == "High value"
    assert [e["kind"] for e in body["events"]] == ["flagged"]


def test_a_rule_called_unsafe_does_not_approve(client: TestClient, payment: Json) -> None:
    """Prototype: any action text containing "safe" approved the payment, including "Unsafe"."""
    client.post(f"{API}/rules", json={"name": "Unsafe merchant", "condition": "amount == 77", "effect": "review"})
    assert client.post(f"{API}/payments", json={**payment, "amount": 77}).json()["outcome"] == "review"


def test_every_matching_rule_is_recorded(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/rules", json={"name": "Web", "condition": 'channel == "web"', "effect": "review"})
    body = client.post(f"{API}/payments", json={**payment, "amount": 5_000_000}).json()
    assert [h["name"] for h in body["hits"]] == ["High value", "Web"]


def test_disabled_rules_do_nothing(client: TestClient, payment: Json, high_value: Json) -> None:
    client.patch(f"{API}/rules/{high_value['id']}", json={"enabled": False})
    assert client.post(f"{API}/payments", json={**payment, "amount": 5_000_000}).json()["outcome"] != "blocked"


def test_another_payment_with_the_same_id_is_a_conflict(client: TestClient, payment: Json) -> None:
    client.post(f"{API}/payments", json=payment)
    again = client.post(f"{API}/payments", json={**payment, "amount": 251})
    assert again.status_code == 409
    assert again.headers["content-type"] == "application/problem+json"


def test_preview_saves_nothing(client: TestClient, payment: Json) -> None:
    fields = {k: v for k, v in payment.items() if k != "id"}
    body = client.post(f"{API}/payments/preview", json=fields).json()
    assert body["outcome"] == "passed"
    assert 0 <= body["model_rank"] < 1
    assert client.get(f"{API}/payments?status=all").json()["total"] == 0


def test_preview_agrees_with_recording(client: TestClient, payment: Json) -> None:
    risky = {**payment, "amount": 9000, "channel": "mobile", "payment_mode": 2, "browser": 2766}
    preview = client.post(f"{API}/payments/preview", json={k: v for k, v in risky.items() if k != "id"}).json()
    saved = client.post(f"{API}/payments", json=risky).json()
    for key in ("outcome", "source", "model_rank", "factors"):
        assert preview[key] == saved[key]


@pytest.mark.parametrize(
    ("field", "value"),
    [("amount", -5), ("amount", 0), ("amount", "NaN"), ("amount", 1.234), ("browser", "x"), ("id", "<script>")],
)
def test_bad_input_is_422_and_names_the_field(client: TestClient, payment: Json, field: str, value: object) -> None:
    response = client.post(f"{API}/payments", json={**payment, field: value})
    assert response.status_code == 422
    assert response.json()["fields"][0]["field"] == field


def test_hours_are_local(client: TestClient, payment: Json) -> None:
    client.post(f"{API}/rules", json={"name": "Night", "condition": "hour < 5", "effect": "review"})
    # 22:00 UTC is 03:30 in India.
    body = client.post(f"{API}/payments", json={**payment, "occurred_at": "2024-11-04T22:00:00Z"}).json()
    assert [h["name"] for h in body["hits"]] == ["Night"]


def test_payer_count_covers_one_hour(client: TestClient, payment: Json) -> None:
    counts = []
    for index, time in enumerate(["12:00", "12:30", "12:59", "13:30"]):
        body = {**payment, "id": f"P{index}", "occurred_at": f"2024-11-04T{time}:00+05:30"}
        counts.append(client.post(f"{API}/payments", json=body).json()["payer_count_1h"])
    assert counts == [1, 2, 3, 2]


def test_case_lifecycle(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    url = f"{API}/payments/PAY-1/decision"

    confirmed = client.post(url, json={"decision": "confirm_fraud", "note": "Payer denies it"}).json()
    assert (confirmed["case_status"], confirmed["case_note"]) == ("confirmed_fraud", "Payer denies it")
    assert client.post(url, json={"decision": "release"}).status_code == 409

    reopened = client.post(url, json={"decision": "reopen"}).json()
    assert (reopened["case_status"], reopened["case_note"]) == ("open", None)
    assert client.post(url, json={"decision": "reopen"}).status_code == 409
    assert [e["kind"] for e in reopened["events"]] == ["flagged", "confirm_fraud", "reopen"]


def test_only_one_of_many_simultaneous_decisions_wins(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})

    def decide(choice: str) -> int:
        return client.post(f"{API}/payments/PAY-1/decision", json={"decision": choice}).status_code

    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(decide, ["release", "confirm_fraud"] * 4))
    assert codes == [200] + [409] * 7


def test_passed_payment_has_no_case(client: TestClient, payment: Json) -> None:
    client.post(f"{API}/payments", json=payment)
    assert client.post(f"{API}/payments/PAY-1/decision", json={"decision": "release"}).status_code == 422


def test_search_treats_wildcards_as_text(client: TestClient, payment: Json) -> None:
    client.post(f"{API}/payments", json=payment)
    assert client.get(f"{API}/payments", params={"status": "all", "q": "pay-"}).json()["total"] == 1
    assert client.get(f"{API}/payments", params={"status": "all", "q": "%"}).json()["total"] == 0


def test_rule_ids_are_stable(client: TestClient) -> None:
    """Prototype: deleting a rule renumbered all the others."""

    def add(name: str) -> int:
        body = {"name": name, "condition": "amount > 1", "effect": "review", "enabled": False}
        return int(client.post(f"{API}/rules", json=body).json()["id"])

    first, second, third = add("a"), add("b"), add("c")
    assert client.delete(f"{API}/rules/{first}").status_code == 204
    assert [r["id"] for r in client.get(f"{API}/rules").json()] == [second, third]
    client.delete(f"{API}/rules/{third}")
    assert add("d") > third


def test_history_keeps_the_rule_as_it_was(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    client.patch(f"{API}/rules/{high_value['id']}", json={"condition": "amount > 9000000", "name": "Renamed"})
    client.delete(f"{API}/rules/{high_value['id']}")
    [hit] = client.get(f"{API}/payments/PAY-1").json()["hits"]
    assert (hit["name"], hit["condition"]) == ("High value", "amount > 1000000")


def test_invalid_rule_is_refused_with_a_position(client: TestClient) -> None:
    body = {"name": "x", "condition": "amount > 5 and houre < 3", "effect": "review"}
    response = client.post(f"{API}/rules", json=body)
    assert response.status_code == 422
    assert response.json()["column"] == 16
    assert client.get(f"{API}/rules").json() == []


def test_backtest_counts_without_changing_anything(client: TestClient, payment: Json, high_value: Json) -> None:
    for index, amount in enumerate([100, 3000, 5_000_000]):
        client.post(f"{API}/payments", json={**payment, "id": f"P{index}", "amount": amount})
    client.post(f"{API}/payments/P2/decision", json={"decision": "confirm_fraud"})
    body = client.post(f"{API}/rules/backtest", json={"condition": "amount > 2000"}).json()
    assert (body["matched"], body["total"], body["already_flagged"]) == (2, 3, 1)
    assert (body["confirmed_fraud"], body["confirmed_fraud_total"]) == (1, 1)
    assert client.get(f"{API}/payments").json()["total"] == 0


def test_insights(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/payments", json=payment)
    client.post(f"{API}/payments", json={**payment, "id": "P2", "amount": 5_000_000})
    body = client.get(f"{API}/insights?days=3").json()
    assert (body["payments"], body["flagged"], body["open_cases"]) == (2, 1, 1)
    assert body["open_amount"] == 5_000_000
    assert body["days"][-1] == {"day": "2024-11-04", "total": 2, "blocked": 1, "review": 0}
    assert body["sources"][0] == {"name": "High value", "flagged": 1, "open": 1, "confirmed": 0, "released": 0}


def test_insights_when_empty(client: TestClient) -> None:
    assert client.get(f"{API}/insights").json()["days"] == []


def test_unknown_payment_and_security_headers(client: TestClient) -> None:
    response = client.get(f"{API}/payments/nope")
    assert response.status_code == 404
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in response.headers["content-security-policy"]
