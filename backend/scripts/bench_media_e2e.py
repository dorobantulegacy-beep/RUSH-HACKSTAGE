"""Benchmark E2E real pe motorul media O4 (TASKS E12 — țintă RUSH 20–35s).

Rulează într-un director temporar, fără să modifice rush.db sau storage/:
1. Generează 6 poze HD (1920x1080) + 2 clipuri HD (10s, 1080p, 30fps, H.264/AAC) + logo PNG transparent.
2. Măsoară preprocesarea (`make_photo_thumb`, `make_video_proxy`, `get_video_metadata`).
3. Măsoară randarea în paralel (Ramura Foto `render_carousel` || Ramura Video `render_reel`).
4. Măsoară împachetarea ZIP (`export_zip`) și validează contractul (`build_rendered_package`).

Rulează din rădăcina repo-ului sau backend/:
    python backend/scripts/bench_media_e2e.py
    python backend/scripts/bench_media_e2e.py --res 720x1280
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _refresh_windows_path() -> None:
    if sys.platform != "win32" or shutil.which("ffmpeg"):
        return
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            user_path, _ = winreg.QueryValueEx(key, "Path")
            if user_path:
                os.environ["PATH"] = f"{os.path.expandvars(user_path)}{os.pathsep}{os.environ.get('PATH', '')}"
    except OSError:
        pass


def _find_font() -> Path | None:
    bundled = BACKEND_DIR / "assets" / "RushDisplay-Bold.ttf"
    if bundled.is_file():
        return bundled
    assets_dir = BACKEND_DIR / "assets"
    if assets_dir.is_dir():
        for ext in ("*.ttf", "*.otf"):
            found = next(assets_dir.rglob(ext), None)
            if found:
                return found
    for fallback in (
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path(r"C:\Windows\Fonts\segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ):
        if fallback.is_file():
            return fallback
    return None


def _generate_inputs(root: Path) -> tuple[list[Path], list[Path], Path]:
    from PIL import Image, ImageDraw

    photos: list[Path] = []
    palette = [
        (0, 229, 255),
        (255, 60, 172),
        (124, 58, 237),
        (34, 197, 94),
        (255, 140, 0),
        (59, 130, 246),
    ]
    for idx, rgb in enumerate(palette, start=1):
        img = Image.new("RGB", (1920, 1080), (16, 18, 28))
        draw = ImageDraw.Draw(img)
        draw.rectangle((120, 120, 1800, 960), outline=rgb, width=16)
        draw.ellipse((660, 240, 1260, 840), fill=rgb)
        path = root / f"photo_{idx:02}.jpg"
        img.save(path, format="JPEG", quality=92)
        photos.append(path)

    # Logo PNG transparent (RGBA) conform media_engine._branding.load_logo
    logo = Image.new("RGBA", (320, 120), (0, 0, 0, 0))
    draw = ImageDraw.Draw(logo)
    draw.rounded_rectangle((8, 8, 312, 112), radius=20, fill=(0, 229, 255, 220))
    logo_path = root / "logo.png"
    logo.save(logo_path, format="PNG")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg lipsește din PATH.")

    clips: list[Path] = []
    for idx, freq in enumerate((440, 523), start=1):
        clip = root / f"clip_{idx:02}.mp4"
        subprocess.run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-f", "lavfi", "-i", f"testsrc2=size=1920x1080:rate=30:duration=10",
                "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100:duration=10",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                str(clip),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        clips.append(clip)

    return photos, clips, logo_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark E2E real pe media_engine (O4).")
    parser.add_argument("--res", choices=("1080x1920", "720x1280"), default="1080x1920", help="Rezoluție Reel")
    args = parser.parse_args()
    resolution = (1080, 1920) if args.res == "1080x1920" else (720, 1280)

    from media_engine.contracts import build_rendered_package
    from media_engine.photo_renderer import CarouselPhoto, render_carousel
    from media_engine.preprocessor import get_video_metadata, make_photo_thumb, make_video_proxy
    from media_engine.reel_renderer import ReelSegment, render_reel
    from media_engine.zip_packager import export_zip

    _refresh_windows_path()
    font_path = _find_font()
    print(f"=== RUSH Media Engine Benchmark ({args.res}, font={font_path.name if font_path else 'none'}) ===")

    with tempfile.TemporaryDirectory(prefix="rush-bench-") as tmp:
        root = Path(tmp)
        inputs_dir = root / "inputs"
        inputs_dir.mkdir()
        t0 = time.perf_counter()
        photos, clips, logo_path = _generate_inputs(inputs_dir)
        print(f"[SETUP]   6x 1080p foto + 2x 10s 1080p clip + logo generate în {time.perf_counter() - t0:.2f}s")

        # 1. Preprocesare (upload time)
        t_pre = time.perf_counter()
        thumbs_dir = root / "thumbs"
        proxies_dir = root / "proxies"
        for p in photos:
            make_photo_thumb(p, thumbs_dir / f"{p.stem}.jpg", max_dim=1024)
        for c in clips:
            make_video_proxy(c, proxies_dir / f"{c.stem}.mp4")
            meta = get_video_metadata(c)
            assert meta["duration_sec"] >= 9.5
        pre_sec = time.perf_counter() - t_pre
        print(f"[PREPROC] 6 thumbs + 2 proxies 480p + ffprobe: {pre_sec:.2f}s")

        # 2. Randare paralelă (Photo || Video — cum va rula orchestrator.py)
        moment_id = "moment_bench01"
        carousel_dir = root / "rendered" / moment_id / "carousel_v1"
        reel_dst = root / "rendered" / moment_id / "reel_final.mp4"

        carousel_inputs = [CarouselPhoto(path=p, crop_focus="center") for p in photos]
        reel_inputs = [
            ReelSegment(clips[0], 0.0, 4.0),
            ReelSegment(clips[1], 1.0, 5.0),
            ReelSegment(clips[0], 5.0, 9.0),
            ReelSegment(clips[1], 5.0, 9.0),
        ]

        def _do_carousel():
            t = time.perf_counter()
            slides = render_carousel(
                carousel_inputs,
                carousel_dir,
                preset="Stage Contrast",
                logo_path=logo_path,
                watermark_position="bottom-right",
                cover_headline="MAINSTAGE ON FIRE" if font_path else None,
                font_path=font_path,
            )
            return slides, time.perf_counter() - t

        def _do_reel():
            t = time.perf_counter()
            reel = render_reel(
                reel_inputs,
                reel_dst,
                resolution=resolution,
                landscape_mode="blur",
                logo_path=logo_path,
                lower_third="SUBCARPAȚI · MAINSTAGE" if font_path else None,
                font_path=font_path,
            )
            return reel, time.perf_counter() - t

        t_render = time.perf_counter()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_car = pool.submit(_do_carousel)
            f_reel = pool.submit(_do_reel)
            slides, car_sec = f_car.result()
            reel_path, reel_sec = f_reel.result()
        par_sec = time.perf_counter() - t_render

        # 3. ZIP + contract rendered_package
        t_zip = time.perf_counter()
        zip_path = export_zip(
            moment_id,
            reel_path,
            slides,
            "Moment live randat în RUSH.",
            ["#BeachPlease", "#RUSH"],
            root / "exports",
        )
        zip_sec = time.perf_counter() - t_zip
        total_media_sec = par_sec + zip_sec

        pkg = build_rendered_package(
            moment_id=moment_id,
            processing_time_sec=round(total_media_sec, 2),
            reel_url=f"/storage/rendered/{moment_id}/reel_final.mp4",
            carousel_urls=[f"/storage/rendered/{moment_id}/carousel_v1/{s.name}" for s in slides],
            download_zip_url=f"/storage/exports/{zip_path.name}",
        )

        print(f"[PHOTO]   render_carousel (6 slide-uri 4:5): {car_sec:.2f}s")
        print(f"[VIDEO]   render_reel (16s {args.res}, blur): {reel_sec:.2f}s")
        print(f"[PARALEL] wall-clock (Foto || Video):        {par_sec:.2f}s")
        print(f"[ZIP]     export_zip ({zip_path.stat().st_size / 1024:.0f} KB):          {zip_sec:.2f}s")
        print(f"[TOTAL]   Media pipeline (par + zip):        {total_media_sec:.2f}s (buget RUSH AI+Media: 20–35s)")
        print(f"[CONTRACT] RenderedPackage OK -> {len(pkg['carousel_urls'])} slides + reel + zip")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
