"""One error shape for every failure: RFC 9457 problem details."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from countersign.domain.errors import Conflict, CountersignError, NotFound, RuleError

log = logging.getLogger(__name__)


def problem(status: int, title: str, detail: str, **extra: Any) -> JSONResponse:
    body = {"type": "about:blank", "title": title, "status": status, "detail": detail, **extra}
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


def install(app: FastAPI) -> None:
    @app.exception_handler(CountersignError)
    async def _domain(_: Request, exc: CountersignError) -> JSONResponse:
        status = 404 if isinstance(exc, NotFound) else 409 if isinstance(exc, Conflict) else 422
        extra = {"column": exc.column} if isinstance(exc, RuleError) else {}
        return problem(status, exc.title, exc.detail, **extra)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {
                "field": ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path")),
                "message": e["msg"],
            }
            for e in exc.errors()
        ]
        return problem(422, "Invalid input", "Some fields need attention.", fields=fields)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException) -> JSONResponse:
        return problem(exc.status_code, "Request failed", str(exc.detail))

    @app.exception_handler(DataError)
    async def _unstorable(_: Request, exc: DataError) -> JSONResponse:
        log.warning("The database refused a value: %s", exc.orig)
        return problem(422, "Invalid input", "Something in this request cannot be stored.")

    # Locked for too long, restarting, or out of connections. All of these pass, so say so.
    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    async def _busy(_: Request, exc: Exception) -> JSONResponse:
        log.error("The database is not available: %s", exc)
        response = problem(503, "Busy", "The database is not available right now. Try again in a few seconds.")
        response.headers["Retry-After"] = "5"
        return response

    # Anything else is caught by observability.Observe, which knows the request id.
