"""Rank a whole photo burst before sending distinct candidates to Gemini."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Sequence

from PIL import Image

from .data_artifacts import PhotoScorer
from .photo_features import PhotoFeatures, inspect_photo
from .schemas import MediaAssetInput, RejectedPhoto

DUPLICATE_DISTANCE = 8


@dataclass(frozen=True, slots=True)
class PhotoCandidate:
    asset: MediaAssetInput
    features: PhotoFeatures
    score: int


def _measure(asset: MediaAssetInput) -> tuple[MediaAssetInput, PhotoFeatures | None]:
    try:
        return asset, inspect_photo(asset.path)
    except (OSError, ValueError, Image.DecompressionBombError):
        return asset, None


def _quality_rejection(features: PhotoFeatures) -> str:
    if features.shadows >= 0.90 and features.exposure < 0.10:
        return "Cadru subexpus"
    if features.highlights >= 0.85 and features.exposure > 0.88:
        return "Cadru supraexpus / zone arse"
    if features.sharpness < 3.2:
        return "Blur / lipsă focus"
    return ""


def _rank(features: PhotoFeatures, scorer: PhotoScorer | None) -> int:
    if scorer is not None:
        return round(100 * scorer.score(features))
    clarity = min(1.0, features.sharpness / 11)
    exposure = 1.0 - (features.shadows + features.highlights) / 2
    return round(100 * (0.72 * clarity + 0.28 * exposure))


def _representatives(candidates: list[PhotoCandidate]) -> dict[int, int]:
    parents = list(range(len(candidates)))

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    hashes = [item.features.dhash for item in candidates]
    for index, value in enumerate(hashes):
        for other in range(index):
            if (value ^ hashes[other]).bit_count() <= DUPLICATE_DISTANCE:
                a, b = root(index), root(other)
                if a != b:
                    parents[a] = b

    best: dict[int, int] = {}
    for index, item in enumerate(candidates):
        group = root(index)
        existing = best.get(group)
        if existing is None or item.features.sharpness > candidates[existing].features.sharpness:
            best[group] = index
    return {index: best[root(index)] for index in range(len(candidates))}


def prefilter_burst(
    photos: Sequence[MediaAssetInput], *, limit: int, scorer: PhotoScorer | None,
) -> tuple[list[PhotoCandidate], list[RejectedPhoto]]:
    assets: dict[str, MediaAssetInput] = {}
    for asset in photos:
        if asset.media_type == "photo":
            assets.setdefault(asset.file_id, asset)
    if not assets:
        return [], []

    eligible: list[PhotoCandidate] = []
    rejected: list[RejectedPhoto] = []
    workers = min(16, len(assets), max(2, 2 * (os.cpu_count() or 1)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for asset, features in executor.map(_measure, assets.values()):
            reason = _quality_rejection(features) if features is not None else "Fișier foto indisponibil sau ilizibil"
            if reason:
                rejected.append(RejectedPhoto(file_id=asset.file_id, score=0, reason=reason))
            elif features is not None:
                eligible.append(PhotoCandidate(asset, features, _rank(features, scorer)))

    distinct = []
    for index, winner in _representatives(eligible).items():
        candidate = eligible[index]
        if index == winner:
            distinct.append(candidate)
        else:
            rejected.append(RejectedPhoto(
                file_id=candidate.asset.file_id, score=candidate.score, reason="Duplicat din rafală",
            ))

    distinct.sort(key=lambda item: (item.score, item.features.sharpness), reverse=True)
    limit = max(0, min(limit, 20))
    for candidate in distinct[limit:]:
        rejected.append(RejectedPhoto(
            file_id=candidate.asset.file_id, score=candidate.score,
            reason="Scor sub pragul lotului trimis pentru selecție",
        ))
    return distinct[:limit], rejected
