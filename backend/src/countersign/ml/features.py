"""Features shared by training and serving. This is the only place either of them builds a frame."""

from collections.abc import Sequence
from typing import Any, TypedDict

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder

NUMERIC = ["log_amount", "hour", "browser"]
CATEGORICAL = ["channel", "payment_mode", "gateway_bank"]


class RawFeatures(TypedDict):
    amount: float
    hour: int
    browser: int
    channel: str
    payment_mode: int
    gateway_bank: int


RAW_FIELDS: tuple[str, ...] = ("amount", "hour", "browser", "channel", "payment_mode", "gateway_bank")


def to_frame(rows: Sequence[RawFeatures] | pd.DataFrame) -> pd.DataFrame:
    raw = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows), columns=list(RAW_FIELDS))
    return pd.DataFrame(
        {
            "log_amount": np.log1p(raw["amount"].astype(float)),
            "hour": raw["hour"].astype(int),
            "browser": raw["browser"].astype(int),
            "channel": raw["channel"].astype(str),
            "payment_mode": raw["payment_mode"].astype(int).astype(str),
            "gateway_bank": raw["gateway_bank"].astype(int).astype(str),
        }
    )


def make_preprocessor() -> Any:
    return ColumnTransformer(
        [
            ("numeric", "passthrough", NUMERIC),
            ("categorical", OneHotEncoder(handle_unknown="ignore", min_frequency=30), CATEGORICAL),
        ]
    )
