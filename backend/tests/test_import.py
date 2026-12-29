from typing import Any

from fastapi.testclient import TestClient

API = "/api/v1"
HEADER = "id,amount,channel,payment_mode,gateway_bank,browser\n"


def upload(client: TestClient, text: str | bytes) -> Any:
    content = text.encode() if isinstance(text, str) else text
    return client.post(f"{API}/payments/import", files={"file": ("payments.csv", content, "text/csv")})


def test_rules_apply_to_csv_values(client: TestClient, high_value: dict[str, Any]) -> None:
    """Prototype: CSV amounts arrived as text, so the high-value rule was skipped without a word."""
    body = upload(client, HEADER + "A,5000000,mobile,0,6,12\nB,200,web,0,6,12\n").json()
    assert (body["accepted"], body["blocked"], body["passed"]) == (2, 1, 1)
    assert client.get(f"{API}/payments").json()["items"][0]["id"] == "A"


def test_good_rows_survive_bad_ones(client: TestClient) -> None:
    upload(client, HEADER + "OLD,10,web,0,6,12\n")
    body = upload(client, HEADER + "A,abc,web,0,6,12\nB,10,web,0,6,12\nB,10,web,0,6,12\nOLD,10,web,0,6,12\n").json()
    assert (body["accepted"], body["rejected"]) == (1, 3)
    assert [p["line"] for p in body["problems"]] == [2, 4, 5]
    assert "amount" in body["problems"][0]["message"]


def test_accepts_the_dataset_columns_and_quoted_values(client: TestClient) -> None:
    text = (
        "\ufefftransaction_id_anonymous,transaction_amount,transaction_channel,transaction_payment_mode_anonymous,"
        "payment_gateway_bank_anonymous,payer_browser_anonymous,transaction_date,is_fraud\n"
        '"X-1","3606.0",w,10,0,2993,2024-11-01 03:00:06,0\n'
    )
    assert upload(client, text).json()["accepted"] == 1
    stored = client.get(f"{API}/payments/X-1").json()
    assert stored["channel"] == "web"
    assert stored["occurred_at"].startswith("2024-10-31T21:30:06")


def test_refuses_unusable_files(client: TestClient) -> None:
    for content, message in [
        ("id,amount\nA,1\n", "missing these columns"),
        (HEADER, "no payments"),
        ("", "missing these columns"),
        (b"\xff\xfe\x00", "not UTF-8"),
        (HEADER + "A,1,web,0,6,12\n" * 5001, "at most 5,000"),
    ]:
        response = upload(client, content)
        assert response.status_code == 422
        assert message in response.json()["detail"]
