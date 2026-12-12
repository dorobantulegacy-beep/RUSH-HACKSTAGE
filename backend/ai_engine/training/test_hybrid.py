import json
import random
from pathlib import Path

from ai_engine import burst_prefilter, copywriter, video_highlighter
from ai_engine.hype_detector import select_window_starts
from ai_engine.photo_features import PhotoFeatures
from ai_engine.schemas import BrandProfileInput, MediaAssetInput, ReelEDL, ReelSegment, RegeneratedCopy


def test_prefilter_checks_later_frames_and_keeps_sharpest_duplicate(monkeypatch):
    rng = random.Random(12)
    values = {}
    assets = []
    for index in range(32):
        file_id = f"img-{index}"
        hash_value = 0 if index in (0, 30) else rng.getrandbits(64)
        sharpness = 10.0 if index == 30 else 4.0
        shade = 0.99 if index == 31 else 0.0
        exposure = 0.02 if index == 31 else 0.5
        values[file_id] = PhotoFeatures(
            (sharpness, exposure, 0.2, 0.4, 0.25, 0.34, 0.33, 0.33, 0.02, 0.0, shade, 0.0),
            hash_value,
        )
        assets.append(MediaAssetInput(file_id=file_id, path=file_id, source="photographer", media_type="photo"))
    monkeypatch.setattr(burst_prefilter, "inspect_photo", values.__getitem__)
    shortlist, rejected = burst_prefilter.prefilter_burst(assets, limit=20, scorer=None)
    assert len(shortlist) == 20
    assert shortlist[0].asset.file_id == "img-30"
    reasons = {item.file_id: item.reason for item in rejected}
    assert reasons["img-0"] == "Duplicat din rafală"
    assert reasons["img-31"] == "Cadru subexpus"


def test_audio_window_schedule_uses_all_five_slots_around_peaks():
    levels = [-46.0] * 370
    for start in range(14, 370, 59):
        levels[start:start + 5] = [-10.0] * 5
    starts = sorted(select_window_starts(levels, 370.0))
    assert len(starts) == 5
    assert all(b - a >= 58 and b + 28 <= 370 for a, b in zip(starts, starts[1:]))


def test_edl_remaps_one_chosen_window_to_the_original_asset():
    source = MediaAssetInput(file_id="live-hd", path="live.mp4", source="livestream", media_type="video")
    candidates = [
        video_highlighter._VideoCandidate("window-1", source, Path("a.mp4"), 30, 28, True),
        video_highlighter._VideoCandidate("window-2", source, Path("b.mp4"), 247, 28, True),
    ]
    picks = [
        ReelSegment(file_id="window-2", source="livestream", start_sec=2 + 5 * i,
                    end_sec=6 + 5 * i, reason="Drop")
        for i in range(4)
    ]
    discarded = ReelSegment(file_id="window-1", source="livestream", start_sec=1, end_sec=5, reason="Alt moment")
    edl = video_highlighter._source_edl(ReelEDL(target_duration_sec=16, segments=[*picks, discarded]), candidates)
    assert [cut.file_id for cut in edl.segments] == ["live-hd"] * 4
    assert [(cut.start_sec,cut.end_sec) for cut in edl.segments] == [
        (249,253),(254,258),(259,263),(264,268),
    ]


def test_long_video_requests_four_model_cuts_from_one_chosen_window(monkeypatch, tmp_path):
    original = tmp_path / "long.mp4"
    original.touch()
    asset = MediaAssetInput(
        file_id="original", path=str(original), source="livestream", media_type="video", duration_sec=800,
    )
    candidates = [
        video_highlighter._VideoCandidate(f"window-{i}", asset, tmp_path / f"part-{i}.mp4", i * 100, 28, True)
        for i in range(1, 6)
    ]
    monkeypatch.setattr(video_highlighter, "_prepare_candidates", lambda *_: candidates)
    monkeypatch.setattr(video_highlighter, "make_video_part", lambda path, **_: path.name)
    calls = []

    def gemini(**kwargs):
        calls.append(kwargs)
        return video_highlighter._WindowEDL(
            window_id="window-3",
            segments=[
                {"start_sec": start, "end_sec": start + 4, "reason": f"Cadru {index}"}
                for index, start in enumerate((1, 7, 13, 19), 1)
            ],
        )

    monkeypatch.setattr(video_highlighter, "generate_structured", gemini)
    edl = video_highlighter.highlight_videos(
        [asset], BrandProfileInput(festival_id="beach-please", name="Beach, Please!"), "Artist", "Mainstage",
    )
    assert len(calls) == 1 and calls[0]["response_schema"] is video_highlighter._WindowEDL
    assert [(item.file_id, item.start_sec, item.end_sec) for item in edl.segments] == [
        ("original", 301, 305), ("original", 307, 311), ("original", 313, 317), ("original", 319, 323),
    ]
    assert [item.reason for item in edl.segments] == [f"Cadru {index}" for index in range(1, 5)]


def test_few_shot_applies_to_generate_and_regenerate_for_beach_please(monkeypatch):
    instructions = []
    book = copywriter.load_playbook()
    published = {
        row["caption"] for row in [*book["photo_caption_examples"], *book["video_playbook"]["caption_examples"]]
    }
    published = {" ".join(caption.split()) for caption in published}

    def gemini(**kwargs):
        instructions.append(kwargs["system_instruction"])
        return RegeneratedCopy(
            cover_headline="ON STAGE", caption="What a night", hashtags=[], variants=["Set time", "We are here"],
        )

    monkeypatch.setattr(copywriter, "generate_structured", gemini)
    brand = BrandProfileInput(festival_id="beach-please-2026", name="Beach, Please!", mandatory_hashtags=["#BeachPlease"])
    headline, package = copywriter.generate_copy(brand,"Artist","Mainstage")
    changed = copywriter.regenerate_copy({"artist_name": "Artist"}, "Mai scurt", brand=brand)
    copywriter.generate_copy(BrandProfileInput(festival_id="other",name="Other Festival"),"Artist","Mainstage")
    assert headline == "ON STAGE" and changed.hashtags == package.hashtags == ["#BeachPlease"]
    for instruction in instructions[:2]:
        selected = json.loads(instruction.rsplit("\n",1)[1])
        assert len(selected) == 8 and set(selected) <= published
    assert instructions[2] == copywriter.COPYWRITER_SYSTEM_INSTRUCTION
