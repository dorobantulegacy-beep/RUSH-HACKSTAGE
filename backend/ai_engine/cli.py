"""Standalone CLI for Omul 2 (Creierul AI) to test Gemini modules on any local folder.

Examples:
  uv run python -m ai_engine.cli --check-key
  uv run python -m ai_engine.cli --folder ../frontend/public/demo --festival beach-please-demo --dry-run
  uv run python -m ai_engine.cli --folder ./test_media --festival beach-please-demo --out ai_package.json
  uv run python -m ai_engine.cli --brand-refs ../frontend/public/demo --festival untold-demo
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .brand_analyzer import analyze_brand_references
from .client import (
    get_fallback_model_name,
    get_gemini_client,
    get_model_name,
    use_vertex_ai,
)
from .pipeline import run_ai_pipeline
from .schemas import (
    AIPackage,
    AssetSource,
    BrandProfileInput,
    CarouselSelection,
    CopyPackage,
    MediaAssetInput,
    ReelEDL,
    ReelSegment,
    SelectedPhoto,
)
from .validators import (
    validate_and_clamp_edl,
    validate_carousel_selection,
    validate_copy_package,
)
from .video_highlighter import probe_video_duration

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}

PRESET_FESTIVALS: dict[str, BrandProfileInput] = {
    "beach-please-demo": BrandProfileInput(
        festival_id="beach-please-demo",
        name="BEACH, PLEASE!",
        edition="COSTINEȘTI '26",
        location="Mainstage — Costinești",
        primary_color="#E11D48",
        visual_preset="neon_high_contrast",
        tone_of_voice=(
            "Direct, scurt, energie brută de mainstage. Română + expresii naturale EN, "
            "maxim 1–2 emoji sau zero. Fără clișee corporatiste."
        ),
        mandatory_hashtags=["#BeachPlease", "#Mainstage", "#Costinesti"],
        watermark_position="top_right",
        ai_style_notes=(
            "Titluri de copertă de 2–4 cuvinte cu CAPS. Contrast puternic pe siluete, "
            "prioritate pe reacția publicului în primele 2 secunde."
        ),
    ),
    "untold-demo": BrandProfileInput(
        festival_id="untold-demo",
        name="UNTOLD",
        edition="CLUJ ARENA '26",
        location="Mainstage — Cluj-Napoca",
        primary_color="#7C3AED",
        visual_preset="clean_editorial",
        tone_of_voice=(
            "Cinematic, epic, atmosferic în engleză. Accent pe scala scenei, lumini, "
            "emoția publicului și momentele de final de set."
        ),
        mandatory_hashtags=["#UNTOLD", "#ClujArena", "#WorldCapitalOfNightAndMagic"],
        watermark_position="bottom_right",
        ai_style_notes=(
            "Cadre largi cu scena iluminată ca slide 1. Tranziții curate pe beat, "
            "copy scurt în engleză cu ton de aftermovie live."
        ),
    ),
    "robotika-fest": BrandProfileInput(
        festival_id="robotika-fest",
        name="ROBOTIKA FEST",
        edition="EDIȚIA '26",
        location="Main Hall — București",
        primary_color="#16A34A",
        visual_preset="warm_sunset_film",
        tone_of_voice=(
            "Autentic, rapid, orientat spre comunitate și backstage. Română curată, "
            "fraze scurte, accent pe oameni, energie și atmosferă reală."
        ),
        mandatory_hashtags=["#RobotiKaFest", "#LiveNow", "#Backstage"],
        watermark_position="top_left",
    ),
}


def discover_assets(folder: Path) -> list[MediaAssetInput]:
    """Scans a local folder and auto-classifies photos, vertical videos, and livestreams."""
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Folderul nu există: {folder}")

    assets: list[MediaAssetInput] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        ext = path.suffix.lower()
        if ext in IMAGE_EXTS:
            assets.append(
                MediaAssetInput(
                    file_id=path.name,
                    path=str(path.resolve()),
                    source="photographer",
                    media_type="photo",
                )
            )
        elif ext in VIDEO_EXTS:
            lower = path.name.lower()
            is_live = (
                "live" in lower
                or "pgm" in lower
                or "stream" in lower
                or path.stat().st_size > 12 * 1024 * 1024
            )
            source: AssetSource = "livestream" if is_live else "videographer"
            assets.append(
                MediaAssetInput(
                    file_id=path.name,
                    path=str(path.resolve()),
                    source=source,
                    media_type="video",
                    duration_sec=probe_video_duration(path),
                )
            )
    return assets


def run_dry_run(
    moment_id: str,
    artist_name: str,
    stage_name: str,
    brand: BrandProfileInput,
    assets: list[MediaAssetInput],
) -> AIPackage:
    """Validates asset discovery & Pydantic contract without calling Gemini API."""
    photos = [a for a in assets if a.media_type == "photo"]
    videos = [a for a in assets if a.media_type == "video"]

    raw_carousel = CarouselSelection(
        cover_headline=f"{stage_name.upper()} ON FIRE",
        selected_photos=[
            SelectedPhoto(
                file_id=p.file_id,
                order=i + 1,
                score=max(70, 96 - i * 4),
                role="cover" if i == 0 else "artist",
                crop_focus="top" if i % 2 == 0 else "center",
                reason="Dry-run: cadru validat local fără apel Gemini",
            )
            for i, p in enumerate(photos[:6])
        ],
        rejected_photos=[],
    )
    carousel = validate_carousel_selection(
        raw_carousel, [p.file_id for p in photos]
    )

    durations = {v.file_id: (v.duration_sec or 15.0) for v in videos}
    sources = {v.file_id: v.source for v in videos}
    raw_edl = ReelEDL(
        target_duration_sec=16,
        segments=[
            ReelSegment(
                source=v.source,
                file_id=v.file_id,
                start_sec=0.0,
                end_sec=min(4.0, durations[v.file_id]),
                reason="Dry-run: segment validat local",
            )
            for v in videos
        ],
    )
    reel_edl = validate_and_clamp_edl(raw_edl, durations, sources)

    copy_pkg = validate_copy_package(
        CopyPackage(
            caption=f"{artist_name} pe {stage_name} la {brand.name}.",
            hashtags=brand.mandatory_hashtags,
            variants=[
                f"Energie maximă pe {stage_name} la {artist_name}!",
                f"{artist_name} × {stage_name}.",
            ],
        ),
        brand=brand,
        artist_name=artist_name,
        stage_name=stage_name,
    )
    return AIPackage(
        moment_id=moment_id,
        artist_name=artist_name,
        stage_name=stage_name,
        carousel=carousel,
        reel_edl=reel_edl,
        copy=copy_pkg,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="RUSH AI Engine CLI (Omul 2) — testare locală Gemini & validare JSON"
    )
    parser.add_argument(
        "--check-key",
        action="store_true",
        help="Testează rapid cheia GEMINI_API_KEY pe modelul Flash curent.",
    )
    parser.add_argument(
        "--folder",
        type=Path,
        help="Folder local cu poze (JPG/PNG) și/sau clipuri proxy 480p (MP4/MOV).",
    )
    parser.add_argument(
        "--brand-refs",
        type=Path,
        help="Folder cu 2-5 imagini de referință pentru testarea Modulului 1 (brand_analyzer).",
    )
    parser.add_argument(
        "--festival",
        choices=list(PRESET_FESTIVALS.keys()),
        default="beach-please-demo",
        help="Profilul de brand folosit pentru test.",
    )
    parser.add_argument("--artist", default="Headliner Mainstage")
    parser.add_argument("--stage", default="Mainstage")
    parser.add_argument("--moment-id", default=None)
    parser.add_argument("--out", type=Path, default=None, help="Salvează JSON-ul în fișier.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validează descoperirea fișierelor și contractul ai_package.json fără a apela API-ul Gemini.",
    )
    args = parser.parse_args(argv)

    if args.check_key:
        client = get_gemini_client()
        mode = "Vertex AI (ADC)" if use_vertex_ai() else "AI Studio (API Key)"
        models = [get_model_name()]
        fb = get_fallback_model_name()
        if fb and fb not in models:
            models.append(fb)
        last_err: Exception | None = None
        for model in models:
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents="Răspunde cu un singur cuvânt: RUSH_OK",
                )
                reply = (resp.text or "").strip()
                if reply != "RUSH_OK":
                    raise ValueError("Modelul a returnat un răspuns diferit de RUSH_OK.")
                print(f"Mode={mode} | Model={model} | Reply={reply}")
                return 0
            except Exception as exc:
                last_err = exc
                print(f"[WARN] Model={model} failed: {exc}", file=sys.stderr)
        raise SystemExit(f"[FAIL] {last_err}")

    brand = PRESET_FESTIVALS[args.festival]

    if args.brand_refs:
        imgs = [
            p
            for p in sorted(args.brand_refs.iterdir())
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS
        ][:5]
        t0 = time.perf_counter()
        analysis = analyze_brand_references(imgs, brand)
        dt = time.perf_counter() - t0
        payload = analysis.model_dump_json(indent=2)
        if args.out:
            args.out.write_text(payload, encoding="utf-8")
            print(f"[OK] Brand analysis saved to {args.out} ({dt:.2f}s)")
        else:
            print(payload)
        return 0

    if not args.folder:
        parser.error("Specifică --folder, --brand-refs sau --check-key.")

    assets = discover_assets(args.folder)
    if not assets:
        print(f"Nu s-au găsit poze sau videoclipuri în {args.folder}", file=sys.stderr)
        return 1

    moment_id = args.moment_id or f"moment_{brand.festival_id}_01"
    t0 = time.perf_counter()

    if args.dry_run:
        pkg = run_dry_run(moment_id, args.artist, args.stage, brand, assets)
    else:
        pkg = run_ai_pipeline(
            moment_id=moment_id,
            artist_name=args.artist,
            stage_name=args.stage,
            brand=brand,
            assets=assets,
        )

    dt = time.perf_counter() - t0
    output_json = json.dumps(pkg.model_dump(), indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(output_json, encoding="utf-8")
        print(
            f"[OK] ai_package.json salvat în {args.out} "
            f"({len(pkg.carousel.selected_photos)} poze, {len(pkg.reel_edl.segments)} segmente, {dt:.2f}s)"
        )
    else:
        print(output_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
