"""Request ids, logs and metrics.

Metrics are module-level, as the Prometheus client expects, and are served at ``/metrics``.
"""

import json
import logging
import re
import time
from contextvars import ContextVar
from uuid import uuid4

from prometheus_client import Counter, Gauge, Histogram
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from countersign.api.errors import problem

log = logging.getLogger("countersign.access")

REQUESTS = Histogram(
    "countersign_request_seconds",
    "Time to answer a request",
    ["method", "route", "status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
PAYMENTS = Counter("countersign_payments_total", "Payments recorded", ["outcome", "source"])
BROKEN_RULES = Counter("countersign_broken_rules_total", "Times an active rule was skipped because it cannot be read")
WEBHOOKS = Counter("countersign_webhook_calls_total", "Calls to the alert webhook", ["result"])
OPEN_CASES = Gauge("countersign_open_cases", "Cases waiting for a decision")
WAITING_WEBHOOKS = Gauge("countersign_webhook_waiting", "Alerts not delivered to the webhook yet")

REQUEST_ID = ContextVar("request_id", default="-")
_USABLE_ID = re.compile(r"[A-Za-z0-9_.\-]{8,64}")

#: Asked for every few seconds by machines. Logged only when something is wrong.
QUIET = ("/api/v1/health", "/api/v1/alerts", "/metrics", "/assets")


class Observe:
    """Outermost layer: names every request, times it, and turns a crash into an answer the caller can quote."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        given = Headers(scope=scope).get("x-request-id", "")
        request_id = given if _USABLE_ID.fullmatch(given) else uuid4().hex
        token = REQUEST_ID.set(request_id)
        started, status = time.perf_counter(), 0

        async def _send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self._app(scope, receive, _send)
        except Exception:
            log.exception("Unhandled error on %s %s", scope["method"], scope["path"])
            if status:  # Too late to change the answer.
                raise
            detail = f"Something failed on the server. Its log has the details under {request_id}."
            await problem(500, "Server error", detail)(scope, receive, _send)
        finally:
            seconds = time.perf_counter() - started
            # The route's pattern, not the address, so that each payment does not become its own series.
            route = getattr(scope.get("route"), "path", "other")
            REQUESTS.labels(scope["method"], route, status).observe(seconds)
            quiet = status < 400 and scope["path"].startswith(QUIET)
            # No query string: searches contain payer ids.
            log.log(
                logging.DEBUG if quiet else logging.INFO,
                "%s %s %d %.0f ms",
                scope["method"],
                scope["path"],
                status,
                seconds * 1000,
            )
            REQUEST_ID.reset(token)


class _AddRequestId(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = REQUEST_ID.get()
        return True


class _Json(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def configure_logging(*, as_json: bool) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(_AddRequestId())
    text = logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s")
    handler.setFormatter(_Json() if as_json else text)
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    logging.getLogger("alembic").setLevel(logging.WARNING)
