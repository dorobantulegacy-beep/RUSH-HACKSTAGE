"""Render short Reels from ordered cuts of authorized local originals."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from PIL import Image, ImageDraw

from ._branding import fit_text, load_logo
from .preprocessor import (
    MediaPreprocessingError,
    _destination_path,
    _probe_video,
    _run_tool,
    _source_path,
    _staged_output,
    _VideoProbe,
)


_FPS = 30
_AUDIO_RATE = 44_100
_RESOLUTIONS = ((1080, 1920), (720, 1280))
_REEL_TIMEOUT_SEC = 120


class ReelRenderError(RuntimeError):
    """The staged Reel could not be completed."""


@dataclass(frozen=True)
class ReelSegment:
    """A cut in seconds relative to the first video frame of an original."""

    source: Path
    start_sec: float
    end_sec: float


@dataclass(frozen=True)
class _PreparedCut:
    source: Path
    probe: _VideoProbe
    seek_sec: float
    frame_count: int


def _prepare_cuts(segments: Sequence[ReelSegment], output: Path) -> list[_PreparedCut]:
    if not 4 <= len(segments) <= 6:
        raise ValueError("A Reel requires 4 to 6 segments")
    durations: list[float] = []
    for segment in segments:
        start, end = segment.start_sec, segment.end_sec
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            raise ValueError("Reel segments need finite timestamps with 0 <= start < end")
        durations.append(end - start)
    if not 15 - 1e-8 <= math.fsum(durations) <= 20 + 1e-8:
        raise ValueError("Reel cuts must total 15 to 20 seconds")

    probes: dict[Path, _VideoProbe] = {}
    cuts: list[_PreparedCut] = []
    frames_so_far = 0
    for index, segment in enumerate(segments):
        source = _source_path(segment.source)
        _destination_path(source, output)
        if source not in probes:
            probes[source] = _probe_video(source)
        probe = probes[source]
        if segment.end_sec > probe.metadata["duration_sec"] + 1e-8:
            raise ValueError(f"Segment {index + 1} exceeds the video duration of {source.name}")
        frame_boundary = round(math.fsum(durations[: index + 1]) * _FPS)
        frame_count = frame_boundary - frames_so_far
        if not frame_count:
            raise ValueError(f"Segment {index + 1} is shorter than one output frame")
        cuts.append(_PreparedCut(source, probe, segment.start_sec + probe.video_offset_sec, frame_count))
        frames_so_far = frame_boundary
    return cuts


def _scale(width: int, height: int, mode: str) -> str:
    return f"scale={width}:{height}:force_original_aspect_ratio={mode}:force_divisible_by=2:reset_sar=1"


def _video_filters(
    index: int, cut: _PreparedCut, width: int, height: int, landscape_mode: str
) -> list[str]:
    probe = cut.probe
    video = probe.metadata
    display_ratio = video["width"] * probe.sample_aspect_ratio / video["height"]
    if math.isclose(abs(video["rotation_degrees"]) % 180, 90, abs_tol=0.1):
        display_ratio = 1 / display_ratio
    normalized = (
        f"[{index}:{probe.video_index}]fps={_FPS}:start_time=0,"
        f"tpad=stop_mode=clone:stop=1,trim=end_frame={cut.frame_count},setpts=N/({_FPS}*TB)"
    )
    if display_ratio > 1 and landscape_mode == "blur":
        background_width = width // 4 // 2 * 2
        background_height = height // 4 // 2 * 2
        return [
            f"{normalized},split[back{index}][front{index}]",
            (
                f"[back{index}]{_scale(background_width, background_height, 'increase')},"
                f"crop={background_width}:{background_height},boxblur=8:2,scale={width}:{height}[bg{index}]"
            ),
            f"[front{index}]{_scale(width, height, 'decrease')}[fg{index}]",
            f"[bg{index}][fg{index}]overlay=(W-w)/2:(H-h)/2:shortest=1,setsar=1,format=yuv420p[v{index}]",
        ]
    return [f"{normalized},{_scale(width, height, 'increase')},crop={width}:{height},format=yuv420p[v{index}]"]


def _audio_filter(index: int, cut: _PreparedCut) -> str:
    samples = cut.frame_count * (_AUDIO_RATE // _FPS)
    if cut.probe.audio_index is None:
        source = f"anullsrc=r={_AUDIO_RATE}:cl=stereo"
    else:
        source = (
            f"[{index}:{cut.probe.audio_index}]aresample={_AUDIO_RATE}:async=1:first_pts=0,"
            f"apad=whole_len={samples}"
        )
    return (
        f"{source},aformat=sample_fmts=fltp:sample_rates={_AUDIO_RATE}:channel_layouts=stereo,"
        f"atrim=end_sample={samples},asetpts=N/SR/TB[a{index}]"
    )


def _render_args(
    cuts: list[_PreparedCut], width: int, height: int, landscape_mode: str, branding: Path | None
) -> list[str]:
    args = ["-hide_banner", "-loglevel", "error", "-nostdin", "-xerror", "-y", "-filter_complex_threads", "2"]
    filters: list[str] = []
    for index, cut in enumerate(cuts):
        # A small lookahead lets the frame-rate filter choose the last retained frame.
        read_sec = (cut.frame_count + 2) / _FPS
        args += [
            "-threads", "2", "-protocol_whitelist", "file",
            "-ss", f"{cut.seek_sec:.6f}", "-t", f"{read_sec:.6f}", "-i", str(cut.source),
        ]
        filters.extend(_video_filters(index, cut, width, height, landscape_mode))
        filters.append(_audio_filter(index, cut))
    pairs = "".join(f"[v{index}][a{index}]" for index in range(len(cuts)))
    filters.append(f"{pairs}concat=n={len(cuts)}:v=1:a=1[video][audio]")
    video_label = "[video]"
    if branding is not None:
        args += ["-protocol_whitelist", "file", "-f", "image2", "-pattern_type", "none", "-i", str(branding)]
        filters.append(f"[video][{len(cuts)}:v]overlay=0:0:eof_action=repeat[branded]")
        video_label = "[branded]"
    args += [
        "-filter_complex", ";".join(filters), "-map", video_label, "-map", "[audio]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-threads", "4", "-pix_fmt", "yuv420p",
        "-r", str(_FPS), "-c:a", "aac", "-ar", str(_AUDIO_RATE), "-ac", "2",
        "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart",
    ]
    return args


def _make_branding(
    path: Path,
    resolution: tuple[int, int],
    logo_path: Path | None,
    lower_third: str | None,
    font_path: Path | None,
) -> Path | None:
    if logo_path is None and not lower_third:
        return None
    layer = Image.new("RGBA", resolution)
    width, height = resolution
    margin = width // 20
    if logo_path is not None:
        logo = load_logo(logo_path, (width // 6, height // 16))
        layer.alpha_composite(logo, (width - margin - logo.width, height // 16))
    if lower_third and font_path is not None:
        draw = ImageDraw.Draw(layer)
        padding = width // 45
        fitted = fit_text(
            draw,
            lower_third,
            font_path,
            width=width - 2 * (margin + padding),
            height=height // 10,
            max_size=width // 20,
            min_size=width // 33,
        )
        bottom = round(height * 0.81)
        top = bottom - fitted.height - 2 * padding
        draw.rounded_rectangle(
            (margin, top, margin + fitted.width + 2 * padding, bottom),
            radius=padding // 2,
            fill=(0, 0, 0, 184),
        )
        fitted.draw(draw, margin + padding, top + padding)
    layer.save(path, format="PNG")
    return path


def _verify_reel(path: Path, resolution: tuple[int, int], frames: int) -> None:
    probe = _probe_video(path)
    info = probe.metadata
    if (
        (info["width"], info["height"]) != resolution
        or info["video_codec"] != "h264"
        or info["rotation_degrees"] != 0
        or info["fps"] != _FPS
        or probe.frame_count != frames
        or probe.pixel_format != "yuv420p"
        or probe.sample_aspect_ratio != 1
        or info["audio_codec"] != "aac"
        or info["audio_sample_rate"] != _AUDIO_RATE
        or info["audio_channels"] != 2
        or abs(info["duration_sec"] - frames / _FPS) > 1 / _FPS
    ):
        raise ReelRenderError(f"Rendered Reel does not match the output profile: {info}, frames={probe.frame_count}")


def render_reel(
    segments: Sequence[ReelSegment],
    destination: Path | str,
    *,
    resolution: tuple[int, int] = (1080, 1920),
    landscape_mode: Literal["blur", "crop"] = "blur",
    logo_path: Path | None = None,
    lower_third: str | None = None,
    font_path: Path | None = None,
) -> Path:
    """Encode the ordered cuts to MP4 and atomically publish the validated file."""
    output = Path(destination).absolute()
    if output.suffix.lower() != ".mp4":
        raise ValueError("Reel destination must end in .mp4")
    if resolution not in _RESOLUTIONS or landscape_mode not in ("blur", "crop"):
        raise ValueError("Use 1080x1920 or 720x1280 and landscape mode blur or crop")
    if lower_third and font_path is None:
        raise ValueError("Provide a local brand font for the lower-third")
    try:
        cuts = _prepare_cuts(tuple(segments), output)
        logo = _source_path(logo_path) if logo_path is not None else None
        with _staged_output(output) as staged:
            with TemporaryDirectory(dir=staged.parent, prefix=".rush-brand-") as workdir:
                branding = _make_branding(Path(workdir) / "branding.png", resolution, logo, lower_third, font_path)
                args = _render_args(cuts, *resolution, landscape_mode, branding)
                _run_tool("ffmpeg", [*args, str(staged)], _REEL_TIMEOUT_SEC)
            _verify_reel(staged, resolution, sum(cut.frame_count for cut in cuts))
    except (OSError, Image.DecompressionBombError, MediaPreprocessingError) as exc:
        raise ReelRenderError(f"Could not render {output.name}: {exc}") from exc
    return output
