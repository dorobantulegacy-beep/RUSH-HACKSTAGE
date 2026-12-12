"""Locate the FFmpeg tools and measure media duration in source seconds."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path

VIDEO_SUFFIXES = {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".mts", ".ts", ".webm"}


def executable(name: str) -> str:
    location = os.getenv(f"RUSH_{name.upper()}")
    if location:
        return location
    if found := shutil.which(name):
        return found
    raise FileNotFoundError(f"{name} lipsește din PATH. Setează RUSH_{name.upper()}.")


def probe_duration(path: str | Path) -> float:
    result = subprocess.run(
        [
            executable("ffprobe"), "-v", "error", "-select_streams", "v:0",
            "-show_entries", "format=duration:stream=duration", "-of", "json",
            str(Path(path).resolve()),
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
    )
    if result.returncode:
        raise ValueError(f"ffprobe: {result.stderr.strip()[-600:]}")
    info = json.loads(result.stdout)
    durations = [info.get("format", {}).get("duration")]
    durations.extend(item.get("duration") for item in info.get("streams", []))
    for value in durations:
        try:
            duration = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(duration) and duration > 0:
            return duration
    raise ValueError(f"Durată video indisponibilă: {Path(path).name}")


def run_ffmpeg(args: list[str], *, timeout: float) -> bytes:
    result = subprocess.run(
        [executable("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", *args],
        capture_output=True, timeout=timeout,
    )
    if result.returncode:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"ffmpeg: {message[-900:]}")
    return result.stdout
