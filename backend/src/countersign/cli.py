"""Command line: ``countersign setup | train | serve``."""

import argparse
import errno
import json
import logging
import socket
from pathlib import Path

from countersign.config import get_settings
from countersign.observability import configure_logging

log = logging.getLogger(__name__)

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def _check_port(host: str, port: int) -> None:
    """Stop with an explanation if something is already listening, which is usually an older copy of this app."""
    try:
        socket.create_server((host, port), family=socket.AF_INET6 if ":" in host else socket.AF_INET).close()
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"\nPort {port} is already in use, most likely by a copy of Countersign that is still running.\n"
            f"Press Ctrl+C in its terminal, or stop it with:  kill $(lsof -ti tcp:{port} -s tcp:listen)\n"
            f"Or run this one beside it:  make run PORT={port + 1}\n"
        ) from None


def main() -> None:
    parser = argparse.ArgumentParser(prog="countersign", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help="create or upgrade the database")
    setup.add_argument("--demo", action="store_true", help="fill an empty database with demo payments")
    commands.add_parser("train", help="train and evaluate the ranking model")
    backup = commands.add_parser("backup", help="copy the SQLite database, safely, while the app runs")
    backup.add_argument("target", nargs="?", type=Path, help="defaults to var/backups, named by date")
    serve = commands.add_parser("serve", help="run the application")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(as_json=settings.log_json)

    if args.command == "setup":
        from countersign.db.migrate import upgrade
        from countersign.db.session import make_engine, make_sessions
        from countersign.ml.predictor import Predictor
        from countersign.seed import seed, seed_reports

        upgrade(settings.database_url)
        if args.demo:
            engine = make_engine(settings.database_url)
            with make_sessions(engine)() as session:
                count = seed(session, Predictor(settings.model_dir), settings)
                reports = seed_reports(session, settings)
            engine.dispose()
            print(f"Added {count:,} demo payments and {reports} fraud reports.")
    elif args.command == "train":
        from countersign.ml.train import train

        print(json.dumps(train(settings.dataset_path, settings.model_dir), indent=2))
    elif args.command == "backup":
        from countersign.db.backup import back_up

        print(f"Saved and checked {back_up(settings.database_url, args.target)}")
    else:
        import uvicorn

        from countersign.db.migrate import upgrade

        _check_port(args.host, args.port)  # before the upgrade, which an older copy might not expect
        upgrade(settings.database_url)  # so that updating the code and restarting is enough
        if args.host not in LOOPBACK and not settings.users:
            log.warning(
                "Anyone who can reach %s can use this app. Set COUNTERSIGN_USERS to turn sign-in on.", args.host
            )
        uvicorn.run(
            "countersign.main:create_app",
            factory=True,
            host=args.host,
            port=args.port,
            reload=args.reload,
            log_config=None,  # ours is already in place
            access_log=False,  # observability.Observe writes one with timings and request ids
            timeout_graceful_shutdown=20,
        )


if __name__ == "__main__":
    main()
