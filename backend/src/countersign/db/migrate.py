"""Running migrations from code, so the CLI and the tests use the same path."""

from alembic import command
from alembic.config import Config

from countersign.config import BACKEND_DIR


def alembic_config(url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def upgrade(url: str) -> None:
    command.upgrade(alembic_config(url), "head")
