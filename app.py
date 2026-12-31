"""Runs Countersign on Vercel. Everywhere else, use ``make run`` or the Dockerfile."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend" / "src"))
# Vercel's database integration sets DATABASE_URL. SQLAlchemy needs the driver's name in the address.
os.environ["COUNTERSIGN_DATABASE_URL"] = "postgresql+psycopg://" + os.environ["DATABASE_URL"].partition("://")[2]

from fastapi import FastAPI
from starlette.types import ASGIApp, Receive, Scope, Send

from countersign.main import create_app


class VisitorAddress:
    """Vercel sets X-Real-IP itself, so wrong passwords are counted for the visitor and not for Vercel's proxy."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            address = dict(scope["headers"]).get(b"x-real-ip", b"").decode()
            if address:
                scope = {**scope, "client": (address, 0)}
        await self._app(scope, receive, send)


app: FastAPI = create_app()
app.add_middleware(VisitorAddress)
