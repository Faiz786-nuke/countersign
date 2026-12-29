import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from countersign.config import BACKEND_DIR
from countersign.ml.features import RawFeatures
from countersign.ml.predictor import ModelUnavailable, Predictor
from countersign.ml.train import rank_against

ORDINARY: RawFeatures = {
    "amount": 200, "hour": 14, "browser": 12, "channel": "web", "payment_mode": 0, "gateway_bank": 6,
}  # fmt: skip
UNUSUAL: RawFeatures = {
    "amount": 9000, "hour": 13, "browser": 2766, "channel": "mobile", "payment_mode": 2, "gateway_bank": 6,
}  # fmt: skip


@pytest.fixture(scope="module")
def predictor() -> Predictor:
    return Predictor(BACKEND_DIR / "models")


def test_orders_payments_sensibly(predictor: Predictor) -> None:
    ordinary, unusual = predictor.assess([ORDINARY, UNUSUAL])
    assert ordinary.rank < 0.9
    assert unusual.rank > 0.995


def test_batch_and_single_scores_agree(predictor: Predictor) -> None:
    """Prototype: training and serving prepared their inputs differently."""
    together = predictor.assess([ORDINARY, UNUSUAL])
    apart = [predictor.assess([row])[0] for row in (ORDINARY, UNUSUAL)]
    assert together == apart


def test_factors_name_what_differs(predictor: Predictor) -> None:
    [assessment] = predictor.assess([UNUSUAL])
    assert assessment.factors
    assert "gateway_bank" not in {f.field for f in assessment.factors}  # same as typical, so no effect
    assert sum(f.share for f in assessment.factors) <= 1.01


def test_unknown_codes_are_accepted(predictor: Predictor) -> None:
    [assessment] = predictor.assess([{**ORDINARY, "gateway_bank": 999_999, "channel": "other"}])
    assert 0 <= assessment.rank < 1


def test_refuses_a_changed_artifact(tmp_path: Path) -> None:
    shutil.copytree(BACKEND_DIR / "models", tmp_path / "m")
    with (tmp_path / "m" / "model.joblib").open("ab") as artifact:
        artifact.write(b"x")
    with pytest.raises(ModelUnavailable, match="checksum"):
        Predictor(tmp_path / "m")


def test_rank_counts_only_lower_scores() -> None:
    ranks = rank_against(np.array([0.0, 0.0, 0.0, 0.5]), np.array([0.0, 0.5, 0.9]))
    assert ranks.tolist() == [0.0, 0.75, 1.0]


def test_recorded_evaluation_is_complete() -> None:
    metadata = json.loads((BACKEND_DIR / "models" / "metadata.json").read_text())
    for candidate in metadata["evaluation"]["candidates"].values():
        curve = candidate["budget_curve"]
        assert all(p["caught_low"] <= p["caught"] <= p["caught_high"] <= 11 for p in curve)
        assert [p["reviews"] for p in curve] == sorted(p["reviews"] for p in curve)
