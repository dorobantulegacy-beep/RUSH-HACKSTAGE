"""Evaluate a saved RUSH AI package against its local media, without calling Gemini."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from typing import Sequence

from pydantic import BaseModel, ValidationError

from .cli import PRESET_FESTIVALS, discover_assets
from .schemas import AIPackage, BrandProfileInput, MediaAssetInput


class PhotoReference(BaseModel):
    avoid_photo_ids: list[str]
    near_duplicate_groups: list[list[str]]


def evaluate_package(
    package: AIPackage,
    assets: Sequence[MediaAssetInput],
    brand: BrandProfileInput,
    reference: PhotoReference | None = None,
) -> dict:
    photos = {asset.file_id for asset in assets if asset.media_type == "photo"}
    videos = {asset.file_id: asset for asset in assets if asset.media_type == "video"}
    selected = package.carousel.selected_photos
    selected_ids = {photo.file_id for photo in selected}
    rejected = package.carousel.rejected_photos
    photo_counts = Counter(photo.file_id for photo in [*selected, *rejected])
    segments = package.reel_edl.segments
    errors: list[str] = []
    review: list[str] = []

    for file_id in sorted(photo_counts.keys() - photos):
        errors.append(f"ID foto necunoscut: {file_id}")
    for file_id in sorted(photos - photo_counts.keys()):
        errors.append(f"Poză neevaluată: {file_id}")
    for file_id, count in sorted(photo_counts.items()):
        if count > 1:
            errors.append(f"Poză repetată în selecție sau respingeri: {file_id}")
    if not min(4, len(photos)) <= len(selected) <= min(6, len(photos)):
        errors.append("Număr de poze selectate incompatibil cu materialele disponibile.")
    if [photo.order for photo in selected] != list(range(1, len(selected) + 1)):
        errors.append("Ordinea slide-urilor trebuie numerotată consecutiv de la 1.")
    if selected and selected[0].role != "cover":
        errors.append("Primul slide trebuie să aibă rolul cover.")

    durations: dict[str, float] = {}
    for file_id, video in videos.items():
        duration = video.duration_sec
        if duration is None or not math.isfinite(duration) or duration <= 0:
            errors.append(f"Durată neverificată pentru {file_id}. Verifică ffprobe.")
        else:
            durations[file_id] = duration

    for index, segment in enumerate(segments, start=1):
        video = videos.get(segment.file_id)
        if video is None:
            errors.append(f"Segment {index}: ID video necunoscut: {segment.file_id}")
            continue
        if segment.source != video.source:
            errors.append(f"Segment {index}: sursă diferită de cea din inventar.")
        start, end = segment.start_sec, segment.end_sec
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            errors.append(f"Segment {index}: interval invalid pentru {segment.file_id}.")
        elif segment.file_id in durations and end > round(durations[segment.file_id], 2):
            errors.append(f"Segment {index}: interval în afara clipului {segment.file_id}.")
        if not 2.5 <= round(end - start, 2) <= 4.5:
            review.append(f"Segment {index}: durata e în afara țintei editoriale de 2,5–4,5 s.")

    reel_seconds = round(sum(s.end_sec - s.start_sec for s in segments), 2)
    if videos and not (4 <= len(segments) <= 6 and 15 <= reel_seconds <= 20):
        errors.append("Ținta demo pentru Reel este de 4–6 segmente însumând 15–20 s.")
    if segments and math.isfinite(reel_seconds):
        if abs(reel_seconds - package.reel_edl.target_duration_sec) > 0.51:
            errors.append("Durata declarată diferă de suma intervalelor din Reel.")

    headline = package.carousel.cover_headline
    if not (2 <= len(headline.split()) <= 4 and headline == headline.upper()):
        review.append("Titlul de copertă trebuie să aibă 2–4 cuvinte cu majuscule.")
    if not package.copy.caption.strip():
        errors.append("Textul postării este gol.")
    normalized_tags = {tag.strip().casefold() for tag in package.copy.hashtags}
    for tag in brand.mandatory_hashtags:
        if tag.casefold() not in normalized_tags:
            errors.append(f"Hashtag obligatoriu absent: {tag}")
    copy_options = {package.copy.caption.strip().casefold()}
    copy_options.update(v.strip().casefold() for v in package.copy.variants if v.strip())
    if len(copy_options) < 3:
        review.append("Textul postării are nevoie de două variante distincte.")

    if reference is not None:
        for file_id in sorted(selected_ids.intersection(reference.avoid_photo_ids)):
            review.append(f"Poză marcată de evitat, inclusă în carusel: {file_id}")
        for group in reference.near_duplicate_groups:
            similar = sorted(selected_ids.intersection(group))
            if len(similar) > 1:
                review.append(f"Cadre similare în carusel: {', '.join(similar)}")

    return {
        "moment_id": package.moment_id,
        "photo_count": len(selected),
        "segment_count": len(segments),
        "reel_seconds": reel_seconds if math.isfinite(reel_seconds) else None,
        "technical_pass": not errors,
        "errors": errors,
        "editorial_review": review,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True, help="Folderul cu media evaluată.")
    parser.add_argument("--package", type=Path, required=True, help="Fișierul ai_package.json.")
    parser.add_argument("--festival", choices=PRESET_FESTIVALS, required=True)
    parser.add_argument("--photo-reference", type=Path, help="Etichete de referință opționale.")
    args = parser.parse_args()

    try:
        assets = discover_assets(args.folder)
        if not assets:
            parser.error("Folderul nu conține fișiere media compatibile.")
        package = AIPackage.model_validate_json(args.package.read_bytes())
        reference = None
        if args.photo_reference:
            reference = PhotoReference.model_validate_json(args.photo_reference.read_bytes())
            reference_ids = set(reference.avoid_photo_ids)
            reference_ids.update(fid for group in reference.near_duplicate_groups for fid in group)
            unknown = reference_ids - {a.file_id for a in assets if a.media_type == "photo"}
            if unknown:
                parser.error(f"Etichetele conțin ID-uri necunoscute: {', '.join(sorted(unknown))}.")
    except (OSError, ValidationError) as exc:
        parser.error(str(exc))

    report = evaluate_package(package, assets, PRESET_FESTIVALS[args.festival], reference)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["technical_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
