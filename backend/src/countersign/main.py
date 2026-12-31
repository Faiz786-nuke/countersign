"""Application factory."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from countersign import __version__
from countersign.api import auth, errors
from countersign.api.limits import Limits
from countersign.api.routes import metrics, router
from countersign.config import Settings, get_settings
from countersign.db.session import make_engine, make_sessions
from countersign.ml.predictor import Predictor
from countersign.observability import Observe
from countersign.services.outbox import ANNOUNCE, Dispatcher

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
}
DOCS = ("/docs", "/openapi.json")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_sessions(engine, **{ANNOUNCE: bool(settings.webhook_url)})

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        dispatcher = Dispatcher(sessions, settings) if settings.webhook_url else None
        if dispatcher:
            dispatcher.start()
        yield
        if dispatcher:
            dispatcher.stop()
        engine.dispose()

    app = FastAPI(title="Countersign", version=__version__, lifespan=lifespan, redoc_url=None)
    app.state.settings = settings
    app.state.sessions = sessions
    app.state.predictor = Predictor(settings.model_dir)

    auth.install(app, settings.accounts, public_view=settings.public_view)
    app.add_middleware(Limits, hosts=settings.hosts, upload_max_bytes=settings.import_max_bytes)

    # Added after sign-in, so it wraps it and refusals carry these headers too.
    @app.middleware("http")
    async def _headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        if request.url.path not in DOCS:  # the interactive API docs load their script from a CDN
            for name, value in HEADERS.items():
                response.headers.setdefault(name, value)
        return response

    app.add_middleware(Observe)
    errors.install(app)
    app.include_router(router)
    app.include_router(metrics)

    @app.get(auth.SIGN_IN_PATH, include_in_schema=False)
    def sign_in() -> RedirectResponse:
        """Sign-in has asked for the password by the time this runs."""
        return RedirectResponse("/", 303)

    _serve_client(app, settings)
    return app


def _serve_client(app: FastAPI, settings: Settings) -> None:
    """Serve the built client, if there is one, from the same origin as the API."""
    index = settings.static_dir / "index.html"
    if not index.exists():
        logging.getLogger(__name__).info("No client build at %s; serving the API only", settings.static_dir)
        return
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")
    root = settings.static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def client(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "There is nothing at this address.")
        file = (root / path).resolve()
        return FileResponse(file if file.is_file() and file.is_relative_to(root) else index)
