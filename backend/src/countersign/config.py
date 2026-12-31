"""Settings, read from the environment (prefix ``COUNTERSIGN_``) or a local ``.env``."""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


@dataclass(frozen=True, slots=True)
class Account:
    name: str
    password: str = field(repr=False)
    partner: bool


def _pairs(value: SecretStr) -> dict[str, str]:
    pairs = (pair.partition(":") for pair in filter(None, value.get_secret_value().split(",")))
    return {name.strip(): password for name, _, password in pairs}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COUNTERSIGN_", env_file=".env", extra="ignore", protected_namespaces=()
    )

    database_url: str = f"sqlite:///{PROJECT_DIR / 'var' / 'countersign.db'}"
    model_dir: Path = BACKEND_DIR / "models"
    static_dir: Path = PROJECT_DIR / "frontend" / "dist"
    dataset_path: Path = PROJECT_DIR / "data" / "transactions_train.csv"

    #: Share of ordinary traffic the review team has time to look at. Sets the model's threshold.
    review_budget: float = Field(default=0.005, gt=0, le=0.2)
    #: Rules such as ``hour < 5`` mean local time where the payments happen.
    timezone: str = "Asia/Kolkata"

    #: Turns sign-in on. ``name:password`` pairs separated by commas, so neither can contain a comma.
    users: SecretStr = SecretStr("")
    #: Banks and merchants, written the same way. They can report fraud under their own name, and nothing else.
    partners: SecretStr = SecretStr("")
    #: Lets people without a password look at everything and change nothing. Everything they can see must be demo data.
    public_view: bool = False
    #: Names this app is reached by, separated by commas. Requests for any other name are refused.
    allowed_hosts: str = "localhost,127.0.0.1,[::1]"

    #: Where to send new cases, for example a Slack incoming webhook. Empty turns it off.
    webhook_url: SecretStr = SecretStr("")
    #: Signs what is sent, so the receiver can tell it came from here.
    webhook_secret: SecretStr = SecretStr("")
    #: Used for links in alerts.
    public_url: str = "http://localhost:8000"

    #: One JSON object per line, for log collectors.
    log_json: bool = False

    import_max_bytes: int = 5_000_000
    import_max_rows: int = 5_000

    @field_validator("users", "partners")
    @classmethod
    def _check_users(cls, value: SecretStr) -> SecretStr:
        # A malformed value must stop the app. Ignoring it would quietly leave the app without sign-in.
        for pair in filter(None, value.get_secret_value().split(",")):
            name, _, password = pair.partition(":")
            if not name.strip() or not password:
                raise ValueError("must look like name:password,name:password")
        return value

    @field_validator("webhook_url")
    @classmethod
    def _check_webhook(cls, value: SecretStr) -> SecretStr:
        if value and not value.get_secret_value().startswith(("https://", "http://")):
            raise ValueError("must start with https:// or http://")
        return value

    @model_validator(mode="after")
    def _check_accounts(self) -> Self:
        # Without a user, sign-in is off and everyone could do everything, partners included.
        if self.partners and not self.users:
            raise ValueError("COUNTERSIGN_PARTNERS needs COUNTERSIGN_USERS to be set as well")
        if self.public_view and not self.users:
            raise ValueError("COUNTERSIGN_PUBLIC_VIEW needs COUNTERSIGN_USERS, or visitors could change things too")
        if both := set(_pairs(self.users)) & set(_pairs(self.partners)):
            raise ValueError(f"listed as a user and as a partner: {', '.join(sorted(both))}")
        return self

    @property
    def accounts(self) -> dict[str, Account]:
        return {name: Account(name, password, partner=False) for name, password in _pairs(self.users).items()} | {
            name: Account(name, password, partner=True) for name, password in _pairs(self.partners).items()
        }

    @property
    def hosts(self) -> frozenset[str]:
        return frozenset(host.strip().lower() for host in self.allowed_hosts.split(",") if host.strip())

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
