"""Find candidate moments in long videos from one-second audio measurements."""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .media_tools import probe_duration, run_ffmpeg

MAX_PROXY_BYTES = 2_800_000
WINDOW_SEC = 28
GAP_BETWEEN_WINDOWS_SEC = 30
MAX_WINDOWS = 5
AUDIO_RMS = re.compile(rb"lavfi\.astats\.Overall\.RMS_level=([^\r\n]+)")
RMS_FILTER = (
    "aresample=16000:out_chlayout=mono:first_pts=0,"
    "asetnsamples=n=16000:p=0,astats=metadata=1:reset=1,"
    "ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=-"
)


@dataclass(frozen=True, slots=True)
class HypeWindow:
    path: Path
    window_start_sec: float
    duration_sec: float


def audio_levels(path: Path, duration_sec: float) -> list[float]:
    """Resample to mono 16 kHz and collect RMS dBFS per second without retaining PCM."""
    try:
        output = run_ffmpeg(
            [
                "-threads", "1", "-i", str(path.resolve()), "-map", "0:a:0", "-vn",
                "-af", RMS_FILTER, "-f", "null", "-",
            ],
            timeout=max(60, 30 + duration_sec * 0.6),
        )
    except ValueError as error:
        if "matches no streams" not in str(error):
            raise
        return []
    levels = [float(item) for item in AUDIO_RMS.findall(output)]
    return [max(-90.0, value) if math.isfinite(value) else -90.0 for value in levels]


def _zscores(values: Sequence[float]) -> list[float]:
    mean = statistics.fmean(values)
    scale = max(statistics.pstdev(values), 0.5)
    return [(v - mean) / scale for v in values]


def _spaced_best(scores: list[float], count: int, step: int) -> list[int]:
    """Maximize audio score for a full set of spaced starts using interval scheduling."""
    previous = [0.0] * len(scores)
    choices: list[list[bool]] = []
    for needed in range(1, count + 1):
        current = [float("-inf")] * len(scores)
        picked = [False] * len(scores)
        for start, score in enumerate(scores):
            skip = current[start - 1] if start else float("-inf")
            prior = previous[start - step] if start >= step else 0.0 if needed == 1 else float("-inf")
            take = prior + score
            if take > skip:
                current[start], picked[start] = take, True
            else:
                current[start] = skip
        choices.append(picked)
        previous = current

    starts = []
    index = len(scores) - 1
    for picked in reversed(choices):
        while index >= 0 and not picked[index]:
            index -= 1
        if index < 0:
            break
        starts.append(index)
        index -= step
    return sorted(starts, key=lambda offset: (-scores[offset], offset))


def select_window_starts(levels: Sequence[float], duration_sec: float) -> list[float]:
    span = min(WINDOW_SEC, duration_sec)
    last = max(0, math.floor(duration_sec - span))
    spacing = WINDOW_SEC + GAP_BETWEEN_WINDOWS_SEC
    count = min(MAX_WINDOWS, 1 + last // spacing)
    if not levels or max(levels) - min(levels) < 0.5:
        return [float(round(last * index / max(1, count - 1))) for index in range(count)]

    onset = [0.0]
    for index in range(1, len(levels)):
        recent = levels[max(0, index - 3):index]
        onset.append(max(0.0, levels[index] - statistics.fmean(recent)))
    intensity, jump = _zscores(levels), _zscores(onset)
    signal = [0.65 * a + 0.35 * b for a, b in zip(intensity, jump, strict=True)]
    signal.extend([min(signal)] * max(0, last + math.ceil(span) - len(signal)))
    window_scores = []
    for start in range(last + 1):
        values = signal[start:start + math.ceil(span)]
        window_scores.append(0.72 * statistics.fmean(values) + 0.28 * max(values))
    return [float(offset) for offset in _spaced_best(window_scores, count, spacing)]


def encode_proxy(
    source: Path, destination: Path, *, start_sec: float, duration_sec: float,
    max_bytes: int = MAX_PROXY_BYTES, fps: int = 24,
) -> None:
    available_rate = max(100_000, int((max_bytes - 20_000) * 8 * 0.86 / duration_sec))
    audio_rate = min(64_000, available_rate // 6)
    max_video_rate = min(550_000, available_rate - audio_rate)
    resize = (
        "scale='min(iw,if(gte(iw,ih),854,480))':'min(ih,if(gte(iw,ih),480,854))':"
        "force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"
    )
    for video_rate in (max_video_rate, int(max_video_rate * 0.58)):
        run_ffmpeg(
            [
                "-y", "-threads", "1", "-ss", f"{start_sec:.6f}", "-i", str(source.resolve()),
                "-t", f"{duration_sec:.6f}", "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn",
                "-filter_threads", "1", "-vf", resize, "-r", str(fps), "-threads", "1",
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                "-b:v", str(video_rate), "-maxrate", str(video_rate), "-bufsize", str(video_rate * 2),
                "-c:a", "aac", "-b:a", str(audio_rate), "-movflags", "+faststart",
                str(destination.resolve()),
            ],
            timeout=max(90, 5 * duration_sec),
        )
        if 0 < destination.stat().st_size < max_bytes:
            return
    raise ValueError(f"Proxy-ul comprimat depășește bugetul de {max_bytes} octeți: {source.name}")


def prepare_hype_windows(source: Path, duration_sec: float, output_dir: Path) -> list[HypeWindow]:
    output_dir.mkdir(parents=True, exist_ok=True)
    offsets = select_window_starts(audio_levels(source, duration_sec), duration_sec)
    windows = []
    for index, start in enumerate(offsets, 1):
        maximum = min(float(WINDOW_SEC), duration_sec - start)
        target = output_dir / f"window-{index:02}.mp4"
        encode_proxy(source, target, start_sec=start, duration_sec=maximum)
        duration = min(maximum, probe_duration(target))
        windows.append(HypeWindow(target, start, duration))
    return windows

# Stereo side energy is a proposal cue. The model separately verifies audible crowd voices.
_STEREO_WINDOW_FILTER = (
    "aresample=16000:out_chlayout=stereo:first_pts=0,highpass=f=300,lowpass=f=3800,"
    "pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0-0.5*c1,"
    "asetnsamples=n=16000:p=0,astats=metadata=1:reset=1:measure_perchannel=RMS_level:measure_overall=none,"
    "ametadata=mode=print:file=-"
)
_STEREO_RMS = re.compile(rb"lavfi\.astats\.([12])\.RMS_level=([^\r\n]+)")


def _crowd_proposal_signal(source: Path, duration: float, levels: Sequence[float]) -> list[float]:
    if not levels:
        return []
    output = run_ffmpeg(
        [
            "-threads", "1", "-i", str(source.resolve()), "-map", "0:a:0", "-vn",
            "-af", _STEREO_WINDOW_FILTER, "-f", "null", "-",
        ],
        timeout=max(60, 30 + duration * 0.6),
    )
    channels: dict[bytes, list[float]] = {b"1": [], b"2": []}
    for channel, raw in _STEREO_RMS.findall(output):
        level = float(raw)
        channels[channel].append(max(-90.0, level) if math.isfinite(level) else -90.0)

    rise = [
        max(0.0, value - statistics.fmean(levels[max(0, i - 3):i])) if i else 0.0
        for i, value in enumerate(levels)
    ]
    dynamics = _zscores(rise)
    mid, side = channels[b"1"], channels[b"2"]
    if not side or max(side) - min(side) < 1:
        return dynamics
    lateral = _zscores(side)
    prominence = _zscores([s - m for m, s in zip(mid, side)])
    return [
        0.55 * voice_band + 0.25 * off_center + 0.20 * transient
        for voice_band, off_center, transient in zip(lateral, prominence, dynamics)
    ]


def livestream_window_starts(
    source: Path, duration: float, *, candidate_count: int = 12,
) -> tuple[list[float], list[float]]:
    """Propose moments across the source and find three typical same-stream references."""
    import bisect

    if duration < 19:
        return [], []
    levels = audio_levels(source, duration)
    signal = _crowd_proposal_signal(source, duration, levels)
    span = min(WINDOW_SEC, math.floor(duration))
    sample_count = math.floor(duration)
    signal = (signal + [0.0] * sample_count)[:sample_count]
    baseline = _zscores(levels) if levels else [0.0] * sample_count
    baseline = (baseline + [0.0] * sample_count)[:sample_count]
    candidate_count = max(1, min(candidate_count, sample_count // span))

    # Each candidate gets a separate section of the source and room for a lead-in and tail.
    starts = []
    for i in range(candidate_count):
        section_start = sample_count * i // candidate_count
        section_end = sample_count * (i + 1) // candidate_count
        last_start = section_end - span
        if not levels:
            starts.append(float((section_start + last_start) // 2))
            continue
        def score(offset: int) -> float:
            excerpt = signal[offset + 4:offset + min(span, 15)]
            if not excerpt:
                return 0.0
            return 0.65 * max(excerpt) + 0.35 * statistics.fmean(excerpt)

        starts.append(float(max(range(section_start, last_start + 1), key=score)))

    baseline_starts = []
    if not levels:
        return starts, baseline_starts
    for i in range(3):
        start = sample_count * i // 3
        end = sample_count * (i + 1) // 3 - 7
        choices = []
        for offset in range(start, end + 1):
            index = bisect.bisect_right(starts, offset)
            window_before = index > 0 and offset < starts[index - 1] + span
            window_after = index < len(starts) and offset + 7 > starts[index]
            if not (window_before or window_after):
                choices.append(offset)
        if not choices:
            choices = list(range(start, end + 1))
        if choices:
            baseline_starts.append(float(min(
                choices,
                key=lambda offset: (
                    abs(statistics.fmean(baseline[offset:offset + 7]))
                    + abs(statistics.fmean(signal[offset:offset + 7]))
                ),
            )))
    return starts, baseline_starts
