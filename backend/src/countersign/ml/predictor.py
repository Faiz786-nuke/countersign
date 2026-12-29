"""Loading the trained model and scoring payments with it."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import joblib
import numpy as np
import pandas as pd

from countersign.ml.features import RAW_FIELDS, RawFeatures, to_frame


@dataclass(frozen=True, slots=True)
class Factor:
    """One field's part in a score. ``share`` is its portion of everything that pushed the score up."""

    field: str
    value: float | str
    typical: float | str
    share: float


@dataclass(frozen=True, slots=True)
class Assessment:
    rank: float
    factors: list[Factor]


class ModelUnavailable(RuntimeError):
    pass


class Predictor:
    def __init__(self, model_dir: Path) -> None:
        artifact, sidecar = model_dir / "model.joblib", model_dir / "metadata.json"
        if not artifact.exists() or not sidecar.exists():
            raise ModelUnavailable(f'No model in {model_dir}. Run "countersign train" first.')
        self.metadata: dict[str, Any] = json.loads(sidecar.read_text())
        # A joblib file runs code when it is opened, so make sure it is the one we trained.
        if hashlib.sha256(artifact.read_bytes()).hexdigest() != self.metadata["sha256"]:
            raise ModelUnavailable(f"{artifact} does not match its recorded checksum. Refusing to load it.")
        bundle = joblib.load(artifact)
        self._pipeline = bundle["pipeline"]
        self._grid = bundle["grid"]
        self._reference = bundle["reference"]
        self._typical: dict[str, Any] = self.metadata["typical"]
        try:  # A model that loads can still fail to run, after a library upgrade for example. Find out now.
            self.assess([cast(RawFeatures, dict(self._typical))])
        except Exception as exc:
            raise ModelUnavailable(f'{artifact} loads but cannot score. Run "countersign train" again.') from exc

    @property
    def version(self) -> str:
        return str(self.metadata["version"])

    def assess(self, rows: Sequence[RawFeatures]) -> list[Assessment]:
        if not rows:
            return []
        raw = pd.DataFrame(list(rows), columns=list(RAW_FIELDS))
        # Block 0 is the payments as they are. Each later block resets one field to its typical value.
        blocks = [raw, *(raw.assign(**{field: self._typical[field]}) for field in RAW_FIELDS)]
        scores = self._pipeline.predict_proba(to_frame(pd.concat(blocks, ignore_index=True)))[:, 1]
        table = scores.reshape(len(blocks), len(raw))
        actual, drops = table[0], np.clip(table[0] - table[1:], 0, None)

        position = np.searchsorted(self._reference, actual, side="left")
        ranks = np.where(position == 0, 0.0, self._grid[np.clip(position - 1, 0, len(self._grid) - 1)])
        return [Assessment(rank=float(ranks[i]), factors=self._factors(row, drops[:, i])) for i, row in enumerate(rows)]

    def _factors(self, row: RawFeatures, drops: Any) -> list[Factor]:
        total = float(drops.sum())
        if total < 1e-9:
            return []
        found = [
            Factor(field, row[field], self._typical[field], round(float(drop) / total, 3))  # type: ignore[literal-required]
            for field, drop in zip(RAW_FIELDS, drops, strict=True)
            if drop / total >= 0.02
        ]
        return sorted(found, key=lambda f: -f.share)
