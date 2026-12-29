"""Alerts sent to a webhook, against a real receiver on localhost."""

import hashlib
import hmac
import json
import threading
from collections.abc import Iterator
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from countersign.config import Settings
from countersign.db.migrate import upgrade
from countersign.db.models import Delivery, utcnow
from countersign.db.session import make_engine, make_sessions
from countersign.main import create_app
from countersign.services.outbox import MAX_ATTEMPTS, SLOWEST_RETRY, Dispatcher, retry_after

API = "/api/v1"
Json = dict[str, Any]


class Receiver(HTTPServer):
    answer = 200

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.received: list[tuple[dict[str, str], bytes]] = []


class _Handler(BaseHTTPRequestHandler):
    server: Receiver

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append((dict(self.headers), body))
        self.send_response(self.server.answer)
        if self.server.answer == 302:
            self.send_header("Location", "/elsewhere")
        self.end_headers()

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    server = Receiver()
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture
def desk(settings: Settings, receiver: Receiver) -> Iterator[tuple[TestClient, Dispatcher]]:
    """The app with a webhook. Its own thread is not started, so that the tests decide when alerts are sent."""
    upgrade(settings.database_url)
    extra = {"webhook_url": f"http://127.0.0.1:{receiver.server_port}/", "webhook_secret": "shh"}
    configured = Settings(**{**settings.model_dump(), **extra}, _env_file=None)
    app = create_app(configured)
    client = TestClient(app)
    client.post(f"{API}/rules", json={"name": "High value", "condition": "amount > 1000000", "effect": "block"})
    yield client, Dispatcher(app.state.sessions, configured)


def due_now(client: TestClient) -> None:
    with client.app.state.sessions() as session:  # type: ignore[attr-defined]
        session.execute(update(Delivery).values(next_attempt_at=utcnow()))
        session.commit()


def deliveries(client: TestClient) -> list[Delivery]:
    with client.app.state.sessions() as session:  # type: ignore[attr-defined]
        return list(session.scalars(select(Delivery).order_by(Delivery.id)))


def test_new_cases_and_reports_reach_the_webhook_once(
    desk: tuple[TestClient, Dispatcher], receiver: Receiver, payment: Json
) -> None:
    client, dispatcher = desk
    client.post(f"{API}/payments", json=payment)  # passes, so nobody is told
    assert dispatcher.send_waiting() is False

    client.post(f"{API}/payments", json={**payment, "id": "BIG", "amount": 5_000_000})
    client.post(f"{API}/reports", json={"payment_id": "PAY-1", "reporter": "City Bank", "details": "Stolen"})
    assert dispatcher.send_waiting() is True
    assert dispatcher.send_waiting() is False

    [(headers, body)] = receiver.received
    sent = json.loads(body)
    assert [(a["kind"], a["payment_id"]) for a in sent["alerts"]] == [("flagged", "BIG"), ("reported", "PAY-1")]
    assert sent["alerts"][0]["url"] == "http://localhost:8000/cases/BIG"
    assert "2 cases need a decision" in sent["text"]
    assert "payer-1" not in body.decode()  # who paid stays here

    time, signature = (part.split("=")[1] for part in headers["Countersign-Signature"].split(","))
    assert hmac.compare_digest(signature, hmac.new(b"shh", f"{time}.".encode() + body, hashlib.sha256).hexdigest())


@pytest.mark.parametrize("answer", [500, 302])
def test_a_failed_alert_is_tried_again_later(
    desk: tuple[TestClient, Dispatcher], receiver: Receiver, payment: Json, answer: int
) -> None:
    client, dispatcher = desk
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    receiver.answer = answer
    assert dispatcher.send_waiting() is False
    assert dispatcher.send_waiting() is False  # not due yet
    assert len(receiver.received) == 1
    [waiting] = deliveries(client)
    assert (waiting.attempts, waiting.last_error, waiting.delivered_at) == (1, f"HTTP {answer}", None)

    receiver.answer = 200
    due_now(client)
    dispatcher.send_waiting()
    [done] = deliveries(client)
    assert done.delivered_at and done.last_error is None


def test_it_gives_up_in_the_end_and_says_so(
    desk: tuple[TestClient, Dispatcher], receiver: Receiver, payment: Json, caplog: pytest.LogCaptureFixture
) -> None:
    client, dispatcher = desk
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    receiver.answer = 500
    for _ in range(MAX_ATTEMPTS + 2):
        due_now(client)
        dispatcher.send_waiting()
    assert len(receiver.received) == MAX_ATTEMPTS
    assert deliveries(client)[0].gave_up_at
    assert "Gave up" in caplog.text


def test_two_instances_do_not_send_the_same_alert(
    desk: tuple[TestClient, Dispatcher], receiver: Receiver, payment: Json
) -> None:
    client, dispatcher = desk
    for n in range(5):
        client.post(f"{API}/payments", json={**payment, "id": f"P{n}", "amount": 5_000_000})
    threads = [threading.Thread(target=dispatcher.send_waiting) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ids = [a["payment_id"] for _, body in receiver.received for a in json.loads(body)["alerts"]]
    assert sorted(ids) == [f"P{n}" for n in range(5)]


def test_the_app_sends_by_itself(settings: Settings, receiver: Receiver, payment: Json) -> None:
    upgrade(settings.database_url)
    extra = {"webhook_url": f"http://127.0.0.1:{receiver.server_port}/"}
    with TestClient(create_app(Settings(**{**settings.model_dump(), **extra}, _env_file=None))) as client:
        client.post(f"{API}/rules", json={"name": "All", "condition": "amount > 0", "effect": "review"})
        client.post(f"{API}/payments", json=payment)
        for _ in range(60):
            if receiver.received:
                break
            threading.Event().wait(0.1)
    assert len(receiver.received) == 1


def test_nothing_is_queued_without_a_webhook(client: TestClient, payment: Json, high_value: Json) -> None:
    client.post(f"{API}/payments", json={**payment, "amount": 5_000_000})
    assert deliveries(client) == []


def test_retries_slow_down() -> None:
    waits = [retry_after(n) for n in range(1, MAX_ATTEMPTS)]
    assert waits == sorted(waits)
    assert (waits[0], retry_after(30)) == (timedelta(seconds=5), SLOWEST_RETRY)


def test_an_unreachable_webhook_does_not_slow_payments(settings: Settings, payment: Json) -> None:
    upgrade(settings.database_url)
    engine = make_engine(settings.database_url)
    configured = Settings(**{**settings.model_dump(), "webhook_url": "http://127.0.0.1:9/"}, _env_file=None)
    sessions = make_sessions(engine, announce=True)
    client = TestClient(create_app(configured))
    client.post(f"{API}/rules", json={"name": "All", "condition": "amount > 0", "effect": "review"})
    assert client.post(f"{API}/payments", json=payment).status_code == 201
    assert Dispatcher(sessions, configured).send_waiting() is False
    assert "refused" in str(deliveries(client)[0].last_error)
    engine.dispose()
