"""Read-only preflight for the RUSH Media Engine runtime."""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Sequence


FONT_NAMES = ("SpaceGrotesk-Bold.ttf", "Montserrat-Bold.ttf")
ENCODERS = ("libx264", "aac", "h264_nvenc", "h264_qsv", "h264_amf")


def run(executable: str, *args: str) -> str:
    result = subprocess.run(
        [executable, *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        check=True,
        shell=False,
    )
    return result.stdout


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="RUSH checkout root")
    root = parser.parse_args(argv).root.resolve()
    errors: list[str] = []

    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    if sys.version_info < (3, 11):
        errors.append("Python 3.11+ required")

    try:
        import PIL
        from PIL import Image, ImageFont

        Image.new("RGB", (1, 1))
        print(f"Pillow: {PIL.__version__}")
    except (ImportError, OSError) as exc:
        errors.append(f"Pillow unavailable: {exc}")
        ImageFont = None

    for tool in ("ffmpeg", "ffprobe"):
        executable = shutil.which(tool)
        if executable is None:
            errors.append(f"{tool} missing from PATH")
            continue
        try:
            version = run(executable, "-version")
            print(f"{tool}: {version.strip().splitlines()[0] if version.strip() else executable}")
            if tool == "ffmpeg":
                listing = run(executable, "-hide_banner", "-encoders")
                available = set(re.findall(r"^\s*[VA][A-Z.]{5}\s+(\S+)", listing, re.MULTILINE))
                print("Encoder candidates (listed): " + ", ".join(sorted(available.intersection(ENCODERS))))
                for encoder in ("libx264", "aac"):
                    if encoder not in available:
                        errors.append(f"FFmpeg is missing the {encoder} encoder")
                scale_help = run(executable, "-hide_banner", "-h", "filter=scale")
                if not re.search(r"^\s*reset_sar\s", scale_help, re.MULTILINE):
                    errors.append("FFmpeg's scale filter lacks reset_sar, required by the Reel renderer")
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or "").strip()[-400:]
            errors.append(f"{tool} exited with code {exc.returncode}: {detail}")
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{tool} probe failed: {exc}")

    for name in FONT_NAMES:
        path = root / "backend" / "assets" / "fonts" / name
        if not path.is_file():
            errors.append(f"Missing demo font: {path}")
        elif ImageFont is not None:
            try:
                ImageFont.truetype(str(path), 24)
                print(f"Font: {name}")
            except OSError as exc:
                errors.append(f"Unreadable font {name}: {exc}")

    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if not errors:
        print("Preflight passed. Real encoding and rendering still require a smoke test.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
