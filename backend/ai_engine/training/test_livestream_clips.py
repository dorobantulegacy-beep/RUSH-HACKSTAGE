from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_engine import livestream_clips
from ai_engine.livestream_clips import CaptionOption, _Preview, _TimingReview, _select_reviewed


def moment(window_id, kind, **overrides):
    fields = dict(
        window_id=window_id, moment_type=kind, trigger_sec=8, drop_sec=None, start_sec=6,
        end_sec=22, impact=4, crowd="above_average", reason="A visible crowd reaction",
        clean_ending=True, ending_cue="The line resolves before the cut.",
    )
    fields.update(overrides)
    return _TimingReview(**fields)


def test_livestream_ranks_relative_crowd_and_keeps_distinct_nonoverlapping_moments():
    previews = {key: _Preview(key, offset, 28, Path(f"{key}.mp4")) for key, offset in {
        "C1": 100,"C2": 103,"C3": 250,"C4": 400,"C5": 540,"C6": 600,
    }.items()}
    output = _select_reviewed([
        moment("C1", "drop", crowd="much_louder", drop_sec=8),
        moment("C2", "pyro"),
        moment("C3", "drop", drop_sec=8),
        moment("C4", "chant", crowd="music_only"),
        moment("C5", "artist_crowd", clean_ending=False),
        moment("C6", "singalong"),
    ], previews)
    assert [clip.moment_type for clip, _, _, _ in output] == ["drop", "singalong"]
    assert [(start, end) for _, _, start, end in output] == [(105.5, 122), (606, 622)]
    first, preview, start, _ = output[0]
    assert preview.offset + first.drop_sec - start == 2.5


def test_caption_format_enforces_two_uppercase_lines_and_word_limit():
    option = CaptionOption(line_one="Is it loud", line_two="Enough yet?", description="The whole crowd woke up.",
                           hashtags=["#BeachPlease"])
    assert option.on_screen == "IS IT LOUD\nENOUGH YET?"
    assert option.post_description.endswith("#BeachPlease")
    with pytest.raises(ValidationError):
        CaptionOption(line_one="One two three four five", line_two="six seven eight nine",
                      description="The whole crowd woke up.", hashtags=["#BeachPlease"])
    with pytest.raises(ValidationError):
        CaptionOption(line_one="Voices up", line_two="Hands high",
                      description="Thousands of voices join in.", hashtags=["#BeachPlease"])


def test_drop_review_extends_short_proposal_for_exact_phrase_check():
    preview = _Preview("C1", 980, 28, Path("C1.mp4"))
    proposed = moment(
        "C1", "artist_crowd", trigger_sec=11.2, drop_sec=13.8, start_sec=2.5, end_sec=19.5,
    )
    [(aligned, _, start, end)] = _select_reviewed([proposed], {"C1": preview})
    assert aligned.moment_type == "drop"
    assert aligned.trigger_sec == 13.8
    assert (start, end) == (991.3, 1007.3)


def test_exact_boundary_check_places_drop_at_2_5_seconds_and_keeps_phrase_end(monkeypatch, tmp_path):
    preview = _Preview("C1", 980, 28, tmp_path / "source.mp4")
    proposed = moment("C1", "drop", trigger_sec=14, drop_sec=14, start_sec=11.5, end_sec=27.5)
    calls = []

    def encoder(source, destination, **kwargs):
        calls.append((destination.name, kwargs["start_sec"], kwargs["duration_sec"]))

    monkeypatch.setattr(livestream_clips, "encode_proxy", encoder)
    monkeypatch.setattr(livestream_clips, "make_video_part", lambda path: path.name)
    mock_calls = []

    def final_draft(**kwargs):
        mock_calls.append(kwargs)
        return livestream_clips._FinalDraft(
            end_at_local_sec=18.0, drop_at_local_sec=4.5,
            ending_evidence="The vocal phrase ends on the downbeat.",
            event_evidence="The crowd jumps at the drop.", best="hype",
            options=[
                {"style": style, "line_one": f"{style} take", "line_two": "hands up",
                 "description": f"A {style} moment in the pit.", "hashtags": ["#BeachPlease"]}
                for style in ("funny", "emotional", "hype")
            ],
        )

    monkeypatch.setattr(livestream_clips, "generate_structured", final_draft)
    checked, start, end, captions = livestream_clips._confirm_cut_points(
        preview.path, 1853, tmp_path, proposed, preview, 991.5, 1007.5,
        context="Festival", client=object(), model=None,
    )
    assert (start, end) == (991.5, 1007.5)
    assert preview.offset + checked.drop_sec - start == 2.5
    assert checked.ending_cue == "The vocal phrase ends on the downbeat."
    assert calls == [("C1-checked-cut.mp4", 989.5, 21.0)]
    assert len(mock_calls) == 1 and captions.best == "hype"
