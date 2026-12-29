"""Fraud reported from outside, and what it does to cases, alerts and the measured results."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"
Json = dict[str, Any]
REPORT = {"payment_id": "PAY-1", "reporter": "City Bank", "details": "The cardholder did not make this payment."}


def pay(client: TestClient, payment: Json, **over: object) -> Json:
    body: Json = client.post(f"{API}/payments", json={**payment, **over}).json()
    return body


def test_a_report_opens_a_case_for_a_payment_that_passed(client: TestClient, payment: Json) -> None:
    pay(client, payment)
    response = client.post(f"{API}/reports", json=REPORT)
    assert response.status_code == 201
    assert set(response.json()) == {"id", "payment_id", "reporter", "details", "created_at"}  # not why it was flagged

    case = client.get(f"{API}/payments/PAY-1").json()
    assert (case["outcome"], case["case_status"], case["reports"]) == ("passed", "open", 1)
    assert case["reason"] == "Passed, then reported by City Bank"
    assert case["fraud_reports"][0]["details"] == REPORT["details"]
    assert [e["kind"] for e in case["events"]] == ["reported"]
    assert client.get(f"{API}/payments").json()["total"] == 1


def test_a_report_reopens_a_released_case_but_not_a_confirmed_one(
    client: TestClient, payment: Json, high_value: Json
) -> None:
    pay(client, payment, amount=5_000_000)
    decide = f"{API}/payments/PAY-1/decision"
    client.post(decide, json={"decision": "release", "note": "Known customer"})
    client.post(f"{API}/reports", json=REPORT)
    reopened = client.get(f"{API}/payments/PAY-1").json()
    assert (reopened["case_status"], reopened["case_note"], reopened["decided_at"]) == ("open", None, None)

    client.post(decide, json={"decision": "confirm_fraud"})
    client.post(f"{API}/reports", json={**REPORT, "reporter": "Someone else"})
    assert client.get(f"{API}/payments/PAY-1").json()["case_status"] == "confirmed_fraud"


def test_the_same_reporter_cannot_report_twice(client: TestClient, payment: Json) -> None:
    pay(client, payment)
    client.post(f"{API}/reports", json=REPORT)
    assert client.post(f"{API}/reports", json=REPORT).status_code == 409
    assert client.post(f"{API}/reports", json={**REPORT, "reporter": "Other"}).status_code == 201


@pytest.mark.parametrize(
    ("change", "status"),
    [({"payment_id": "NOPE"}, 404), ({"details": "  "}, 422), ({"reporter": ""}, 422), ({"extra": 1}, 422)],
)
def test_bad_reports_are_refused(client: TestClient, payment: Json, change: Json, status: int) -> None:
    pay(client, payment)
    assert client.post(f"{API}/reports", json={**REPORT, **change}).status_code == status
    assert client.get(f"{API}/reports").json()["total"] == 0


def test_reports_can_be_filtered_to_those_waiting(client: TestClient, payment: Json) -> None:
    for name in ("PAY-1", "PAY-2"):
        pay(client, payment, id=name)
        client.post(f"{API}/reports", json={**REPORT, "payment_id": name})
    client.post(f"{API}/payments/PAY-1/decision", json={"decision": "release"})
    everything = client.get(f"{API}/reports").json()
    assert (everything["total"], everything["waiting"]) == (2, 1)
    assert [r["payment_id"] for r in client.get(f"{API}/reports?waiting=true").json()["items"]] == ["PAY-2"]


def test_reported_payments_come_before_ones_only_the_model_doubts(
    client: TestClient, payment: Json, high_value: Json
) -> None:
    pay(client, payment, id="MODEL", amount=9000, channel="mobile", payment_mode=2, browser=2766)
    pay(client, payment, id="PASSED")
    pay(client, payment, id="BLOCKED", amount=5_000_000)
    client.post(f"{API}/reports", json={**REPORT, "payment_id": "PASSED"})
    assert [p["id"] for p in client.get(f"{API}/payments").json()["items"]] == ["BLOCKED", "PASSED", "MODEL"]


def test_missed_fraud_is_counted_apart_from_caught_fraud(client: TestClient, payment: Json, high_value: Json) -> None:
    for name, amount in (
        ("caught", 5_000_000),
        ("false", 6_000_000),
        ("open", 7_000_000),
        ("missed", 250),
        ("ok", 250),
    ):
        pay(client, payment, id=name, amount=amount)
    client.post(f"{API}/reports", json={**REPORT, "payment_id": "missed"})
    for name, decision in (("caught", "confirm_fraud"), ("false", "release"), ("missed", "confirm_fraud")):
        client.post(f"{API}/payments/{name}/decision", json={"decision": decision})
    body = client.get(f"{API}/insights").json()
    assert body["detection"] == {"caught": 1, "false_alarms": 1, "missed": 1, "undecided": 1, "passed": 2}
    assert body["flagged"] == 3
    assert {"name": "Fraud reports", "flagged": 1, "open": 0, "confirmed": 1, "released": 0} in body["sources"]
    assert body["hours"][14] == {"hour": 14, "total": 5, "flagged": 3}


def test_breakdown_puts_the_most_flagged_first(client: TestClient, payment: Json, high_value: Json) -> None:
    pay(client, payment, id="a")
    pay(client, payment, id="b", channel="mobile", amount=5_000_000, payer_id=None)
    body = client.get(f"{API}/insights/breakdown?by=channel").json()
    assert body["groups"] == 2
    assert body["rows"][0] == {"value": "mobile", "payments": 1, "flagged": 1, "confirmed": 0, "amount": 5_000_000}
    assert client.get(f"{API}/insights/breakdown?by=payer_id").json()["rows"][0]["value"] is None
    assert client.get(f"{API}/insights/breakdown?by=case_note").status_code == 422


def test_alerts_announce_the_newest_case(client: TestClient, payment: Json, high_value: Json) -> None:
    assert client.get(f"{API}/alerts").json() == {"open_cases": 0, "waiting_reports": 0, "latest": None}
    pay(client, payment, id="big", amount=5_000_000)
    first = client.get(f"{API}/alerts").json()
    assert (first["open_cases"], first["latest"]["kind"], first["latest"]["payment"]["id"]) == (1, "flagged", "big")

    pay(client, payment)
    assert client.get(f"{API}/alerts").json() == first
    client.post(f"{API}/reports", json=REPORT)
    then = client.get(f"{API}/alerts").json()
    assert (then["open_cases"], then["waiting_reports"], then["latest"]["kind"]) == (2, 1, "reported")
    assert then["latest"]["id"] > first["latest"]["id"]


def test_activity_names_what_changed(client: TestClient, payment: Json, high_value: Json) -> None:
    pay(client, payment, amount=5_000_000)
    client.post(f"{API}/payments/PAY-1/decision", json={"decision": "release"})
    client.patch(f"{API}/rules/{high_value['id']}", json={"enabled": False})
    client.delete(f"{API}/rules/{high_value['id']}")
    rows = client.get(f"{API}/activity").json()
    assert [(r["kind"], r["name"], r["amount"]) for r in rows] == [
        ("deleted", "High value", None),
        ("updated", None, None),
        ("release", None, 5_000_000),
        ("created", "High value", None),
    ]
    assert [r["kind"] for r in client.get(f"{API}/activity?subject=payment").json()] == ["release"]


def test_rules_show_how_their_cases_turned_out(client: TestClient, payment: Json, high_value: Json) -> None:
    for name, decision in (("a", "confirm_fraud"), ("b", "release"), ("c", None)):
        pay(client, payment, id=name, amount=5_000_000)
        if decision:
            client.post(f"{API}/payments/{name}/decision", json={"decision": decision})
    [rule] = client.get(f"{API}/rules").json()
    assert {k: rule[k] for k in ("hits", "open", "confirmed", "released")} == {
        "hits": 3,
        "open": 1,
        "confirmed": 1,
        "released": 1,
    }


def test_very_large_amounts_survive(client: TestClient, payment: Json) -> None:
    assert pay(client, payment, amount=9_999_999_999.99)["amount"] == 9_999_999_999.99
