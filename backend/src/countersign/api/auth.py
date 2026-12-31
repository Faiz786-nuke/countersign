"""Optional sign-in with HTTP Basic, for when the app is reachable by more than one person.

Basic was chosen because browsers and API clients both speak it already. It sends the password with every request, so
it needs HTTPS in front. Without COUNTERSIGN_USERS set, there is no sign-in and the app should stay on localhost.

With COUNTERSIGN_PUBLIC_VIEW on, people without a password can look but not change anything. This is decided here, for
every request, so a new endpoint that changes something is closed to them until it is listed below.
"""

import base64
import binascii
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from secrets import compare_digest

from fastapi import FastAPI, Request, Response

from countersign.api.errors import problem
from countersign.config import Account

#: Used in the history when sign-in is off.
ANONYMOUS = Account("analyst", "", partner=False)
#: Someone looking around a public demo.
VISITOR = Account("visitor", "", partner=False)
#: Load balancers have no password.
OPEN_PATHS = {"/api/v1/health", "/api/v1/health/live"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
#: Everything a partner may do.
PARTNER_CAN = {("POST", "/api/v1/reports")}
#: What a visitor may send. Both work something out and save nothing.
VISITOR_CAN = {("POST", "/api/v1/payments/preview"), ("POST", "/api/v1/rules/backtest")}
SIGN_IN_PATH = "/sign-in"
#: Asks even a visitor for a password: the way in, and figures that are only for whoever runs the app.
NEVER_PUBLIC = {SIGN_IN_PATH, "/metrics"}


class Guesses:
    """Wrong passwords per address in the last minute.

    Kept in memory, so each instance counts its own. Behind a proxy, start uvicorn with FORWARDED_ALLOW_IPS set, or
    every visitor will look like one address.
    """

    LIMIT = 10
    WINDOW = 60.0
    REMEMBERED = 10_000

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._wrong: dict[str, deque[float]] = {}

    def wait(self, address: str) -> int:
        """Seconds until this address may try again."""
        recent = self._recent(address)
        return max(1, round(recent[0] + self.WINDOW - self._clock())) if len(recent) >= self.LIMIT else 0

    def wrong(self, address: str) -> None:
        if len(self._wrong) >= self.REMEMBERED:
            for known in list(self._wrong):
                self._recent(known)
        self._wrong.setdefault(address, deque(maxlen=self.LIMIT)).append(self._clock())

    def _recent(self, address: str) -> deque[float]:
        times = self._wrong.get(address, deque())
        while times and times[0] <= self._clock() - self.WINDOW:
            times.popleft()
        if not times:
            self._wrong.pop(address, None)
        return times


def _signed_in(header: str, accounts: Mapping[str, Account]) -> Account | None:
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        name, _, password = base64.b64decode(encoded, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return None
    account = accounts.get(name)
    # Compare even when the name is unknown, so that the time taken does not reveal which names exist.
    matches = compare_digest(password.encode(), (account.password if account else "").encode())
    return account if matches else None


def install(app: FastAPI, accounts: Mapping[str, Account], *, public_view: bool = False) -> None:
    guesses = Guesses()

    @app.middleware("http")
    async def _auth(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # A browser attaches a remembered password to requests that other sites start, so refuse those outright.
        if request.method not in SAFE_METHODS and request.headers.get("sec-fetch-site") == "cross-site":
            return problem(403, "Forbidden", "Changes can only be made from this site.")
        request.state.account = ANONYMOUS
        path = request.url.path
        header = request.headers.get("authorization", "")
        if accounts and public_view and not header and path not in NEVER_PUBLIC:
            if request.method not in SAFE_METHODS and (request.method, path) not in VISITOR_CAN:
                return problem(403, "Read-only", "This demo is read-only. Sign in to make changes.")
            request.state.account = VISITOR
        elif accounts and path not in OPEN_PATHS:
            address = request.client.host if request.client else ""
            if wait := guesses.wait(address):
                response = problem(429, "Too many attempts", f"Too many wrong passwords. Try again in {wait} seconds.")
                response.headers["Retry-After"] = str(wait)
                return response
            account = _signed_in(header, accounts)
            if account is None:
                if header:  # Browsers always ask once without a password.
                    guesses.wrong(address)
                response = problem(401, "Sign in", "Sign in with your name and password.")
                response.headers["WWW-Authenticate"] = 'Basic realm="Countersign", charset="UTF-8"'
                return response
            if account.partner and (request.method, path) not in PARTNER_CAN:
                return problem(403, "Forbidden", "This account can only report fraud, with POST /api/v1/reports.")
            request.state.account = account
        return await call_next(request)
