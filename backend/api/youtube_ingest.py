"""YouTube Live & YouTube VOD stream ingest helper (SSRF-safe, FFmpeg + yt-dlp)."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger("rush.youtube_ingest")

ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "music.youtube.com",
}

MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024  # Match MAX_ASSET_BYTES (200 MB)


def find_ffmpeg_binary() -> str:
    """Resolve ffmpeg binary from PATH or ~/.local/bin/ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    local_bin = Path.home() / ".local" / "bin" / "ffmpeg"
    if local_bin.exists():
        return str(local_bin)
    return "ffmpeg"


def validate_youtube_url(raw_url: str) -> str:
    """Strictly allow only public YouTube HTTPS/HTTP URLs (blocks SSRF)."""
    url = (raw_url or "").strip()
    if not url:
        raise ValueError("YouTube URL is required.")
    if any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("YouTube URL contains invalid control characters.")

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// or https:// YouTube URLs are allowed.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_YOUTUBE_HOSTS:
        raise ValueError(
            "Only YouTube links (youtube.com, youtu.be, youtube.com/live/...) are allowed."
        )
    if parsed.username or parsed.password:
        raise ValueError("Credentials in YouTube URL are not allowed.")
    if not parsed.path or parsed.path == "/":
        raise ValueError("Please provide a direct YouTube video or livestream link.")
    return url


def _pick_direct_stream_url(info: dict[str, Any]) -> str | None:
    """Pick a playable direct stream/HLS URL from yt-dlp info dict."""
    if isinstance(info.get("url"), str) and info["url"].startswith("http"):
        return info["url"]
    formats = info.get("formats") or []
    # Prefer <=720p combined mp4 or HLS manifest
    candidates = [
        f
        for f in formats
        if isinstance(f, dict)
        and isinstance(f.get("url"), str)
        and f["url"].startswith("http")
        and f.get("vcodec") not in (None, "none")
    ]
    if not candidates:
        return None

    def _score(f: dict[str, Any]) -> tuple[int, int, int]:
        has_audio = 1 if f.get("acodec") not in (None, "none") else 0
        height = int(f.get("height") or 0)
        under_720 = 1 if 0 < height <= 720 else 0
        is_mp4 = 1 if (f.get("ext") == "mp4" or "m3u8" in str(f.get("protocol", ""))) else 0
        return (has_audio, under_720, is_mp4 * 1000 + min(height, 720))

    candidates.sort(key=_score, reverse=True)
    return candidates[0]["url"]


def _capture_with_ffmpeg(
    stream_url: str,
    dest_mp4: Path,
    duration_sec: int,
    start_sec: int | None,
    ffmpeg_bin: str,
) -> None:
    """Capture a bounded MP4 segment directly via ffmpeg (fast for live HLS or VOD)."""
    dest_mp4.parent.mkdir(parents=True, exist_ok=True)
    base_cmd = [ffmpeg_bin, "-y", "-loglevel", "error"]
    if start_sec is not None and start_sec > 0:
        base_cmd += ["-ss", str(start_sec)]
    base_cmd += ["-i", stream_url, "-t", str(duration_sec)]

    # Try fast stream-copy first; fallback to quick H.264/AAC transcode if codec isn't MP4-compatible
    copy_cmd = base_cmd + ["-c", "copy", "-movflags", "+faststart", str(dest_mp4)]
    res = subprocess.run(copy_cmd, capture_output=True, text=True, timeout=180)
    if res.returncode == 0 and dest_mp4.exists() and dest_mp4.stat().st_size > 10_000:
        return

    dest_mp4.unlink(missing_ok=True)
    encode_cmd = base_cmd + [
        "-vf",
        "scale='min(1280,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(dest_mp4),
    ]
    res2 = subprocess.run(encode_cmd, capture_output=True, text=True, timeout=240)
    if res2.returncode != 0 or not dest_mp4.exists() or dest_mp4.stat().st_size == 0:
        err = (res2.stderr or res.stderr or "FFmpeg capture failed").strip()[:280]
        raise RuntimeError(f"Could not capture YouTube stream with FFmpeg: {err}")


def download_youtube_stream(
    url: str,
    dest_mp4: Path,
    *,
    clip_duration_sec: int = 90,
    start_sec: int | None = None,
) -> dict[str, Any]:
    """Download a YouTube livestream segment or YouTube video clip into dest_mp4."""
    clean_url = validate_youtube_url(url)
    try:
        import yt_dlp
        from yt_dlp.utils import download_range_func
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is not installed in the backend environment."
        ) from exc

    ffmpeg_bin = find_ffmpeg_binary()
    ffmpeg_dir = str(Path(ffmpeg_bin).parent) if os.path.sep in ffmpeg_bin else None

    probe_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "format": "best[ext=mp4][height<=720]/best[height<=720]/bestvideo[height<=720]+bestaudio/best",
    }
    if ffmpeg_dir:
        probe_opts["ffmpeg_location"] = ffmpeg_dir

    with yt_dlp.YoutubeDL(probe_opts) as ydl:
        info = ydl.extract_info(clean_url, download=False)
        if not isinstance(info, dict):
            raise RuntimeError("Could not read metadata from YouTube URL.")
        # If playlist wrapper returned despite noplaylist, grab first entry
        if "entries" in info and info["entries"]:
            info = next((e for e in info["entries"] if e), None)
            if not isinstance(info, dict):
                raise RuntimeError("Empty YouTube playlist or unavailable video.")

    title = str(info.get("title") or "YouTube Live Stream").strip()[:160]
    uploader = str(info.get("uploader") or info.get("channel") or "YouTube Live").strip()[:120]
    is_live = bool(info.get("is_live") or info.get("live_status") == "is_live")
    total_duration = info.get("duration")
    stream_url = _pick_direct_stream_url(info)

    dest_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_stem = dest_mp4.with_suffix("")

    if is_live:
        if not stream_url:
            raise RuntimeError("Live YouTube stream did not expose a playable HLS URL.")
        _capture_with_ffmpeg(
            stream_url,
            dest_mp4,
            duration_sec=clip_duration_sec,
            start_sec=None,
            ffmpeg_bin=ffmpeg_bin,
        )
    else:
        need_trim = (start_sec is not None and start_sec > 0) or (
            isinstance(total_duration, (int, float)) and total_duration > clip_duration_sec + 5
        )
        start = max(0, int(start_sec or 0))
        end = start + clip_duration_sec

        dl_opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "outtmpl": f"{tmp_stem}.%(ext)s",
            "format": "best[ext=mp4][height<=720]/bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720]/best",
            "merge_output_format": "mp4",
            "max_filesize": MAX_DOWNLOAD_BYTES,
        }
        if ffmpeg_dir:
            dl_opts["ffmpeg_location"] = ffmpeg_dir
        if need_trim:
            dl_opts["download_ranges"] = download_range_func(None, [(start, end)])
            dl_opts["force_keyframes_at_cuts"] = True

        try:
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.download([clean_url])
        except Exception as dl_exc:
            logger.warning("yt-dlp download failed (%s); attempting direct ffmpeg capture", dl_exc)
            if not stream_url:
                raise RuntimeError(f"YouTube download failed: {dl_exc}") from dl_exc
            _capture_with_ffmpeg(
                stream_url,
                dest_mp4,
                duration_sec=clip_duration_sec,
                start_sec=start if need_trim else None,
                ffmpeg_bin=ffmpeg_bin,
            )

        # Normalize output filename if yt-dlp wrote a sibling extension
        if not dest_mp4.exists():
            candidates = sorted(
                p for p in dest_mp4.parent.glob(f"{dest_mp4.stem}.*") if p.is_file()
            )
            if candidates:
                produced = candidates[0]
                if produced.suffix.lower() == ".mp4":
                    produced.replace(dest_mp4)
                else:
                    _capture_with_ffmpeg(
                        str(produced),
                        dest_mp4,
                        duration_sec=clip_duration_sec,
                        start_sec=None,
                        ffmpeg_bin=ffmpeg_bin,
                    )
                    produced.unlink(missing_ok=True)

    if not dest_mp4.exists() or dest_mp4.stat().st_size == 0:
        raise RuntimeError("YouTube ingest produced an empty file.")

    size_bytes = dest_mp4.stat().st_size
    if size_bytes > MAX_DOWNLOAD_BYTES:
        dest_mp4.unlink(missing_ok=True)
        raise RuntimeError("Downloaded YouTube clip exceeds the 200 MB limit.")

    return {
        "title": title,
        "uploader": uploader,
        "is_live": is_live,
        "source_duration": total_duration,
        "size_bytes": size_bytes,
    }
