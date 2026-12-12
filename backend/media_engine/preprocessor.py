"""Local thumbnail and video ingestion helpers for the RUSH Media Engine."""

import json
import logging
import math
import os
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, TypedDict

from PIL import Image, ImageOps


_LOG = logging.getLogger(__name__)
_PROBE_TIMEOUT_SEC = 15
_PROXY_TIMEOUT_SEC = 180
_PROXY_SIZE_TARGET_BYTES = 6_000_000
_PROXY_SIZE_TARGET_DURATION_SEC = 90
_PROXY_VIDEO_KBPS = 500
_PROXY_AUDIO_KBPS = 96
_IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}


class MediaPreprocessingError(RuntimeError):
    """A media operation failed and did not publish an output."""


class VideoMetadata(TypedDict):
    duration_sec: float
    width: int
    height: int
    rotation_degrees: float
    video_codec: str
    fps: float | None
    avg_frame_rate: str | None
    r_frame_rate: str | None
    has_audio: bool
    audio_codec: str | None
    audio_sample_rate: int | None
    audio_channels: int | None


@dataclass(frozen=True)
class _VideoProbe:
    metadata: VideoMetadata
    video_index: int
    audio_index: int | None
    video_offset_sec: float
    sample_aspect_ratio: Fraction
    pixel_format: str | None
    frame_count: int | None


def _source_path(src: Path | str) -> Path:
    path = Path(src).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Media source is missing or is not a file: {path}")
    return path


def _destination_path(source: Path, dst: Path | str) -> Path:
    path = Path(dst).absolute()
    if path.resolve() == source or (path.is_file() and path.samefile(source)):
        raise ValueError("The destination must be separate from the original media file")
    return path


@contextmanager
def _staged_output(destination: Path) -> Iterator[Path]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=destination.parent, prefix=".rush-", suffix=destination.suffix, delete=False
    ) as handle:
        staged = Path(handle.name)
    try:
        yield staged
        os.replace(staged, destination)
    finally:
        staged.unlink(missing_ok=True)


def make_photo_thumb(src: Path | str, dst: Path | str, max_dim: int = 1024) -> Path:
    """Write an EXIF-corrected JPEG or PNG thumbnail and return its absolute path."""
    if type(max_dim) is not int or max_dim < 1:
        raise ValueError("max_dim must be a positive integer")
    source = _source_path(src)
    destination = _destination_path(source, dst)
    output_format = _IMAGE_FORMATS.get(destination.suffix.lower())
    if output_format is None:
        raise ValueError("Photo thumbnail destination must end in .jpg, .jpeg or .png")

    try:
        if source.suffix.lower() == ".arw":
            from ai_engine.photo_features import load_photo

            thumbnail = load_photo(source, max_dim)
            thumbnail.info.clear()
            with _staged_output(destination) as staged:
                if output_format == "JPEG":
                    thumbnail.save(staged, format=output_format, quality=85)
                else:
                    thumbnail.save(staged, format=output_format)
            return destination

        with Image.open(source) as image:
            if Image.MAX_IMAGE_PIXELS is not None and image.width * image.height > Image.MAX_IMAGE_PIXELS:
                raise MediaPreprocessingError(f"Photo exceeds the pixel limit: {source.name}")
            if max(image.size) > max_dim:
                scale = max_dim / max(image.size)
                draft_size = tuple(max(1, round(dimension * scale)) for dimension in image.size)
                image.draft(None, draft_size)

            oriented = ImageOps.exif_transpose(image)
            has_alpha = "A" in oriented.getbands() or "transparency" in oriented.info
            thumbnail = oriented.convert("RGBA" if has_alpha else "RGB")
            thumbnail.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            if has_alpha and output_format == "JPEG":
                background = Image.new("RGB", thumbnail.size, "white")
                background.paste(thumbnail, mask=thumbnail.getchannel("A"))
                thumbnail = background

            thumbnail.info.clear()
            with _staged_output(destination) as staged:
                if output_format == "JPEG":
                    thumbnail.save(staged, format=output_format, quality=85)
                else:
                    thumbnail.save(staged, format=output_format)
    except (OSError, Image.DecompressionBombError) as exc:
        _LOG.warning("Thumbnail failed for %s: %s", source.name, exc)
        raise MediaPreprocessingError(f"Could not create thumbnail for {source.name}: {exc}") from exc
    return destination


def _run_tool(tool: str, args: list[str], timeout: int) -> str:
    executable = shutil.which(tool)
    if executable is None:
        raise MediaPreprocessingError(f"{tool} was not found on PATH")
    _LOG.debug("Running %s with timeout %ss", tool, timeout)
    try:
        result = subprocess.run(
            [executable, *args],
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired as exc:
        _LOG.warning("%s timed out after %ss", tool, timeout)
        raise MediaPreprocessingError(f"{tool} timed out after {timeout}s") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()[-1500:]
        _LOG.warning("%s failed with code %s: %s", tool, exc.returncode, detail)
        raise MediaPreprocessingError(f"{tool} exited with code {exc.returncode}: {detail}") from exc
    except OSError as exc:
        raise MediaPreprocessingError(f"Could not start {tool}: {exc}") from exc
    return result.stdout


def _finite_number(value: object) -> float | None:
    try:
        number = float(str(value))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _positive_number(value: object) -> float | None:
    number = _finite_number(value)
    return number if number is not None and number > 0 else None


def _frame_rate(value: str | None) -> Fraction | None:
    try:
        rate = Fraction(value) if value else None
    except (ValueError, ZeroDivisionError):
        return None
    return rate if rate and rate > 0 else None


def _rotation(video: dict[str, Any]) -> float:
    side_data = next(
        (entry["rotation"] for entry in video.get("side_data_list", []) if "rotation" in entry),
        None,
    )
    # Legacy rotate tags use the opposite sign from FFprobe's display matrix.
    rotation = float(side_data) if side_data is not None else -float(video.get("tags", {}).get("rotate", 0))
    if not math.isfinite(rotation):
        raise ValueError("Non-finite video rotation")
    return rotation or 0.0


def _probe_video(path: Path) -> _VideoProbe:
    stdout = _run_tool(
        "ffprobe",
        ["-v", "error", "-protocol_whitelist", "file", "-show_format", "-show_streams", "-of", "json", str(path)],
        _PROBE_TIMEOUT_SEC,
    )
    try:
        probe = json.loads(stdout)
        streams = probe["streams"]
        video = next(
            stream for stream in streams
            if stream["codec_type"] == "video" and not stream.get("disposition", {}).get("attached_pic")
        )
        audio = next((stream for stream in streams if stream["codec_type"] == "audio"), None)
        container = probe.get("format", {})
        container_start = _finite_number(container.get("start_time")) or 0.0
        video_start = _finite_number(video.get("start_time"))
        video_offset = max(0.0, video_start - container_start) if video_start is not None else 0.0
        container_duration = _positive_number(container.get("duration"))
        duration = _positive_number(video.get("duration"))
        if duration is None and container_duration is not None:
            duration = container_duration - video_offset
        width, height = int(video["width"]), int(video["height"])
        if duration is None or duration <= 0 or min(width, height) < 1:
            raise ValueError("Video duration or dimensions are unavailable")
        avg_rate, nominal_rate = _frame_rate(video.get("avg_frame_rate")), _frame_rate(video.get("r_frame_rate"))
        rate = avg_rate or nominal_rate
        sample_rate = _positive_number(audio.get("sample_rate")) if audio is not None else None
        channels = _positive_number(audio.get("channels")) if audio is not None else None
        metadata = VideoMetadata(
            duration_sec=duration,
            width=width,
            height=height,
            rotation_degrees=_rotation(video),
            video_codec=video["codec_name"],
            fps=float(rate) if rate else None,
            avg_frame_rate=str(avg_rate) if avg_rate else None,
            r_frame_rate=str(nominal_rate) if nominal_rate else None,
            has_audio=audio is not None,
            audio_codec=audio.get("codec_name") if audio is not None else None,
            audio_sample_rate=int(sample_rate) if sample_rate is not None else None,
            audio_channels=int(channels) if channels is not None else None,
        )
        ratio = _frame_rate(video.get("sample_aspect_ratio", "").replace(":", "/"))
        frames = _positive_number(video.get("nb_frames"))
        return _VideoProbe(
            metadata=metadata,
            video_index=int(video["index"]),
            audio_index=int(audio["index"]) if audio is not None else None,
            video_offset_sec=video_offset,
            sample_aspect_ratio=ratio or Fraction(1),
            pixel_format=video.get("pix_fmt"),
            frame_count=int(frames) if frames is not None else None,
        )
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError) as exc:
        raise MediaPreprocessingError(f"No usable video metadata for {path.name}") from exc


def get_video_metadata(src: Path | str) -> VideoMetadata:
    """Return metadata for the first playable video stream and optional audio.

    Width and height describe the coded frame before the display rotation.
    Frame rates are descriptive. For VFR editing use stream timestamps.
    """
    return _probe_video(_source_path(src)).metadata


def make_video_proxy(src: Path | str, dst: Path | str) -> Path:
    """Write an H.264 MP4 analysis proxy at 480 px height and return its path."""
    source = _source_path(src)
    destination = _destination_path(source, dst)
    if destination.suffix.lower() != ".mp4":
        raise ValueError("Video proxy destination must end in .mp4")
    probe = _probe_video(source)
    # Reserve room for AAC and muxing overhead on the 90-second size target.
    budget_duration = min(probe.metadata["duration_sec"], _PROXY_SIZE_TARGET_DURATION_SEC)
    budget_kbps = _PROXY_SIZE_TARGET_BYTES * 8 * 0.96 / (1000 * budget_duration)
    audio_kbps = _PROXY_AUDIO_KBPS if probe.audio_index is not None else 0
    video_kbps = int(min(_PROXY_VIDEO_KBPS, budget_kbps - audio_kbps))
    args = [
        "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror", "-y",
        "-protocol_whitelist", "file", "-i", str(source),
        "-map", f"0:{probe.video_index}",
    ]
    if probe.audio_index is not None:
        args += ["-map", f"0:{probe.audio_index}", "-c:a", "aac", "-b:a", f"{audio_kbps}k"]
    args += [
        "-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-b:v", f"{video_kbps}k",
        "-fps_mode", "passthrough", "-enc_time_base", "demux",
        "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart",
    ]
    try:
        with _staged_output(destination) as staged:
            _run_tool("ffmpeg", [*args, str(staged)], _PROXY_TIMEOUT_SEC)
            result = get_video_metadata(staged)
            if (
                result["height"] != 480
                or result["width"] % 2
                or result["video_codec"] != "h264"
                or result["has_audio"] != probe.metadata["has_audio"]
                or (result["has_audio"] and result["audio_codec"] != "aac")
            ):
                raise MediaPreprocessingError(f"Unexpected proxy streams for {source.name}")
    except OSError as exc:
        raise MediaPreprocessingError(f"Could not publish proxy for {source.name}: {exc}") from exc
    return destination
