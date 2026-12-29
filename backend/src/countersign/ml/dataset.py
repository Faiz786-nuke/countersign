"""Reading the hackathon dataset."""

from pathlib import Path

import pandas as pd

from countersign.domain.channels import normalise_channel


def load(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype={"transaction_channel": str})
    when = pd.to_datetime(raw["transaction_date"])
    return pd.DataFrame(
        {
            "id": raw["transaction_id_anonymous"],
            "amount": raw["transaction_amount"].fillna(raw["transaction_amount"].median()),
            "occurred_at": when,
            "hour": when.dt.hour,
            "browser": raw["payer_browser_anonymous"],
            "channel": raw["transaction_channel"].map(normalise_channel),
            "payment_mode": raw["transaction_payment_mode_anonymous"],
            "gateway_bank": raw["payment_gateway_bank_anonymous"],
            # 15 rows have no payer. Giving each its own group stops them leaking into each other.
            "payer_id": raw["payer_email_anonymous"].fillna(
                "unknown-" + raw.index.astype(str).to_series(index=raw.index)
            ),
            "payee_id": raw["payee_id_anonymous"],
            "is_fraud": raw["is_fraud"],
        }
    )
