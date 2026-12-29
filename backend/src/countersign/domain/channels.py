"""Channel codes. The dataset spells three channels nine ways."""

from typing import Literal

type Channel = Literal["web", "mobile", "other"]

_ALIASES: dict[str, Channel] = {
    "w": "web",
    "web": "web",
    "online": "web",
    "m": "mobile",
    "mobile": "mobile",
    "app": "mobile",
}


def normalise_channel(raw: object) -> Channel:
    return _ALIASES.get(str(raw).strip().lower(), "other")
