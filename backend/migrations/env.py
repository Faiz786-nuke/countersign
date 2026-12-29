from typing import Any, Literal

from alembic import context
from sqlalchemy import text

from countersign.config import get_settings
from countersign.db.models import Base, UTCDateTime
from countersign.db.session import make_engine

url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url


def render_item(kind: str, item: Any, _: Any) -> str | Literal[False]:
    """Write the plain column type, so migrations keep working when application code moves."""
    return "sa.DateTime(timezone=True)" if kind == "type" and isinstance(item, UTCDateTime) else False


engine = make_engine(url)
with engine.connect() as connection:
    context.configure(
        connection=connection, target_metadata=Base.metadata, render_as_batch=True, render_item=render_item
    )
    with context.begin_transaction():
        if connection.dialect.name == "postgresql":  # Several instances may start at once. One upgrades, the rest wait.
            connection.execute(text("SELECT pg_advisory_xact_lock(0, 0)"))
        context.run_migrations()
engine.dispose()
