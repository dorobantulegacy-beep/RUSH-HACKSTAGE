"""Verify livestream selection by rendering the approved clips with the Media Engine."""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

from ..livestream_clips import LivestreamClip, find_livestream_clips
from ..schemas import BrandProfileInput


def _draw_upper_caption(
    layer: Image.Image, text: str, font_path: Path, image_top: int,
) -> None:
    width, height = layer.size
    max_bottom = min(height // 3, image_top - 16)
    min_top = height // 7  # Reserve the established watermark area.
    draw = ImageDraw.Draw(layer)
    stroke = max(2, width // 420)
    for size in range(width // 15, width // 33 - 1, -1):
        font = ImageFont.truetype(str(font_path), size=size)
        spacing = max(5, size // 6)
        bounds = draw.multiline_textbbox(
            (0, 0), text, font=font, align="center", spacing=spacing, stroke_width=stroke,
        )
        text_width, text_height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        if text_width > width * 0.84 or text_height > max_bottom - min_top:
            continue
        top = min(max_bottom - text_height, max(min_top, round(height * .23 - text_height / 2)))
        draw.multiline_text(
            ((width - text_width) / 2 - bounds[0], top - bounds[1]), text,
            fill="white", font=font, align="center", spacing=spacing,
            stroke_width=stroke, stroke_fill=(8, 8, 8, 245),
        )
        return
    raise ValueError("The rendered upper third has no clear band above the foreground for this caption.")


def render_livestream_clips(
    source: Path, clips: list[LivestreamClip], output: Path, *, font: Path, logo: Path | None,
) -> list[dict]:
    # Use the same filter graph, branding, staging and export checks as the Reel renderer.
    from media_engine import reel_renderer as renderer
    from media_engine.preprocessor import _probe_video, _run_tool, _staged_output

    source = source.resolve(strict=True)
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    probe = _probe_video(source)
    meta = probe.metadata
    display_ar = meta["width"] * float(probe.sample_aspect_ratio) / meta["height"]
    if abs(meta["rotation_degrees"]) % 180 > 45:
        display_ar = 1 / display_ar
    width, height = renderer._RESOLUTIONS[0]
    # The existing blur layout keeps the landscape foreground centered at its original aspect.
    # Place the text above that foreground, clear of every face in it.
    image_top = int((height - width / display_ar) / 2) if display_ar > 1 else 0
    results = []
    with TemporaryDirectory(dir=output.parent, prefix=".rush-live-clips-") as workdir:
        work = Path(workdir)
        product = work / "result"
        product.mkdir()
        for rank, clip in enumerate(clips, 1):
            if not (0 <= clip.start_sec < clip.end_sec <= meta["duration_sec"]):
                raise ValueError("Clip interval is outside the livestream.")
            frames = round((clip.end_sec - clip.start_sec) * renderer._FPS)
            cut = renderer._PreparedCut(source, probe, clip.start_sec + probe.video_offset_sec, frames)
            overlay = work / "overlay.png"
            logo_layer = renderer._make_branding(overlay, (width, height), logo, None, None)
            if logo_layer is None:
                layer = Image.new("RGBA", (width, height))
            else:
                with Image.open(logo_layer) as image:
                    layer = image.convert("RGBA")
            best = getattr(clip.captions, clip.captions.best)
            _draw_upper_caption(layer, best.on_screen, font, image_top)
            layer.save(overlay, format="PNG")
            layer.close()
            name = f"{rank:02d}-{clip.moment_type.replace('_', '-')}.mp4"
            with _staged_output(product / name) as staged:
                _run_tool("ffmpeg", [
                    *renderer._render_args([cut], width, height, "blur", overlay), str(staged),
                ], renderer._REEL_TIMEOUT_SEC)
                renderer._verify_reel(staged, (width, height), frames)
                _run_tool("ffmpeg", [
                    "-v", "error", "-xerror", "-i", str(staged), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-",
                ], renderer._REEL_TIMEOUT_SEC)
            choices = {
                style: {
                    "on_screen": getattr(clip.captions, style).on_screen.splitlines(),
                    "post_description": getattr(clip.captions, style).post_description,
                }
                for style in ("funny", "emotional", "hype")
            }
            results.append({
                "rank": rank, "file": name,
                "start_sec": round(clip.start_sec, 3), "end_sec": round(clip.end_sec, 3),
                "trigger_sec": round(clip.trigger_sec, 3),
                "drop_sec": round(clip.drop_sec, 3) if clip.drop_sec is not None else None,
                "moment_type": clip.moment_type, "reason": clip.reason, "crowd": clip.crowd,
                "ending_cue": clip.ending_cue, "shown_caption": clip.captions.best, "captions": choices,
            })
        (product / "highlights.json").write_text(
            json.dumps({"source": source.name, "clips": results}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if product.resolve().parent.parent != output.parent:
            raise RuntimeError("The staged output is outside the destination parent.")
        product.rename(output)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, required=True)
    parser.add_argument("--artist", required=True)
    parser.add_argument("--stage", default="Mainstage")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--logo", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    brand = BrandProfileInput(festival_id="beach-please", name="Beach, Please!", mandatory_hashtags=["#BeachPlease"])
    clock = time.perf_counter()
    clips = find_livestream_clips(args.live, brand, args.artist, args.stage)
    print(f"AI analysis {time.perf_counter() - clock:.1f} s", flush=True)
    render_start = time.perf_counter()
    results = render_livestream_clips(args.live, clips, args.output, font=args.font, logo=args.logo)
    print(f"MP4 render and QA {time.perf_counter() - render_start:.1f} s", flush=True)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"{len(results)} approved clips in {time.perf_counter() - clock:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
