"""Copying the database while the app is using it."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlalchemy import make_url


def back_up(url: str, target: Path | None = None) -> Path:
    """Copy a SQLite database and check the copy. Copying the file by hand would miss what is still in the WAL."""
    source = make_url(url)
    if source.get_backend_name() != "sqlite" or not source.database:
        raise SystemExit("This copies SQLite databases. Use pg_dump for Postgres.")
    target = target or Path(source.database).parent / "backups" / f"countersign-{datetime.now():%Y%m%d-%H%M%S}.db"
    if target.exists():
        raise SystemExit(f"{target} already exists. Choose another name.")
    if not Path(source.database).exists():
        raise SystemExit(f"There is no database at {source.database}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source.database)) as live, closing(sqlite3.connect(target)) as copy:
        live.backup(copy)
        [result] = copy.execute("PRAGMA integrity_check").fetchone()
    if result != "ok":
        raise SystemExit(f"The copy at {target} is damaged: {result}")
    return target
