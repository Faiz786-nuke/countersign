"""Engine and session setup, and the one lock that scoring needs."""

from collections.abc import Collection
from pathlib import Path
from typing import Any
from zlib import crc32

from sqlalchemy import Engine, create_engine, event, func, make_url, select, text
from sqlalchemy.orm import Session, sessionmaker

#: First half of the Postgres advisory lock keys, so they cannot clash with someone else's.
PAYER_LOCKS = 1
#: Many payers share one lock, because an import can bring thousands and Postgres has room for a few thousand locks.
LOCK_BUCKETS = 256


def make_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=10, pool_timeout=10)

    if parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 10}, pool_timeout=10)

    @event.listens_for(engine, "connect")
    def _pragmas(connection: Any, _: Any) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def make_sessions(engine: Engine, **info: object) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False, info=info)


def begin_write(session: Session) -> bool:
    """On SQLite, take the write lock now, so that what is read next cannot change before it is written.

    Other databases lock rows instead. Returns whether the whole database is now locked.
    """
    connection = session.connection()
    if connection.dialect.name != "sqlite":
        return False
    if not connection.connection.driver_connection.in_transaction:  # type: ignore[union-attr]
        session.execute(text("BEGIN IMMEDIATE"))
    return True


def lock_payers(session: Session, payers: Collection[str]) -> None:
    """Hold back other payments by these payers until this transaction ends.

    Without it, payments that arrive together each count the others before any of them is saved, and all of them see a
    count of one. A burst is the one pattern that arrives together, so the rule for it would miss exactly its target.

    Call this before writing.
    """
    if begin_write(session):
        return
    # Always in the same order, or two imports could wait for each other forever.
    for bucket in sorted({crc32(payer.encode()) % LOCK_BUCKETS for payer in payers}):
        session.execute(select(func.pg_advisory_xact_lock(PAYER_LOCKS, bucket)))
