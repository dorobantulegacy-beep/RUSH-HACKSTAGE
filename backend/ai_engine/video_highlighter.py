"""Choose Reel cuts using short source previews and window-local Gemini timestamps."""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Sequence

from google import genai
from pydantic import BaseModel, Field, model_validator

from .client import generate_structured, make_video_part
from .data_artifacts import is_beach_please, load_playbook
from .hype_detector import MAX_PROXY_BYTES, WINDOW_SEC, encode_proxy, prepare_hype_windows
from .media_tools import probe_duration
from .schemas import BrandProfileInput, MediaAssetInput, ReelEDL, ReelSegment
from .validators import validate_and_clamp_edl

LONG_BYTES = 18_000_000
LONG_SECONDS = 60.0
INLINE_BUDGET = 14_000_000

VIDEO_HIGHLIGHTER_SYSTEM_INSTRUCTION = """Ești un Video Editor & Regizor de Reels/TikTok pentru festivaluri de muzică.
Primești clipurile disponibile sau ferestre candidate din filmări mai lungi.
Returnează exclusiv un ReelEDL JSON pentru randarea deterministă în FFmpeg.
1. Alege 4–6 segmente dinamice de 2,5–4,5 secunde, pentru un total de 15–20 de secunde.
2. Deschide cu un moment puternic. Caută reacția publicului, un drop, lumini de scenă sau un gest clar al artistului.
3. Pentru fiecare filmare lungă folosește o singură fereastră, aleasă după energie, claritate și relevanță.
4. Folosește exact file_id și source din lista de clipuri. Timpii fiecărui segment sunt locali clipului afișat, care începe la 0, și se încadrează în durata lui.
5. Alternează cadrele largi și apropiate dacă materialul permite. Scrie reason în română, în cel mult 10 cuvinte."""


_SINGLE_WINDOW_INSTRUCTION = """Ești editorul unui Reel de festival, cu mai multe ferestre candidate din același live.
Alege o singură fereastră după energia publicului, reacția artistului și claritatea momentului.
Returnează identificatorul acelei ferestre în window_id. Toate segmentele sunt din fereastra aleasă.
Scrie 4–6 tăieturi distincte, de circa 2,5–4,5 secunde, pentru un total de 15–20 de secunde.
Pentru fiecare tăietură, folosește timpul local al ferestrei, care începe la 0, și scrie un motiv scurt în română.
Pune la început cadrajul sau reacția cu cel mai mare impact."""


class _WindowCut(BaseModel):
    start_sec: float = Field(ge=0.0, le=WINDOW_SEC)
    end_sec: float = Field(ge=0.0, le=WINDOW_SEC)
    reason: str

    @model_validator(mode="after")
    def validate_order(self) -> "_WindowCut":
        if self.end_sec <= self.start_sec:
            raise ValueError("Tăietura trebuie să se termine după început.")
        return self


class _WindowEDL(BaseModel):
    window_id: str
    segments: list[_WindowCut] = Field(min_length=4, max_length=6)


@dataclass(frozen=True, slots=True)
class _VideoCandidate:
    model_id: str
    original: MediaAssetInput
    path: Path
    window_start_sec: float
    duration_sec: float
    is_window: bool


def probe_video_duration(path: str | Path) -> float | None:
    """Return duration in source seconds when ffprobe can read it."""
    try:
        return probe_duration(path)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _prepare_candidates(videos: Sequence[MediaAssetInput], temporary: Path) -> list[_VideoCandidate]:
    prepared = []
    has_long_video = False
    direct_size = 0
    for asset in videos:
        path = Path(asset.path)
        size = path.stat().st_size
        duration = probe_video_duration(path) or asset.duration_sec
        if not duration or not math.isfinite(duration) or duration <= 0:
            if size > LONG_BYTES:
                raise ValueError(f"Durată obligatorie pentru clipul mare {path.name}")
            duration = 15.0
        long = size > LONG_BYTES or duration > LONG_SECONDS
        has_long_video |= long
        direct_size += 0 if long else size
        prepared.append((asset, path, float(duration), long))

    compress_short = has_long_video or direct_size > INLINE_BUDGET
    reserved_ids = {asset.file_id for asset in videos}
    batches = []
    for index, (asset, path, duration, is_long) in enumerate(prepared, 1):
        if is_long:
            windows = prepare_hype_windows(path, duration, temporary / f"source-{index}")
            candidates = []
            for window_index, window in enumerate(windows, 1):
                model_id = f"rush-window-{index}-{window_index}"
                while model_id in reserved_ids:
                    model_id = "_" + model_id
                reserved_ids.add(model_id)
                candidates.append(_VideoCandidate(
                    model_id, asset, window.path, window.window_start_sec, window.duration_sec, True,
                ))
            batches.append(candidates)
        else:
            if compress_short and path.stat().st_size > MAX_PROXY_BYTES:
                proxy = temporary / f"short-{index}.mp4"
                encode_proxy(path, proxy, start_sec=0.0, duration_sec=duration)
                path = proxy
                duration = min(duration, probe_duration(proxy))
            batches.append([_VideoCandidate(asset.file_id, asset, path, 0.0, duration, False)])

    candidates = []
    payload = 0
    for group in zip_longest(*batches):
        for candidate in group:
            if candidate is None:
                continue
            size = candidate.path.stat().st_size
            if payload + size <= INLINE_BUDGET:
                candidates.append(candidate)
                payload += size
    return candidates


def _source_edl(raw: ReelEDL, candidates: list[_VideoCandidate]) -> ReelEDL:
    by_id = {candidate.model_id: candidate for candidate in candidates}
    selected_windows: dict[str, str] = {}
    local_segments = []
    for segment in raw.segments:
        candidate = by_id.get(segment.file_id)
        if candidate is None or not (
            math.isfinite(segment.start_sec) and math.isfinite(segment.end_sec)
            and segment.start_sec < candidate.duration_sec and segment.start_sec < segment.end_sec
        ):
            continue
        if candidate.is_window:
            winner = selected_windows.setdefault(candidate.original.file_id, candidate.model_id)
            if winner != candidate.model_id:
                continue
        local_segments.append(segment)

    allowed = {}
    fallback_windows = {}
    for candidate in candidates:
        if candidate.is_window:
            fallback = fallback_windows.setdefault(candidate.original.file_id, candidate.model_id)
            if candidate.model_id != selected_windows.get(candidate.original.file_id, fallback):
                continue
        allowed[candidate.model_id] = candidate
    local_edl = validate_and_clamp_edl(
        ReelEDL(target_duration_sec=raw.target_duration_sec, segments=local_segments),
        video_durations={identifier: item.duration_sec for identifier, item in allowed.items()},
        video_sources={identifier: item.original.source for identifier, item in allowed.items()},
    )
    output = []
    for segment in local_edl.segments:
        candidate = allowed[segment.file_id]
        offset = candidate.window_start_sec
        start = offset + segment.start_sec
        end = offset + min(candidate.duration_sec, segment.end_sec)
        if end > start:
            output.append(segment.model_copy(update={
                "file_id": candidate.original.file_id, "source": candidate.original.source,
                "start_sec": round(start, 6), "end_sec": round(end, 6),
            }))
    return ReelEDL(target_duration_sec=local_edl.target_duration_sec, segments=output)


def _video_playbook_note(brand: BrandProfileInput) -> str:
    if not is_beach_please(brand.festival_id, brand.name):
        return ""
    data = load_playbook().get("video_playbook")
    if not isinstance(data, dict):
        return ""
    note = {
        key: data[key] for key in ("mean_reel_duration_sec", "mean_shot_duration_sec", "mean_cuts_per_reel")
        if isinstance(data.get(key), (int, float))
    }
    if not note:
        return ""
    return (
        "\nDate de referință Beach, Please! din montajele publicate "
        "(medii de durată și tăieturi, în secunde): " + json.dumps(note, ensure_ascii=False)
        + ". Păstrează ținta acestui Reel la 15–20 s."
    )


def highlight_videos(
    videos: Sequence[MediaAssetInput],
    brand: BrandProfileInput,
    artist_name: str,
    stage_name: str,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> ReelEDL:
    """Send one candidate batch to Gemini and map EDL cuts back to source timelines."""
    valid: dict[str, MediaAssetInput] = {}
    for video in videos:
        if video.media_type == "video" and Path(video.path).is_file():
            valid.setdefault(video.file_id, video)
    if not valid:
        return ReelEDL(target_duration_sec=15, segments=[])

    with TemporaryDirectory(prefix="rush-hype-") as directory:
        candidates = _prepare_candidates(list(valid.values()), Path(directory))
        if not candidates:
            return ReelEDL(target_duration_sec=15, segments=[])

        lines = [
            f"- file_id={item.model_id} | source={item.original.source} | duration_sec={item.duration_sec:.6f}"
            + (f" | fereastră din {item.original.file_id}" if item.is_window else "")
            for item in candidates
        ]
        contents: list[Any] = [
            f"Festival: {brand.name} ({brand.edition}, {brand.location}).\n"
            f"Moment: {artist_name} pe scena {stage_name}.\n"
            f"Ton: {brand.tone_of_voice}.\n"
            f"Stil vizual: {brand.ai_style_notes or ''}"
            f"{_video_playbook_note(brand)}\n\n"
            "Clipuri și ferestre candidate, fiecare cu timp local începând la 0:\n" + "\n".join(lines)
        ]
        for item, line in zip(candidates, lines, strict=True):
            contents.append(line)
            if item.is_window:
                contents.append(make_video_part(item.path, max_mb=MAX_PROXY_BYTES / 1024**2))
            else:
                contents.append(make_video_part(item.path))
        if len(valid) == 1 and all(item.is_window and item.duration_sec >= 15 for item in candidates):
            window_edl = generate_structured(
                contents=contents, response_schema=_WindowEDL,
                system_instruction=_SINGLE_WINDOW_INSTRUCTION, temperature=0.25,
                client=client, model=model,
            )
            chosen = next((item for item in candidates if item.model_id == window_edl.window_id), None)
            if chosen is None:
                return _source_edl(ReelEDL(segments=[]), candidates)
            local_edl = ReelEDL(segments=[
                ReelSegment(
                    file_id=chosen.model_id, source=chosen.original.source, **cut.model_dump(),
                )
                for cut in window_edl.segments
            ])
            return _source_edl(local_edl, [chosen])

        raw = generate_structured(
            contents=contents, response_schema=ReelEDL,
            system_instruction=VIDEO_HIGHLIGHTER_SYSTEM_INSTRUCTION, temperature=0.25,
            client=client, model=model,
        )
        return _source_edl(raw, candidates)
