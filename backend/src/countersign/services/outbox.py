"""Alerts sent outside the app, to one webhook.

A transactional outbox: the row that says "tell someone" is saved in the same transaction as the case it is about, so
neither can exist without the other. A background thread sends what is waiting and tries again when that fails. An
alert may arrive twice, if the receiver took it but its answer was lost. It is never dropped without a trace.
"""

import hashlib
import hmac
import json
import logging
import threading
import time
from collections.abc import Sequence
from datetime import timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from countersign.config import Settings
from countersign.db.models import Delivery, Event, Payment, utcnow
from countersign.observability import WEBHOOKS
from countersign.services.payments import WITH_REASON, reason

log = logging.getLogger(__name__)

#: Set in ``Session.info`` when there is a webhook to tell. The demo data is loaded without it.
ANNOUNCE = "announce"

BATCH = 50
LINES = 5
TIMEOUT = 5
#: While one worker sends an alert, others leave it alone for this long.
LEASE = timedelta(seconds=60)
MAX_ATTEMPTS = 20
SLOWEST_RETRY = timedelta(hours=1)
POLL_SECONDS = 2.0


def enqueue(session: Session, events: Sequence[Event]) -> None:
    """Call before committing the events."""
    if session.info.get(ANNOUNCE):
        session.flush()
        session.add_all(Delivery(event_id=event.id) for event in events)


def retry_after(attempts: int) -> timedelta:
    """5 s, 10 s, 20 s and so on, up to an hour. Twenty attempts take about ten hours."""
    return min(timedelta(seconds=5 * 2 ** (attempts - 1)), SLOWEST_RETRY)


class _NoRedirects(HTTPRedirectHandler):
    """Following one would turn the POST into a GET, and then report a success that never happened."""

    def redirect_request(self, *_: Any) -> None:
        return None


class Dispatcher:
    def __init__(self, sessions: sessionmaker[Session], settings: Settings) -> None:
        self._sessions = sessions
        self._url = settings.webhook_url.get_secret_value()
        self._secret = settings.webhook_secret.get_secret_value().encode()
        self._link = settings.public_url.rstrip("/")
        self._opener = build_opener(_NoRedirects)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="webhook", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(TIMEOUT + 1)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                busy = self.send_waiting()
            except Exception:  # The thread must outlive a database that is briefly away.
                log.exception("Could not work through the waiting alerts")
                busy = False
            if not busy:
                self._stop.wait(POLL_SECONDS)

    def send_waiting(self) -> bool:
        """Send one batch. Returns whether it is worth asking again at once."""
        with self._sessions() as session:
            ids = self._claim(session)
            if not ids:
                return False
            body = self._body(session, ids)
            error = self._post(body)
            if error is None:
                session.execute(
                    update(Delivery).where(Delivery.id.in_(ids)).values(delivered_at=utcnow(), last_error=None)
                )
            else:
                self._put_back(session, ids, error)
            session.commit()
            WEBHOOKS.labels("failed" if error else "delivered").inc()
            return error is None

    def _claim(self, session: Session) -> list[int]:
        now = utcnow()
        due = (
            select(Delivery.id)
            .where(Delivery.delivered_at.is_(None), Delivery.gave_up_at.is_(None), Delivery.next_attempt_at <= now)
            .order_by(Delivery.id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
        claimed = session.scalars(
            update(Delivery)
            .where(Delivery.id.in_(due.scalar_subquery()))
            .values(attempts=Delivery.attempts + 1, next_attempt_at=now + LEASE)
            .returning(Delivery.id)
            .execution_options(synchronize_session=False)
        ).all()
        session.commit()
        return sorted(claimed)

    def _put_back(self, session: Session, ids: Sequence[int], error: str) -> None:
        for delivery in session.scalars(select(Delivery).where(Delivery.id.in_(ids))):
            delivery.last_error = error[:200]
            if delivery.attempts >= MAX_ATTEMPTS:
                delivery.gave_up_at = utcnow()
                log.error("Gave up on the alert for event %d after %d attempts", delivery.event_id, delivery.attempts)
            else:
                delivery.next_attempt_at = utcnow() + retry_after(delivery.attempts)
        log.warning("The alert webhook failed (%s). %d alerts will be tried again.", error, len(ids))

    def _body(self, session: Session, ids: Sequence[int]) -> bytes:
        rows = session.execute(
            select(Event, Payment)
            .join(Delivery, Delivery.event_id == Event.id)
            .join(Payment, Payment.id == Event.subject_id)
            .where(Delivery.id.in_(ids))
            .options(*WITH_REASON)
            .order_by(Event.id)
        ).all()
        alerts = [
            {
                "event_id": event.id,
                "kind": event.kind,
                "payment_id": payment.id,
                "amount": payment.amount_minor / 100,
                "outcome": payment.outcome,
                "reason": reason(payment),
                "url": f"{self._link}/cases/{payment.id}",
            }
            for event, payment in rows
        ]
        lines = [f"₹{a['amount']:,.2f} {a['kind']}: {a['reason']} {a['url']}" for a in alerts[:LINES]]
        if len(alerts) > LINES:
            lines.append(f"and {len(alerts) - LINES} more: {self._link}")
        heading = "1 case needs a decision" if len(alerts) == 1 else f"{len(alerts)} cases need a decision"
        # Slack, Mattermost and Google Chat show "text". Other receivers can use "alerts".
        return json.dumps({"text": "\n".join([heading, *lines]), "alerts": alerts}).encode()

    def _post(self, body: bytes) -> str | None:
        """Send it. Returns what went wrong, if anything."""
        headers = {"Content-Type": "application/json", "User-Agent": "Countersign"}
        if self._secret:
            now = str(int(time.time()))
            signature = hmac.new(self._secret, now.encode() + b"." + body, hashlib.sha256).hexdigest()
            headers["Countersign-Signature"] = f"t={now},v1={signature}"
        try:
            # The address comes from the operator's settings, and those only accept http and https.
            with self._opener.open(Request(self._url, body, headers), timeout=TIMEOUT):  # noqa: S310
                return None
        except HTTPError as exc:
            return f"HTTP {exc.code}"
        except (URLError, OSError) as exc:
            return str(getattr(exc, "reason", exc)) or type(exc).__name__
