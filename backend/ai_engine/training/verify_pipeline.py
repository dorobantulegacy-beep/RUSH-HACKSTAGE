"""Exercise the AI Engine with at least 100 real photos and a local live recording."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

from ..burst_prefilter import DUPLICATE_DISTANCE
from ..client import get_gemini_client
from ..data_artifacts import load_photo_scorer, load_playbook
from ..media_tools import probe_duration
from ..photo_features import IMAGE_SUFFIXES, inspect_photo
from ..pipeline import run_ai_pipeline_async
from ..schemas import BrandProfileInput, CarouselSelection, MediaAssetInput, ReelEDL, RegeneratedCopy
from ..video_highlighter import _WindowEDL


class _OfflineModels:
    """Respond at the SDK boundary while the real media and validation code runs."""

    def __init__(self, artist: str) -> None:
        self.artist = artist
        self.video_candidates = 0

    def generate_content(self, *, model: str, contents: list, config: object) -> SimpleNamespace:
        schema = config.response_schema
        if schema is CarouselSelection:
            ids = [part.removeprefix("file_id: ") for part in contents
                   if isinstance(part, str) and part.startswith("file_id: ")]
            roles = ("cover", "artist", "crowd", "detail", "final")
            result = {
                "cover_headline": "DIRECT DE PE SCENĂ",
                "selected_photos": [
                    {
                        "file_id": identifier, "order": index, "role": role, "score": 96 - index,
                        "crop_focus": "center", "reason": "Cadru distinct din clasamentul local",
                    }
                    for index, (identifier, role) in enumerate(zip(ids, roles), 1)
                ],
            }
        elif schema in (ReelEDL, _WindowEDL):
            candidates = re.findall(
                r"^- file_id=(\S+) \| source=(\w+) \| duration_sec=([\d.]+)",
                contents[0], re.MULTILINE,
            )
            self.video_candidates = len(candidates)
            identifier, source, seconds = candidates[0]
            cut = min(float(seconds) / 4, 4.25)
            segments = [
                {
                    "start_sec": index * cut, "end_sec": (index + 1) * cut,
                    "reason": "Probă offline a ferestrei audio",
                }
                for index in range(4)
            ]
            if schema is _WindowEDL:
                result = {"window_id": identifier, "segments": segments}
            else:
                result = {
                    "target_duration_sec": 17,
                    "segments": [dict(file_id=identifier, source=source, **item) for item in segments],
                }
        elif schema is RegeneratedCopy:
            result = {
                "cover_headline": "DIRECT DE PE SCENĂ",
                "caption": f"{self.artist} in the building 🔥",
                "hashtags": ["#BeachPlease"],
                "variants": [f"{self.artist} is here ⚡", f"That energy, {self.artist} 🚀"],
            }
        else:
            raise ValueError(f"Schemă neașteptată în proba offline: {schema}")
        return SimpleNamespace(parsed=result)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos", type=Path, required=True, help="Folder cu minimum 100 de fotografii.")
    parser.add_argument("--live", type=Path, required=True, help="Fișierul local al unui live complet.")
    parser.add_argument("--artist", required=True)
    parser.add_argument("--stage", default="Mainstage")
    parser.add_argument("--model")
    parser.add_argument("--offline", action="store_true", help="Simulează exclusiv răspunsurile Gemini.")
    args = parser.parse_args()
    files = sorted(path for path in args.photos.rglob("*")
                   if path.is_file() and path.suffix.casefold() in IMAGE_SUFFIXES)
    if len(files) < 100:
        parser.error(f"Proba cere minimum 100 de fotografii. Am găsit {len(files)}.")
    if not args.live.is_file():
        parser.error(f"Live-ul lipsește: {args.live}")
    if not load_playbook() or load_photo_scorer() is None:
        parser.error("Generează mai întâi playbook-ul și scorerul foto.")
    try:
        model_stub = _OfflineModels(args.artist) if args.offline else None
        client = SimpleNamespace(models=model_stub) if model_stub is not None else get_gemini_client()
        clock = time.perf_counter()
        duration = probe_duration(args.live)
        if duration <= 60:
            parser.error("Proba cere un live mai lung de 60 de secunde.")
        photos = [
            MediaAssetInput(
                file_id=path.relative_to(args.photos).as_posix(), path=str(path.resolve()),
                source="photographer", media_type="photo",
            )
            for path in files
        ]
        live = MediaAssetInput(
            file_id="live-original", path=str(args.live.resolve()), media_type="video",
            source="livestream", duration_sec=duration,
        )
        brand = BrandProfileInput(
            festival_id="beach-please", name="Beach, Please!",
            tone_of_voice="Engleză conversațională, scurtă și directă, cu ritmul contului Beach, Please!",
            mandatory_hashtags=["#BeachPlease"],
        )
        package = asyncio.run(run_ai_pipeline_async(
            moment_id="beach-please-hybrid-check", artist_name=args.artist, stage_name=args.stage,
            brand=brand, assets=[*photos, live], client=client, model=args.model,
        ))
        total_seconds = round(time.perf_counter() - clock, 3)
        photo_paths = {photo.file_id: photo.path for photo in photos}
        top = package.carousel.selected_photos[:5]
        if len(top) != 5:
            raise ValueError(f"Selecția finală are {len(top)} cadre. Proba cere cinci cadre distincte.")
        hashes = [inspect_photo(photo_paths[photo.file_id]).dhash for photo in top]
        if any((a ^ b).bit_count() <= DUPLICATE_DISTANCE for a, b in combinations(hashes, 2)):
            raise ValueError("Topul foto conține o pereche dHash similară.")
        if not package.reel_edl.segments or any(
            seg.file_id != live.file_id or seg.source != "livestream"
            or not 0 <= seg.start_sec < seg.end_sec <= duration
            for seg in package.reel_edl.segments
        ):
            raise ValueError("EDL-ul conține un ID temporar sau un timp din afara live-ului.")
        if model_stub is not None and duration >= 260 and model_stub.video_candidates != 5:
            raise ValueError(f"Așteptate 5 ferestre video, primite {model_stub.video_candidates}.")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f"{error}\n")
    output = {
        "mode": "offline_with_simulated_gemini" if args.offline else "gemini",
        "total_seconds": total_seconds,
        "photo_inputs": len(photos),
        "top_5_distinct": [photo.file_id for photo in top],
        "live_file": args.live.name,
        "live_duration_sec": duration,
        "edl_original": [segment.model_dump() for segment in package.reel_edl.segments],
        "caption": package.copy.caption,
    }
    if model_stub is not None:
        output["video_candidates"] = model_stub.video_candidates
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
