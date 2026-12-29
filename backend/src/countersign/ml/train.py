"""Train and evaluate the ranking model: ``countersign train``.

Every number shown in the product comes out of :func:`evaluate`, which scores each payment with a model that
never saw any payment from the same payer.
"""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from countersign.ml.dataset import load
from countersign.ml.features import RAW_FIELDS, make_preprocessor, to_frame

BUDGETS = (0.001, 0.002, 0.003, 0.005, 0.0075, 0.01, 0.015, 0.02, 0.03, 0.05)
NEGATIVES = 20_000
FOLDS = 5
#: With so few frauds one split says little: single runs catch anywhere from 1 to 8 of them.
REPEATS = 12
WORKERS = 4
#: Rank grid: even steps up to 99%, then finer towards the top, where the decisions are made.
GRID = np.unique(np.concatenate([np.linspace(0, 0.99, 991), 1 - np.geomspace(0.01, 1e-5, 300)]))


def forest() -> Pipeline:
    model = RandomForestClassifier(
        n_estimators=200, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=1, random_state=0
    )
    return Pipeline([("features", make_preprocessor()), ("model", model)])


def logistic() -> Pipeline:
    model = LogisticRegression(class_weight="balanced", C=0.1, max_iter=500)
    return Pipeline([("features", make_preprocessor()), ("scale", StandardScaler(with_mean=False)), ("model", model)])


def _sample(index: Any, y: Any, rng: np.random.Generator) -> tuple[Any, Any]:
    """All frauds plus a random share of ordinary payments. Returns (training rows, unused ordinary rows)."""
    ordinary = rng.permutation(index[y[index] == 0])
    return np.concatenate([ordinary[:NEGATIVES], index[y[index] == 1]]), ordinary[NEGATIVES:]


def rank_against(reference: Any, scores: Any) -> Any:
    """Share of the reference that scores strictly below each score."""
    return np.searchsorted(np.sort(reference), scores, side="left") / len(reference)


def _one_repeat(make: Callable[[], Pipeline], x: pd.DataFrame, y: Any, groups: Any, seed: int) -> Any:
    """Out-of-fold rank for every payment."""
    rng = np.random.default_rng(seed)
    ranks = np.zeros(len(x))
    for train, test in StratifiedGroupKFold(FOLDS, shuffle=True, random_state=seed).split(x, y, groups):
        rows, unused = _sample(train, y, rng)
        model = make().fit(x.iloc[rows], y[rows])
        # Rank against ordinary payments this model was not fitted on, or every new payment looks unusual.
        reference = model.predict_proba(x.iloc[unused[:30_000]])[:, 1]
        ranks[test] = rank_against(reference, model.predict_proba(x.iloc[test])[:, 1])
    return ranks


def evaluate(make: Callable[[], Pipeline], data: pd.DataFrame) -> dict[str, Any]:
    x, y, groups = to_frame(data), data["is_fraud"].to_numpy(), data["payer_id"].to_numpy()
    repeats = joblib.Parallel(n_jobs=WORKERS)(
        joblib.delayed(_one_repeat)(make, x, y, groups, seed) for seed in range(REPEATS)
    )
    reviews = np.array([[(ranks >= 1 - b).sum() for b in BUDGETS] for ranks in repeats])
    caught = np.array([[(ranks[y == 1] >= 1 - b).sum() for b in BUDGETS] for ranks in repeats])
    return {
        "average_precision": round(float(np.mean([average_precision_score(y, r) for r in repeats])), 4),
        "budget_curve": [
            {
                "budget": budget,
                "reviews": round(float(reviews[:, i].mean())),
                "caught": round(float(caught[:, i].mean()), 1),
                "caught_low": int(caught[:, i].min()),
                "caught_high": int(caught[:, i].max()),
            }
            for i, budget in enumerate(BUDGETS)
        ],
    }


def train(dataset: Path, out: Path) -> dict[str, Any]:
    data = load(dataset)
    y = data["is_fraud"].to_numpy()
    candidates = {"Random forest": forest, "Logistic regression": logistic}
    results = {name: evaluate(make, data) for name, make in candidates.items()}

    x = to_frame(data)
    rows, unused = _sample(np.arange(len(data)), y, np.random.default_rng(1))
    model = forest().fit(x.iloc[rows], y[rows])
    # Ranks are measured against ordinary payments the final model was not fitted on.
    reference = np.quantile(model.predict_proba(x.iloc[unused])[:, 1], GRID)

    out.mkdir(parents=True, exist_ok=True)
    artifact = out / "model.joblib"
    joblib.dump({"pipeline": model, "grid": GRID, "reference": reference}, artifact, compress=3)
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

    ordinary = data[y == 0]
    typical = {f: ordinary[f].median() if f in ("amount", "hour") else ordinary[f].mode()[0] for f in RAW_FIELDS}
    metadata = {
        "version": digest[:12],
        "sha256": digest,
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "algorithm": "Random forest",
        "sklearn": sklearn.__version__,
        "dataset": {
            "sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "rows": len(data),
            "frauds": int(y.sum()),
            "fraud_payers": int(data.loc[y == 1, "payer_id"].nunique()),
            "first_day": str(data["occurred_at"].min().date()),
            "last_day": str(data["occurred_at"].max().date()),
        },
        "evaluation": {
            "method": f"{FOLDS}-fold cross-validation grouped by payer, repeated {REPEATS} times",
            "base_rate": round(float(y.mean()), 6),
            "candidates": results,
        },
        "typical": {k: v.item() if hasattr(v, "item") else v for k, v in typical.items()},
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata
