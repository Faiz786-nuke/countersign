"""What is refused before any of our code looks at it."""

from collections.abc import Collection
from contextlib import suppress

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from countersign.api.errors import problem

#: Plenty for any JSON this API accepts.
JSON_MAX_BYTES = 100_000
#: Room for the wrapping that a browser puts around an uploaded file.
UPLOAD_EXTRA_BYTES = 10_000
UPLOAD_PATH = "/api/v1/payments/import"


class _TooLarge(Exception):
    pass


class Limits:
    """Checks the Host header and the size of the body.

    Host matters even on localhost. Another site can point its own name at 127.0.0.1 (DNS rebinding), and a browser
    would then treat this app as part of that site.
    """

    def __init__(self, app: ASGIApp, hosts: Collection[str], upload_max_bytes: int) -> None:
        self._app = app
        self._hosts = hosts
        self._upload = upload_max_bytes + UPLOAD_EXTRA_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        # Load balancers check health by address, and the answer gives nothing away.
        if not (scope["path"].startswith("/api/v1/health") or self._knows(headers.get("host", ""))):
            detail = "This host name is not in COUNTERSIGN_ALLOWED_HOSTS."
            await problem(400, "Unknown host", detail)(scope, receive, send)
            return

        limit = self._upload if scope["path"] == UPLOAD_PATH else JSON_MAX_BYTES
        too_large = f"Send at most {limit // 1000:,} kB."
        if int(headers.get("content-length", "0")) > limit:
            await problem(413, "Too large", too_large)(scope, receive, send)
            return

        received, answered = 0, False

        # A chunked body does not announce its size, so count as it arrives. Layers further in may turn the exception
        # into an answer of their own. That one is dropped, and the caller gets the real reason.
        async def _receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise _TooLarge
            return message

        async def _send(message: Message) -> None:
            nonlocal answered
            if received <= limit or answered:
                answered = True
                await send(message)

        with suppress(_TooLarge):
            await self._app(scope, _receive, _send)
        if received > limit and not answered:
            await problem(413, "Too large", too_large)(scope, receive, send)

    def _knows(self, host: str) -> bool:
        name = host[: host.find("]") + 1] if host.startswith("[") else host.partition(":")[0]
        return "*" in self._hosts or name.lower() in self._hosts
