"""Defensive validators for RUSH AI outputs.

Guarantees that FFmpeg (Omul 4) and Pillow NEVER fail due to out-of-bounds
timestamps, hallucinated file_ids, missing mandatory hashtags, or too few photos.
"""

from __future__ import annotations

import re
from typing import Mapping

VALID_HASHTAG_RE = re.compile(r"^#[A-Za-z0-9_ăâîșțĂÂÎȘȚ]{2,32}$")

from .schemas import (
    AssetSource,
    BrandProfileInput,
    CarouselSelection,
    CopyPackage,
    CropFocus,
    ReelEDL,
    ReelSegment,
    RejectedPhoto,
    SelectedPhoto,
)

VALID_CROP_FOCUS: set[str] = {"center", "top", "left", "right"}
NARRATIVE_ROLES = ["cover", "artist", "crowd", "detail", "crowd", "final"]


def validate_carousel_selection(
    selection: CarouselSelection,
    available_photo_ids: list[str],
    *,
    min_selected: int = 4,
    max_selected: int = 6,
    fallback_headline: str = "MAINSTAGE LIVE",
) -> CarouselSelection:
    """Clamps, deduplicates, and guarantees >= min_selected valid photos."""
    if not available_photo_ids:
        return CarouselSelection(
            cover_headline=_sanitize_headline(
                selection.cover_headline, fallback_headline
            ),
            selected_photos=[],
            rejected_photos=[],
        )

    available_set = set(available_photo_ids)
    seen: set[str] = set()
    clean_selected: list[SelectedPhoto] = []

    for photo in selection.selected_photos:
        if photo.file_id not in available_set or photo.file_id in seen:
            continue
        seen.add(photo.file_id)
        crop: CropFocus = (
            photo.crop_focus
            if photo.crop_focus in VALID_CROP_FOCUS
            else "center"
        )
        clean_selected.append(
            SelectedPhoto(
                file_id=photo.file_id,
                order=len(clean_selected) + 1,
                score=max(0, min(100, int(photo.score))),
                role=photo.role.strip() or NARRATIVE_ROLES[min(len(clean_selected), 5)],
                crop_focus=crop,
                reason=photo.reason.strip()
                or "Cadru clar selectat pentru ritmul caruselului",
            )
        )
        if len(clean_selected) >= max_selected:
            break

    # Deduplicate rejected photos & keep only real file_ids not already selected
    clean_rejected: list[RejectedPhoto] = []
    rejected_seen: set[str] = set()
    for rej in selection.rejected_photos:
        if (
            rej.file_id not in available_set
            or rej.file_id in seen
            or rej.file_id in rejected_seen
        ):
            continue
        rejected_seen.add(rej.file_id)
        clean_rejected.append(
            RejectedPhoto(
                file_id=rej.file_id,
                score=max(0, min(100, int(rej.score))),
                reason=rej.reason.strip() or "Selecție secundară",
            )
        )

    # Guarantee minimum 4 selected photos (or all available if fewer than 4 exist)
    target_min = min(min_selected, len(available_photo_ids))

    if len(clean_selected) < target_min:
        # First promote any unmentioned available photos
        unmentioned = [
            fid
            for fid in available_photo_ids
            if fid not in seen and fid not in rejected_seen
        ]
        for fid in unmentioned:
            if len(clean_selected) >= target_min:
                break
            seen.add(fid)
            idx = len(clean_selected)
            clean_selected.append(
                SelectedPhoto(
                    file_id=fid,
                    order=idx + 1,
                    score=74,
                    role=NARRATIVE_ROLES[min(idx, len(NARRATIVE_ROLES) - 1)],
                    crop_focus="center",
                    reason="Inclus automat pentru a completa caruselul minim de 4 cadre",
                )
            )

    if len(clean_selected) < target_min and clean_rejected:
        # Promote highest-scoring rejected photos so carousel always has >= target_min
        clean_rejected.sort(key=lambda r: r.score, reverse=True)
        while len(clean_selected) < target_min and clean_rejected:
            promoted = clean_rejected.pop(0)
            seen.add(promoted.file_id)
            idx = len(clean_selected)
            clean_selected.append(
                SelectedPhoto(
                    file_id=promoted.file_id,
                    order=idx + 1,
                    score=max(promoted.score, 60),
                    role=NARRATIVE_ROLES[min(idx, len(NARRATIVE_ROLES) - 1)],
                    crop_focus="center",
                    reason="Recuperată automat pentru a asigura minim 4 slide-uri",
                )
            )

    # Put any leftover unmentioned photos into rejected_photos so the editor can swap them in Control Room
    for fid in available_photo_ids:
        if fid not in seen and fid not in rejected_seen:
            rejected_seen.add(fid)
            clean_rejected.append(
                RejectedPhoto(
                    file_id=fid,
                    score=55,
                    reason="Cadru de rezervă disponibil pentru swap",
                )
            )

    # Normalize order 1..N and ensure slide 1 has role "cover"
    for idx, item in enumerate(clean_selected):
        item.order = idx + 1
        if idx == 0:
            item.role = "cover"

    return CarouselSelection(
        cover_headline=_sanitize_headline(
            selection.cover_headline, fallback_headline
        ),
        selected_photos=clean_selected,
        rejected_photos=clean_rejected,
    )


def validate_and_clamp_edl(
    reel_edl: ReelEDL,
    video_durations: Mapping[str, float],
    video_sources: Mapping[str, AssetSource] | None = None,
    *,
    min_segments: int = 4,
    max_segments: int = 6,
    min_segment_sec: float = 1.0,
    max_segment_sec: float = 5.0,
    min_total_sec: float = 15.0,
    max_total_sec: float = 20.0,
) -> ReelEDL:
    """Clamps EDL strictly to 4-6 segments totaling 15-20s within [0, real_duration].

    Matches media_engine.reel_renderer._prepare_cuts invariants so FFmpeg never raises.
    """
    valid_videos = {
        fid: float(dur)
        for fid, dur in video_durations.items()
        if dur is not None and float(dur) > 0.2
    }
    if not valid_videos:
        return ReelEDL(target_duration_sec=15, segments=[])

    available_ids = list(valid_videos.keys())
    clamped: list[ReelSegment] = []

    for seg in reel_edl.segments[:max_segments]:
        fid = seg.file_id if seg.file_id in valid_videos else available_ids[0]
        real_dur = valid_videos[fid]

        start = max(0.0, min(float(seg.start_sec), max(0.0, real_dur - 0.5)))
        end = max(0.0, min(float(seg.end_sec), real_dur))

        if end <= start:
            end = min(real_dur, start + min(3.5, real_dur))

        if (end - start) > max_segment_sec:
            end = min(real_dur, start + max_segment_sec)

        if (end - start) < min_segment_sec:
            if real_dur >= min_segment_sec:
                if start + min_segment_sec <= real_dur:
                    end = start + min_segment_sec
                else:
                    start = max(0.0, real_dur - min_segment_sec)
                    end = real_dur
            elif end - start < 0.25:
                continue

        source: AssetSource = (
            video_sources[fid]
            if video_sources and fid in video_sources
            else seg.source
        )
        clamped.append(
            ReelSegment(
                source=source,
                file_id=fid,
                start_sec=round(start, 2),
                end_sec=round(end, 2),
                reason=seg.reason.strip()
                or "Moment dinamic selectat pentru montaj",
            )
        )

    # Defensive fallback: if AI returned empty/invalid segments, synthesize clean cuts
    if not clamped:
        clamped = _build_fallback_segments(
            valid_videos,
            video_sources or {},
            target_cuts=min_segments,
            target_total_sec=17.0,
        )

    # Guarantee at least min_segments (4) cuts
    if len(clamped) < min_segments:
        extra = _build_fallback_segments(
            valid_videos,
            video_sources or {},
            target_cuts=min_segments - len(clamped),
            target_total_sec=max(4.0, 17.0 - _total_duration(clamped)),
            offset=len(clamped),
        )
        clamped.extend(extra)

    clamped = clamped[:max_segments]

    # Ensure total duration is <= max_total_sec (20.0s)
    clamped = _shrink_to_max_total(clamped, max_total_sec, min_segment_sec)

    # Ensure total duration is >= min_total_sec (15.0s) when source clips allow it
    clamped = _grow_to_min_total(
        clamped,
        valid_videos,
        video_sources or {},
        min_total_sec=min_total_sec,
        max_total_sec=max_total_sec,
        max_segments=max_segments,
    )

    # Final safety pass in case growth/rounding nudged above max_total_sec
    clamped = _shrink_to_max_total(clamped, max_total_sec, min_segment_sec=0.5)

    # Final precision rounding & bounds enforcement
    final_segments: list[ReelSegment] = []
    for seg in clamped:
        real_dur = valid_videos[seg.file_id]
        s = max(0.0, min(round(seg.start_sec, 2), round(real_dur, 2)))
        e = max(0.0, min(round(seg.end_sec, 2), round(real_dur, 2)))
        if e <= s:
            s = 0.0
            e = round(min(real_dur, 1.0), 2)
        final_segments.append(
            ReelSegment(
                source=seg.source,
                file_id=seg.file_id,
                start_sec=s,
                end_sec=e,
                reason=seg.reason,
            )
        )

    accumulated = _total_duration(final_segments)
    target_dur = max(5, min(35, round(accumulated)))
    return ReelEDL(target_duration_sec=target_dur, segments=final_segments)


def _total_duration(segments: list[ReelSegment]) -> float:
    return sum(max(0.0, s.end_sec - s.start_sec) for s in segments)


def _shrink_to_max_total(
    segments: list[ReelSegment],
    max_total_sec: float,
    min_segment_sec: float,
) -> list[ReelSegment]:
    total = _total_duration(segments)
    if total <= max_total_sec:
        return segments

    excess = total - max_total_sec
    updated = list(segments)
    # Trim proportionally from segments that have headroom above min_segment_sec
    for _ in range(3):
        if excess <= 1e-6:
            break
        headrooms = [max(0.0, (s.end_sec - s.start_sec) - min_segment_sec) for s in updated]
        total_headroom = sum(headrooms)
        if total_headroom <= 1e-6:
            break
        ratio = min(1.0, excess / total_headroom)
        new_list: list[ReelSegment] = []
        for seg, hr in zip(updated, headrooms):
            cut = round(hr * ratio, 2)
            new_end = round(seg.end_sec - cut, 2)
            if new_end <= seg.start_sec:
                new_end = round(seg.start_sec + min_segment_sec, 2)
            new_list.append(seg.model_copy(update={"end_sec": new_end}))
        updated = new_list
        excess = _total_duration(updated) - max_total_sec

    # Exact trim on the longest segment if rounding left a small overshoot
    while _total_duration(updated) > max_total_sec:
        overshoot = round(_total_duration(updated) - max_total_sec, 2)
        if overshoot <= 0:
            break
        idx = max(range(len(updated)), key=lambda i: updated[i].end_sec - updated[i].start_sec)
        seg = updated[idx]
        cur_len = seg.end_sec - seg.start_sec
        step = min(overshoot, max(0.0, cur_len - 0.5))
        if step <= 0:
            break
        updated[idx] = seg.model_copy(update={"end_sec": round(seg.end_sec - step, 2)})

    return updated


def _grow_to_min_total(
    segments: list[ReelSegment],
    valid_videos: Mapping[str, float],
    video_sources: Mapping[str, AssetSource],
    *,
    min_total_sec: float,
    max_total_sec: float,
    max_segments: int,
) -> list[ReelSegment]:
    updated = list(segments)
    if _total_duration(updated) >= min_total_sec:
        return updated

    # Step 1: Add extra cuts (up to max_segments) if still under min_total_sec
    fids = list(valid_videos.keys())
    while len(updated) < max_segments and _total_duration(updated) < min_total_sec:
        deficit = min_total_sec - _total_duration(updated)
        idx = len(updated)
        fid = fids[idx % len(fids)]
        dur = valid_videos[fid]
        desired = min(max(3.0, deficit), 4.5, dur)
        # Do not overshoot max_total_sec
        remaining_budget = max_total_sec - _total_duration(updated)
        chunk = min(desired, remaining_budget, dur)
        if chunk < 0.5:
            break
        ratio = ((idx % 5) + 0.5) / 6.0
        start = max(0.0, min(dur - chunk, dur * ratio))
        end = min(dur, start + chunk)
        updated.append(
            ReelSegment(
                source=video_sources.get(fid, "videographer"),
                file_id=fid,
                start_sec=round(start, 2),
                end_sec=round(end, 2),
                reason="Segment adăugat automat pentru ritmul de 15–20s",
            )
        )

    # Step 2: Expand existing segments within each source clip's real duration
    if _total_duration(updated) < min_total_sec:
        for i, seg in enumerate(updated):
            deficit = min_total_sec - _total_duration(updated)
            if deficit <= 1e-6:
                break
            dur = valid_videos[seg.file_id]
            cur_len = seg.end_sec - seg.start_sec
            extra_needed = min(deficit, dur - cur_len)
            if extra_needed <= 0:
                continue
            new_end = min(dur, seg.end_sec + extra_needed)
            leftover = extra_needed - (new_end - seg.end_sec)
            new_start = max(0.0, seg.start_sec - leftover)
            updated[i] = seg.model_copy(
                update={"start_sec": round(new_start, 2), "end_sec": round(new_end, 2)}
            )

    return updated


def _build_fallback_segments(
    valid_videos: Mapping[str, float],
    video_sources: Mapping[str, AssetSource],
    *,
    target_cuts: int = 4,
    target_total_sec: float = 17.0,
    offset: int = 0,
) -> list[ReelSegment]:
    """Deterministically slices safe segments across available videos."""
    segments: list[ReelSegment] = []
    fids = list(valid_videos.keys())
    if not fids or target_cuts <= 0:
        return segments

    per_cut = max(2.5, min(4.5, target_total_sec / target_cuts))
    for i in range(target_cuts):
        slot = i + offset
        fid = fids[slot % len(fids)]
        dur = valid_videos[fid]
        chunk = min(per_cut, dur)
        ratio = (slot + 0.5) / (target_cuts + offset + 1)
        start = max(0.0, min(dur - chunk, dur * ratio))
        end = min(dur, start + chunk)
        if end - start < 0.4:
            start, end = 0.0, dur
        source = video_sources.get(fid, "videographer")
        segments.append(
            ReelSegment(
                source=source,
                file_id=fid,
                start_sec=round(start, 2),
                end_sec=round(end, 2),
                reason="Segment generat automat (fallback sigur FFmpeg)",
            )
        )
    return segments


def validate_copy_package(
    copy: CopyPackage,
    brand: BrandProfileInput,
    artist_name: str,
    stage_name: str,
) -> CopyPackage:
    """Guarantees mandatory festival hashtags, non-empty caption, and >=2 variants."""
    caption = (copy.caption or "").strip()
    if not caption:
        caption = (
            f"{artist_name} pe {stage_name} la {brand.name}. "
            "Direct de la scenă în feed."
        )

    # Merge mandatory hashtags first, preserving case-insensitive uniqueness
    # and rejecting malformed / corrupted hashtags
    merged_tags: list[str] = []
    seen_lower: set[str] = set()
    mandatory_lower = {
        (t if t.startswith("#") else f"#{t}").strip().lower()
        for t in brand.mandatory_hashtags
        if t.strip()
    }
    for raw_tag in [*brand.mandatory_hashtags, *copy.hashtags]:
        tag = raw_tag.strip().replace(" ", "")
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = f"#{tag}"
        if tag.lower() not in mandatory_lower and not VALID_HASHTAG_RE.match(tag):
            continue
        if tag.lower() not in seen_lower:
            seen_lower.add(tag.lower())
            merged_tags.append(tag)

    variants = [v.strip() for v in copy.variants if v and v.strip()]
    if len(variants) < 2:
        fallbacks = [
            f"Energie maximă la {artist_name} pe {stage_name}! 🔥",
            f"{artist_name} × {stage_name}. Atât a trebuit.",
        ]
        for fb in fallbacks:
            if len(variants) >= 2:
                break
            if fb not in variants:
                variants.append(fb)

    return CopyPackage(
        caption=caption,
        hashtags=merged_tags[:8],
        variants=variants[:3],
    )


def _sanitize_headline(headline: str, fallback: str) -> str:
    clean = " ".join((headline or "").strip().split())
    if not clean:
        return fallback.upper()
    words = clean.split(" ")
    if len(words) > 5:
        clean = " ".join(words[:4])
    return clean.upper()
