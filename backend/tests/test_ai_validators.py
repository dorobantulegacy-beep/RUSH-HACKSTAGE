"""Unit tests for RUSH AI Engine schemas, defensive validators, and CLI dry-run."""

from __future__ import annotations

from pathlib import Path
import pytest

from ai_engine.cli import PRESET_FESTIVALS, discover_assets, run_dry_run
from ai_engine.schemas import (
    AIPackage,
    CarouselSelection,
    CopyPackage,
    ReelEDL,
    ReelSegment,
    RejectedPhoto,
    SelectedPhoto,
)
from ai_engine.validators import (
    validate_and_clamp_edl,
    validate_carousel_selection,
    validate_copy_package,
)


def test_edl_clamps_out_of_bounds_and_hallucinated_file_ids() -> None:
    raw = ReelEDL(
        target_duration_sec=20,
        segments=[
            ReelSegment(
                source="livestream",
                file_id="live_01.mp4",
                start_sec=0.0,
                end_sec=999.0,  # Way past real duration
                reason="Drop puternic",
            ),
            ReelSegment(
                source="videographer",
                file_id="hallucinated_clip.mp4",  # Does not exist
                start_sec=10.0,
                end_sec=14.0,
                reason="Close-up artist",
            ),
            ReelSegment(
                source="videographer",
                file_id="vert_01.mp4",
                start_sec=11.0,
                end_sec=11.2,  # Too short
                reason="Final scurt",
            ),
        ],
    )
    durations = {"live_01.mp4": 12.5, "vert_01.mp4": 11.5}
    sources = {"live_01.mp4": "livestream", "vert_01.mp4": "videographer"}

    clamped = validate_and_clamp_edl(raw, durations, sources)

    assert 4 <= len(clamped.segments) <= 6
    total = sum(seg.end_sec - seg.start_sec for seg in clamped.segments)
    assert 15.0 <= total <= 20.0
    for seg in clamped.segments:
        assert seg.file_id in durations
        assert 0.0 <= seg.start_sec < seg.end_sec <= durations[seg.file_id]
        assert seg.source == sources[seg.file_id]


def test_edl_enforces_4_to_6_segments_and_15_to_20s_when_too_long_or_many() -> None:
    raw = ReelEDL(
        target_duration_sec=28,
        segments=[
            ReelSegment(
                source="livestream",
                file_id="live_01.mp4",
                start_sec=float(i * 4),
                end_sec=float(i * 4 + 4.8),
                reason=f"Cut {i + 1}",
            )
            for i in range(8)
        ],
    )
    durations = {"live_01.mp4": 40.0, "vert_01.mp4": 25.0}
    sources = {"live_01.mp4": "livestream", "vert_01.mp4": "videographer"}

    clamped = validate_and_clamp_edl(raw, durations, sources)

    assert 4 <= len(clamped.segments) <= 6
    total = sum(seg.end_sec - seg.start_sec for seg in clamped.segments)
    assert 15.0 <= total <= 20.0
    assert 15 <= clamped.target_duration_sec <= 20


def test_brand_profile_accepts_media_engine_display_presets_and_hyphens() -> None:
    from ai_engine.schemas import BrandProfileInput

    brand = BrandProfileInput(
        festival_id="beach-please",
        name="BEACH, PLEASE!",
        visual_preset="Stage Contrast",
        watermark_position="bottom-right",
        tone_of_voice=None,
    )
    assert brand.visual_preset == "neon_high_contrast"
    assert brand.watermark_position == "bottom_right"
    assert brand.tone_of_voice


def test_edl_synthesizes_safe_fallback_when_ai_returns_empty() -> None:
    raw = ReelEDL(target_duration_sec=15, segments=[])
    durations = {"live_01.mp4": 60.0, "vert_01.mp4": 14.0}
    sources = {"live_01.mp4": "livestream", "vert_01.mp4": "videographer"}

    clamped = validate_and_clamp_edl(raw, durations, sources)

    assert len(clamped.segments) == 4
    for seg in clamped.segments:
        assert 0.0 <= seg.start_sec < seg.end_sec <= durations[seg.file_id]


def test_carousel_guarantees_minimum_4_photos_and_removes_hallucinations() -> None:
    available = [f"foto_{i:02d}.jpg" for i in range(1, 8)]
    raw = CarouselSelection(
        cover_headline="  mainstage on fire tonight extra words  ",
        selected_photos=[
            SelectedPhoto(
                file_id="foto_01.jpg",
                order=3,
                score=96,
                role="artist",
                crop_focus="top",
                reason="Lumină puternică",
            ),
            SelectedPhoto(
                file_id="foto_99_fake.jpg",
                order=2,
                score=99,
                role="cover",
                crop_focus="center",
                reason="Halucinată",
            ),
            SelectedPhoto(
                file_id="foto_01.jpg",  # Duplicate
                order=1,
                score=90,
                role="artist",
                crop_focus="center",
                reason="Duplicat",
            ),
        ],
        rejected_photos=[
            RejectedPhoto(file_id="foto_02.jpg", score=65, reason="Ușor subexpusă"),
            RejectedPhoto(file_id="foto_03.jpg", score=25, reason="Motion blur"),
        ],
    )

    validated = validate_carousel_selection(raw, available, min_selected=4, max_selected=6)

    assert len(validated.selected_photos) >= 4
    assert validated.selected_photos[0].order == 1
    assert validated.selected_photos[0].role == "cover"
    selected_ids = {p.file_id for p in validated.selected_photos}
    rejected_ids = {p.file_id for p in validated.rejected_photos}
    assert selected_ids.isdisjoint(rejected_ids)
    assert selected_ids.union(rejected_ids) == set(available)
    assert validated.cover_headline == "MAINSTAGE ON FIRE TONIGHT"


def test_copy_preserves_mandatory_hashtags_and_variants() -> None:
    brand = PRESET_FESTIVALS["beach-please-demo"]
    raw = CopyPackage(
        caption="Final incredibil pe Mainstage!",
        hashtags=[
            "#beachplease",
            "CustomTag",
            "#Corrupted:tag:with:colons",
            "#WayTooLongHashtagThatShouldBeFilteredOutAutomaticallyByValidator",
        ],
        variants=["Doar o variantă"],
    )
    validated = validate_copy_package(raw, brand, "Travis", "Mainstage")
    tags_lower = {t.lower() for t in validated.hashtags}
    for req in brand.mandatory_hashtags:
        assert req.lower() in tags_lower
    assert "#CustomTag" in validated.hashtags
    assert all(":" not in t for t in validated.hashtags)
    assert len(validated.variants) >= 2


def test_section5_json_contract_roundtrip() -> None:
    sample = {
        "moment_id": "moment_beach-please-demo_01",
        "artist_name": "Headliner Mainstage",
        "stage_name": "Mainstage",
        "carousel": {
            "cover_headline": "MAINSTAGE ON FIRE",
            "selected_photos": [
                {
                    "file_id": "foto_01.jpg",
                    "order": 1,
                    "score": 96,
                    "role": "cover",
                    "crop_focus": "top",
                    "reason": "Lumină puternică pe artist, public vizibil, claritate maximă",
                }
            ],
            "rejected_photos": [
                {
                    "file_id": "foto_04_blur.jpg",
                    "score": 28,
                    "reason": "Motion blur pronunțat",
                }
            ],
        },
        "reel_edl": {
            "target_duration_sec": 17,
            "segments": [
                {
                    "source": "livestream",
                    "file_id": "live_01.mp4",
                    "start_sec": 42.5,
                    "end_sec": 49.0,
                    "reason": "Drop audio + lumini stroboscopice",
                },
                {
                    "source": "videographer",
                    "file_id": "vert_01.mp4",
                    "start_sec": 2.0,
                    "end_sec": 8.5,
                    "reason": "Cadru aproape cu artistul la final",
                },
            ],
        },
        "copy": {
            "caption": "Final de set cum n-am mai văzut pe Mainstage...",
            "hashtags": ["#BeachPlease", "#Mainstage", "#Costinesti"],
            "variants": ["Varianta 1 (Hype)", "Varianta 2 (Scurtă)"],
        },
    }
    pkg = AIPackage.model_validate(sample)
    assert pkg.moment_id == "moment_beach-please-demo_01"
    assert pkg.carousel.selected_photos[0].crop_focus == "top"
    assert len(pkg.reel_edl.segments) == 2


def test_cli_dry_run_on_demo_photos() -> None:
    demo_dir = Path(__file__).resolve().parents[2] / "frontend" / "public" / "demo"
    if not demo_dir.exists():
        pytest.skip("Demo images folder not found")
    assets = discover_assets(demo_dir)
    assert len(assets) >= 3
    pkg = run_dry_run(
        moment_id="moment_demo_01",
        artist_name="Final de set",
        stage_name="Mainstage",
        brand=PRESET_FESTIVALS["beach-please-demo"],
        assets=assets,
    )
    photo_count = sum(1 for a in assets if a.media_type == "photo")
    assert len(pkg.carousel.selected_photos) == min(photo_count, 6)
    assert "#BeachPlease" in pkg.copy.hashtags
