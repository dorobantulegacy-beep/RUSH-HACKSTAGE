"""Read the versioned calibration artifacts without making them required at runtime."""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path

from .photo_features import FEATURE_NAMES, PhotoFeatures

DATA_DIR = Path(__file__).with_name("data")
logger = logging.getLogger(__name__)


def _load(filename: str) -> dict:
    try:
        value = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        if isinstance(value, dict) and value.get("version") == 1:
            return value
        logger.warning("Versiune necunoscută pentru %s", filename)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as error:
        logger.warning("Date de calibrare indisponibile în %s: %s", filename, error)
    return {}


def load_playbook() -> dict:
    return _load("beach_please_playbook.json")


def is_beach_please(festival_id: str, name: str) -> bool:
    return any(
        "".join(char for char in value.casefold() if char.isalnum()).startswith("beachplease")
        for value in (festival_id, name)
    )


@dataclass(frozen=True, slots=True)
class PhotoScorer:
    mean: tuple[float, ...]
    scale: tuple[float, ...]
    coefficient: tuple[float, ...]
    intercept: float

    def score(self, features: PhotoFeatures) -> float:
        logit = self.intercept + sum(
            weight * (feature - mean) / scale
            for feature, mean, scale, weight in zip(
                features.values, self.mean, self.scale, self.coefficient, strict=True
            )
        )
        return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, logit))))


def load_photo_scorer() -> PhotoScorer | None:
    data = _load("photo_scorer.json")
    if not data:
        return None
    try:
        if tuple(data["features"]) != FEATURE_NAMES:
            raise ValueError("features incompatibile")
        vectors = [tuple(float(value) for value in data[key]) for key in ("mean", "scale", "coefficient")]
        intercept = float(data["intercept"])
        if any(len(vector) != len(FEATURE_NAMES) for vector in vectors):
            raise ValueError("dimensiuni incompatibile")
        if not math.isfinite(intercept) or any(not math.isfinite(v) for vector in vectors for v in vector):
            raise ValueError("valori nefinite")
        if any(value <= 0 for value in vectors[1]):
            raise ValueError("scale invalide")
        return PhotoScorer(*vectors, intercept)
    except (KeyError, TypeError, ValueError) as error:
        logger.warning("Scorer foto indisponibil: %s", error)
        return None
