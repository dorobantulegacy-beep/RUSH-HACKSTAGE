"""Rank distinct highlights in one completed livestream and ground their caption choices."""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field, model_validator

from .client import generate_structured, get_gemini_client, make_video_part
from .hype_detector import WINDOW_SEC, encode_proxy, livestream_window_starts
from .media_tools import probe_duration
from .schemas import BrandProfileInput
from .validators import VALID_HASHTAG_RE

MomentType = Literal["singalong", "chant", "drop", "pyro", "crowd_jump", "artist_crowd", "unexpected"]
CrowdLevel = Literal["music_only", "typical", "above_average", "much_louder"]
CaptionStyle = Literal["funny", "emotional", "hype"]
_CROWD_WEIGHT = {"music_only": 0, "typical": 1, "above_average": 3, "much_louder": 5}
_WORD = re.compile(r"[\w]+(?:['’-][\w]+)*")
_CROWD_ESTIMATE = re.compile(
    r"\b(?:dozens|hundreds|thousands|millions) of (?:\w+ ){0,2}"
    r"(?:people|fans|voices|spectators|attendees|hands)\b",
    re.IGNORECASE,
)
_FPS = 30
_MAX_CLIPS = 5
_SCREEN_SECONDS = 22.0
_LOG = logging.getLogger(__name__)

_SCREEN = """You are choosing individual social highlights from an authorized festival livestream.
Each R preview is a typical excerpt from the SAME recording, sampled around its average ambience.
Compare the audible crowd with those references. Give the greatest weight to distinct audience
screams, chants or people singing together. A loud backing track or lead mic is not crowd volume.
Also look for a clear drop, pyro, a visibly jumping crowd, artist-audience interaction, or a surprise.
Each C preview has a local clock starting at zero. Inspect each window independently. Shortlist every
distinct shareable event and each borderline event with above-average audience response. Listen for
brief call-and-response exchanges in the gaps between vocal lines and music. Gauge the crowd during
the response itself. Name the trigger time and describe the audible or visible evidence. Identify a
music drop only when a clear musical transition is audible. For a drop, start 2.5 seconds before it.
Otherwise start shortly before the trigger so the consequence makes sense. Include the audience
reaction and propose an approximate 15–20-second interval. Its end may go up to 28 seconds from local
zero. Final boundaries are checked later. Rating 5 is exceptional, 4 clearly worth sharing, 3
borderline, and 1–2 routine. Do not select the R references or invent an artist, song or quote."""

_REVIEW = """Review each proposed highlight independently using the labeled source windows.
Return a timing and quality assessment for every proposed window. Check the precise trigger and
compare the audience during its response to the reference excerpts from this stream. Short, loud
audience replies during a pause in the music count. Adjust timing inside the same window when it
makes the lead-in or phrase ending cleaner. Mark clean_ending only for an audible complete spoken,
sung or musical phrase and add a short cue based on what you heard. A cut through an ongoing word,
sentence, rap bar, or melodic phrase needs a different end. Identify an audible music drop when
present in the proposed clip. Use it as the trigger, set the start 2.5 seconds earlier, and keep
15–20 seconds from that start. A singalong carries a sung melody. A chant is a rhythmic audience
shout. Give an honest impact rating for each proposed trigger. Loud backing music alone is routine."""

_CAPTIONS = """Write captions about the trigger and response inside the proposed cut. Return three distinct English options
with styles funny, emotional and hype, then choose the best style for this particular moment.
React to one real detail visible or audible in the excerpt. The on-screen text is uppercase, has
two nonempty lines, and is at most eight words total. Write one or two short sentences per post,
with separate hashtags. Funny is playful, emotional captures a shared feeling, and hype conveys
the energy. Make the hook about the verified trigger and reaction. Apply the same factual standard
to the on-screen line, description and hashtags, including jokes. Use playful phrasing about what
is present in the clip. Claims about individual spectators, lost items, injuries, or other unseen
events are forbidden. Use only supplied proper names. Omit quotes, headcounts (including phrases
like "thousands of voices"), blanket claims about every fan, track release claims and actions outside
the clip. Describe the audible ending cue without quoting it."""


@dataclass(frozen=True, slots=True)
class _Preview:
    identifier: str
    offset: float
    duration: float
    path: Path


class _Moment(BaseModel):
    window_id: str
    moment_type: MomentType
    trigger_sec: float = Field(ge=0, le=WINDOW_SEC)
    drop_sec: float | None = Field(default=None, ge=0, le=WINDOW_SEC)
    start_sec: float = Field(ge=0, le=WINDOW_SEC)
    end_sec: float = Field(ge=0, le=WINDOW_SEC)
    impact: int = Field(ge=1, le=5)
    crowd: CrowdLevel
    reason: str


class _Screened(BaseModel):
    moments: list[_Moment] = Field(max_length=8)


class CaptionOption(BaseModel):
    line_one: str
    line_two: str
    description: str
    hashtags: list[str] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_format(self) -> "CaptionOption":
        self.line_one = " ".join(self.line_one.split()).upper()
        self.line_two = " ".join(self.line_two.split()).upper()
        self.description = " ".join(self.description.split())
        lines = (self.line_one, self.line_two)
        if not all(_WORD.search(line) for line in lines) or len(_WORD.findall(" ".join(lines))) > 8:
            raise ValueError("On-screen copy needs two lines and at most eight words.")
        sentences = re.split(r"(?<=[.!?])\s+", self.description)
        if not self.description or len(sentences) > 2 or len(_WORD.findall(self.description)) > 28:
            raise ValueError("The post description needs one or two short sentences.")
        if _CROWD_ESTIMATE.search(" ".join((*lines, self.description))):
            raise ValueError("Describe the audience response without estimating its size.")
        if "#" in self.description or any(not VALID_HASHTAG_RE.fullmatch(tag) for tag in self.hashtags):
            raise ValueError("Provide valid hashtags separately from the description.")
        return self

    @property
    def on_screen(self) -> str:
        return f"{self.line_one}\n{self.line_two}"

    @property
    def post_description(self) -> str:
        return f"{self.description} {' '.join(self.hashtags)}"


class CaptionChoices(BaseModel):
    funny: CaptionOption
    emotional: CaptionOption
    hype: CaptionOption
    best: CaptionStyle

    @model_validator(mode="after")
    def check_distinct(self) -> "CaptionChoices":
        choices = (self.funny, self.emotional, self.hype)
        if len({item.on_screen for item in choices}) != 3 or len({item.description for item in choices}) != 3:
            raise ValueError("Return three distinct caption options.")
        return self


class _TimingReview(_Moment):
    clean_ending: bool
    ending_cue: str


class _Reviewed(BaseModel):
    moments: list[_TimingReview] = Field(max_length=8)


class _StyledCaption(CaptionOption):
    style: CaptionStyle


class _FinalDraft(BaseModel):
    end_at_local_sec: float | None
    drop_at_local_sec: float | None
    ending_evidence: str
    event_evidence: str
    best: CaptionStyle | None
    options: list[_StyledCaption]

    @model_validator(mode="after")
    def check_options(self) -> "_FinalDraft":
        if self.end_at_local_sec is not None:
            self.choices()
        return self

    def choices(self) -> CaptionChoices:
        if self.best is None or len(self.options) != 3 or {
            option.style for option in self.options
        } != {"funny", "emotional", "hype"}:
            raise ValueError("Provide each caption style exactly once for an approved clip.")
        return CaptionChoices(best=self.best, **{option.style: option for option in self.options})


@dataclass(frozen=True, slots=True)
class LivestreamClip:
    start_sec: float
    end_sec: float
    trigger_sec: float
    drop_sec: float | None
    moment_type: MomentType
    reason: str
    crowd: CrowdLevel
    ending_cue: str
    captions: CaptionChoices


def _score(moment: _Moment) -> int:
    return 3 * _CROWD_WEIGHT[moment.crowd] + 2 * moment.impact


def _strong(moment: _Moment) -> bool:
    if moment.crowd == "music_only":
        return moment.impact == 5 and moment.moment_type in {"pyro", "artist_crowd", "unexpected"}
    return moment.impact >= 4 or (
        moment.impact == 3 and _CROWD_WEIGHT[moment.crowd] >= _CROWD_WEIGHT["above_average"]
    )


def _bounds(moment: _Moment, preview: _Preview) -> tuple[float, float] | None:
    if moment.moment_type == "drop" and moment.drop_sec is None:
        return None
    start = moment.drop_sec - 2.5 if moment.drop_sec is not None else moment.start_sec
    if not (
        0 <= start <= moment.trigger_sec - 0.25
        and moment.trigger_sec + 2 <= moment.end_sec <= preview.duration - 0.25
        and (moment.drop_sec is None or moment.drop_sec + 2 <= moment.end_sec)
    ):
        return None
    left = round((preview.offset + start) * _FPS)
    right = round((preview.offset + moment.end_sec) * _FPS)
    if not 15 * _FPS <= right - left <= 20 * _FPS:
        return None
    return left / _FPS, right / _FPS


def _select_reviewed(
    review: Sequence[_TimingReview], previews: dict[str, _Preview],
) -> list[tuple[_TimingReview, _Preview, float, float]]:
    selected: list[tuple[_TimingReview, _Preview, float, float]] = []
    kinds: set[str] = set()
    for moment in sorted(review, key=_score, reverse=True):
        preview = previews.get(moment.window_id)
        if preview is None:
            continue
        if moment.drop_sec is not None:
            drop = moment.drop_sec
            start = drop - 2.5
            latest_end = min(start + 20, preview.duration - 0.25)
            end = moment.end_sec
            if start + 15 <= latest_end and not start + 15 <= end <= latest_end:
                # The exact pass will find a real phrase boundary around the provisional end.
                end = min(start + 16, latest_end)
            kind = "drop" if abs(moment.trigger_sec - drop) > 1 else moment.moment_type
            moment = moment.model_copy(update={
                "trigger_sec": drop, "start_sec": start, "end_sec": end, "moment_type": kind,
            })
        if moment.moment_type in kinds or not _strong(moment):
            continue
        if not moment.clean_ending or not moment.ending_cue.strip() or not moment.reason.strip():
            continue
        times = _bounds(moment, preview)
        if times is None:
            continue
        start, end = times
        if any(start < right and left < end for _, _, left, right in selected):
            continue
        selected.append((moment, preview, start, end))
        kinds.add(moment.moment_type)
        if len(selected) == _MAX_CLIPS:
            break
    return selected


def _as_clip(
    moment: _TimingReview, preview: _Preview, start: float, end: float, captions: CaptionChoices,
) -> LivestreamClip:
    return LivestreamClip(
        start, end, preview.offset + moment.trigger_sec,
        None if moment.drop_sec is None else preview.offset + moment.drop_sec,
        moment.moment_type, moment.reason.strip(), moment.crowd, moment.ending_cue.strip(), captions,
    )


def _prepare_previews(source: Path, duration: float, directory: Path) -> tuple[list[_Preview], list[_Preview]]:
    clock = time.perf_counter()
    starts, reference_starts = livestream_window_starts(source, duration)
    _LOG.info("Audio scan %.1f s", time.perf_counter() - clock)
    clock = time.perf_counter()
    jobs = [
        (f"C{i:02}", start, min(_SCREEN_SECONDS, duration - start), 460_000)
        for i, start in enumerate(starts, 1)
    ] + [
        (f"R{i}", start, 7.0, 340_000)
        for i, start in enumerate(reference_starts, 1)
    ]

    def encode(job: tuple[str, float, float, int]) -> _Preview:
        identifier, start, span, budget = job
        destination = directory / f"{identifier}.mp4"
        encode_proxy(source, destination, start_sec=start, duration_sec=span, max_bytes=budget, fps=12)
        return _Preview(identifier, start, min(span, probe_duration(destination)), destination)

    with ThreadPoolExecutor(max_workers=4) as executor:
        previews = list(executor.map(encode, jobs))
    _LOG.info("Screening previews %.1f s (%d videos)", time.perf_counter() - clock, len(previews))
    return previews[:len(starts)], previews[len(starts):]


def _contents(
    context: str, candidates: list[_Preview], references: list[_Preview], *, screening: bool = False,
) -> list:
    contents = [context]
    for item in [*references, *candidates]:
        part = make_video_part(item.path)
        if screening:
            part.media_resolution = types.PartMediaResolution(level="MEDIA_RESOLUTION_LOW")
        contents.extend((f"{item.identifier}: local times 0–{item.duration:.2f} s.", part))
    return contents


def _confirm_cut_points(
    source: Path, source_duration: float, directory: Path, moment: _TimingReview,
    preview: _Preview, start: float, end: float, *, context: str,
    client: genai.Client, model: str | None,
) -> tuple[_TimingReview, float, float, CaptionChoices] | None:
    # One continuous excerpt contains both the trigger and the audio after the intended cut.
    origin = max(0.0, start - 2)
    span = min(source_duration, end + 3) - origin
    earliest = start + 15 - origin
    latest = min(span - 0.25, start + 20 - origin)
    if latest < earliest:
        return None

    excerpt = directory / f"{preview.identifier}-checked-cut.mp4"
    encode_proxy(source, excerpt, start_sec=origin, duration_sec=span, max_bytes=990_000)
    drop_note = (
        f"Confirm the audible musical drop near {preview.offset + moment.drop_sec - origin:.2f} s."
        if moment.drop_sec is not None
        else "This is a non-drop moment. Leave drop_at_local_sec null."
    )
    draft = generate_structured(
        contents=[
            context,
            f"All times are local to EXCERPT. The intended start is {start-origin:.2f} s and end is "
            f"{end-origin:.2f} s. Listen on both sides of the intended end. Return the nearest "
            f"complete spoken, sung or musical phrase boundary between {earliest:.2f} and {latest:.2f} s. "
            f"Use null for end_at_local_sec when no clear boundary is audible. {drop_note} "
            f"Prior observation to verify: {moment.reason} Describe the actual trigger and response.",
            "EXCERPT with the original audio, lead-in and tail",
            make_video_part(excerpt),
        ],
        response_schema=_FinalDraft, system_instruction=_CAPTIONS,
        temperature=0.15, client=client, model=model,
    )
    if draft.end_at_local_sec is None or not earliest <= draft.end_at_local_sec <= latest:
        return None
    updates = {"ending_cue": draft.ending_evidence.strip(), "reason": draft.event_evidence.strip()}
    if not all(updates.values()):
        return None
    if moment.drop_sec is not None:
        measured = draft.drop_at_local_sec
        if measured is None or not 0 <= measured <= span:
            return None
        drop = origin + measured
        start = drop - 2.5
        updates.update(drop_sec=drop - preview.offset, trigger_sec=drop - preview.offset)

    first = round(start * _FPS)
    last = round((origin + draft.end_at_local_sec) * _FPS)
    checked = moment.model_copy(update=updates)
    if not (
        origin <= first / _FPS < preview.offset + checked.trigger_sec < last / _FPS <= origin + span
        and 15 * _FPS <= last - first <= 20 * _FPS
    ):
        return None
    return checked, first / _FPS, last / _FPS, draft.choices()


def _review_livestream(
    source: Path, context: str, windows: list[_Preview], references: list[_Preview],
    screened: list[_Moment], directory: Path, *, client: genai.Client, model: str | None,
) -> list[LivestreamClip]:
    indexed = {window.identifier: window for window in windows}
    shortlist = {}
    for moment in sorted(screened, key=_score, reverse=True):
        preview = indexed.get(moment.window_id)
        if preview and _strong(moment) and moment.trigger_sec < preview.duration:
            shortlist.setdefault(moment.window_id, moment)
    selected = list(shortlist.values())[:10 - len(references)]
    if not selected:
        return []
    source_duration = probe_duration(source)
    clock = time.perf_counter()

    def extend(moment: _Moment) -> _Preview:
        preview = indexed[moment.window_id]
        length = min(WINDOW_SEC, source_duration - preview.offset)
        path = directory / f"{preview.identifier}-review.mp4"
        encode_proxy(source, path, start_sec=preview.offset, duration_sec=length, max_bytes=920_000)
        return _Preview(preview.identifier, preview.offset, min(length, probe_duration(path)), path)

    with ThreadPoolExecutor(max_workers=min(4, len(selected))) as executor:
        chosen_previews = {item.identifier: item for item in executor.map(extend, selected)}
    def review(batch: list[_Moment]) -> list[_TimingReview]:
        return generate_structured(
            contents=_contents(
                context + "\nProposed local timing for independent review:\n"
                + json.dumps([moment.model_dump() for moment in batch], ensure_ascii=False),
                [chosen_previews[moment.window_id] for moment in batch], references,
            ),
            response_schema=_Reviewed, system_instruction=_REVIEW,
            temperature=0.15, client=client, model=model,
        ).moments

    batches = [selected[index:index + 4] for index in range(0, len(selected), 4)]
    with ThreadPoolExecutor(max_workers=len(batches)) as executor:
        reviewed = [moment for result in executor.map(review, batches) for moment in result]
    ranked = _select_reviewed(reviewed, chosen_previews)
    _LOG.debug("Reviewed moments %s", [moment.model_dump() for moment in reviewed])
    _LOG.info("Candidate review %.1f s (%d qualifying moments)", time.perf_counter() - clock, len(ranked))
    if not ranked:
        return []

    clock = time.perf_counter()

    def caption(item: tuple[_TimingReview, _Preview, float, float]) -> LivestreamClip | None:
        moment, preview, start, end = item
        confirmed = _confirm_cut_points(
            source, source_duration, directory, moment, preview, start, end,
            context=context, client=client, model=model,
        )
        if confirmed is None:
            return None
        moment, start, end, choices = confirmed
        return _as_clip(moment, preview, start, end, choices)

    approved: list[LivestreamClip] = []
    with ThreadPoolExecutor(max_workers=min(3, len(ranked))) as executor:
        for clip in executor.map(caption, ranked):
            if clip is not None and not any(
                clip.start_sec < previous.end_sec and previous.start_sec < clip.end_sec for previous in approved
            ):
                approved.append(clip)
    _LOG.info("Boundary checks and captions %.1f s (%d clips)", time.perf_counter() - clock, len(approved))
    return approved


def find_livestream_clips(
    source: Path, brand: BrandProfileInput, artist: str, stage: str, *,
    client: genai.Client | None = None, model: str | None = None,
) -> list[LivestreamClip]:
    """Screen the full source, review the candidate endings and rank up to five clips."""
    duration = probe_duration(source)
    context = f"Verified context: {brand.name}, artist {artist}, stage {stage}."
    active = client or get_gemini_client()
    with TemporaryDirectory(prefix="rush-live-clips-") as directory:
        work = Path(directory)
        windows, references = _prepare_previews(source, duration, work)
        if not windows:
            return []

        clock = time.perf_counter()
        typical_reference = references[len(references)//2:len(references)//2 + 1]

        def screen(batch: list[_Preview]) -> list[_Moment]:
            return generate_structured(
                contents=_contents(context, batch, typical_reference, screening=True), response_schema=_Screened,
                system_instruction=_SCREEN, temperature=0.15, client=active, model=model,
            ).moments

        batches = [batch for batch in (windows[::2], windows[1::2]) if batch]
        with ThreadPoolExecutor(max_workers=len(batches)) as executor:
            screened = [moment for result in executor.map(screen, batches) for moment in result]
        _LOG.debug("Screened moments %s", [moment.model_dump() for moment in screened])
        _LOG.info("Vertex screening %.1f s (%d candidates)", time.perf_counter() - clock, len(screened))
        return _review_livestream(
            source, context, windows, references, screened, work, client=active, model=model,
        )
