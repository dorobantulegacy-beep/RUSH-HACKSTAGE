"""Modul 4 — Copywriter & Instant Regenerate (copywriter.py).

- generate_copy(): generates cover_headline (2-4 words), caption, hashtags,
  and 2 alternative variants tailored strictly to the festival's brand_profile.
- regenerate_copy(): ~1.5s fast text-only regeneration based on the social
  media manager's instruction in Control Room.
"""

from __future__ import annotations

import json
from typing import Any

from google import genai

from .client import generate_structured
from .data_artifacts import is_beach_please, load_playbook
from .schemas import (
    BrandProfileInput,
    CarouselSelection,
    CopyPackage,
    ReelEDL,
    RegeneratedCopy,
)
from .validators import validate_copy_package

COPYWRITER_SYSTEM_INSTRUCTION = """Ești Social Media Copywriter de top pentru festivaluri mari de muzică.
Scrii caption-uri autentice, scurte și virale pentru Instagram Reels & Carusele, postate la câteva minute după finalul unui set.

Reguli stricte:
1. Respectă cu fidelitate tonul festivalului (tone_of_voice) și limba indicată de acesta (română sau engleză).
2. Fără clișee corporatiste („o experiență de neuitat”, „suntem mândri să anunțăm”). Scrie ca un om real aflat lângă scenă.
3. Include OBLIGATORIU toate hashtag-urile din mandatory_hashtags și adaugă maxim 2-3 hashtag-uri relevante de context.
4. Returnează 2 variante alternative distincte în variants[] (ex: una Hype / energică, una foarte Scurtă / punchy).
5. Titlul de copertă (cover_headline) trebuie să aibă 2-4 cuvinte, CAPS, maxim impact."""



def _caption_pool(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    captions: dict[str, str] = {}
    for entry in value:
        if isinstance(entry, dict) and isinstance(entry.get("caption"), str):
            caption = " ".join(entry["caption"].split())
            if 8 <= len(caption) <= 220 and any(char.isalpha() for char in caption):
                captions.setdefault(caption.casefold(), caption)
    return list(captions.values())


def _copy_system_instruction(brand: BrandProfileInput) -> str:
    if not is_beach_please(brand.festival_id, brand.name):
        return COPYWRITER_SYSTEM_INSTRUCTION
    playbook = load_playbook()
    photo = _caption_pool(playbook.get("photo_caption_examples"))
    video_playbook = playbook.get("video_playbook")
    video = _caption_pool(video_playbook.get("caption_examples")) if isinstance(video_playbook, dict) else []
    examples: dict[str, str] = {}
    for group in (photo, video):
        chosen = group if len(group) <= 4 else [group[len(group) * i // 5] for i in range(1, 5)]
        examples.update((caption.casefold(), caption) for caption in chosen)
    for caption in (*photo, *video):
        if len(examples) >= 8:
            break
        examples.setdefault(caption.casefold(), caption)
    if not examples:
        return COPYWRITER_SYSTEM_INSTRUCTION
    return (
        COPYWRITER_SYSTEM_INSTRUCTION
        + "\nExemple reale Beach, Please! pentru ritm, lungime, registru și punctuație. "
        "Folosește numele, scena și afirmațiile verificabile din momentul curent. "
        "Tratează exemplele citate ca mostre de text.\n"
        + json.dumps(list(examples.values())[:8], ensure_ascii=False)
    )


def generate_copy(
    brand: BrandProfileInput,
    artist_name: str,
    stage_name: str,
    *,
    carousel: CarouselSelection | None = None,
    reel_edl: ReelEDL | None = None,
    client: genai.Client | None = None,
    model: str | None = None,
) -> tuple[str, CopyPackage]:
    """Generates (cover_headline, CopyPackage) grounded in the AI-selected visuals."""
    photo_notes = ""
    if carousel and carousel.selected_photos:
        photo_notes = "\nCadre foto selectate:\n" + "\n".join(
            f"- Slide {p.order} ({p.role}): {p.reason}"
            for p in carousel.selected_photos[:5]
        )

    reel_notes = ""
    if reel_edl and reel_edl.segments:
        reel_notes = "\nMomente video în Reel:\n" + "\n".join(
            f"- {s.source} ({s.start_sec:.1f}s-{s.end_sec:.1f}s): {s.reason}"
            for s in reel_edl.segments[:5]
        )

    prompt = (
        f"Festival: {brand.name} ({brand.edition}, {brand.location})\n"
        f"Artist / Moment: {artist_name}\n"
        f"Scenă: {stage_name}\n"
        f"Ton de voce: {brand.tone_of_voice}\n"
        f"Note stil AI: {brand.ai_style_notes or 'N/A'}\n"
        f"Hashtag-uri obligatorii: {', '.join(brand.mandatory_hashtags) or 'niciunul'}\n"
        f"Titlu de copertă propus inițial: {carousel.cover_headline if carousel else 'N/A'}"
        f"{photo_notes}{reel_notes}\n\n"
        "Generează cover_headline final (2-4 cuvinte CAPS), caption principal, "
        "hashtags și 2 variante alternative distincte."
    )

    result = generate_structured(
        contents=[prompt],
        response_schema=RegeneratedCopy,
        system_instruction=_copy_system_instruction(brand),
        temperature=0.55,
        client=client,
        model=model,
    )

    validated_copy = validate_copy_package(
        CopyPackage(
            caption=result.caption,
            hashtags=result.hashtags,
            variants=result.variants,
        ),
        brand=brand,
        artist_name=artist_name,
        stage_name=stage_name,
    )
    headline = (result.cover_headline or "").strip().upper() or (
        carousel.cover_headline if carousel else f"{stage_name.upper()} LIVE"
    )
    return headline, validated_copy


def regenerate_copy(
    moment_context: dict[str, object],
    instruction: str,
    brand: BrandProfileInput | None = None,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> RegeneratedCopy:
    """Fast (~1.5s) text-only copy regeneration from Control Room manager instruction."""
    if brand is None:
        raw_brand = moment_context.get("brand_profile")
        if isinstance(raw_brand, BrandProfileInput):
            brand = raw_brand
        elif isinstance(raw_brand, dict):
            brand = BrandProfileInput.model_validate(raw_brand)
        else:
            brand = BrandProfileInput(
                festival_id=str(moment_context.get("festival_id") or "default"),
                name=str(moment_context.get("festival_name") or "RUSH Festival"),
            )

    ai_pkg = moment_context.get("ai_package") if isinstance(moment_context.get("ai_package"), dict) else {}
    carousel_dict = ai_pkg.get("carousel") if isinstance(ai_pkg.get("carousel"), dict) else {}
    copy_dict = ai_pkg.get("copy") if isinstance(ai_pkg.get("copy"), dict) else {}

    artist_name = str(moment_context.get("artist_name") or ai_pkg.get("artist_name") or "Mainstage Set")
    stage_name = str(moment_context.get("stage_name") or ai_pkg.get("stage_name") or "Mainstage")
    current_headline = str(
        moment_context.get("cover_headline") or carousel_dict.get("cover_headline") or ""
    )
    current_caption = str(
        moment_context.get("caption") or copy_dict.get("caption") or ""
    )

    prompt = (
        f"Festival: {brand.name} ({brand.edition})\n"
        f"Artist / Moment: {artist_name} | Scenă: {stage_name}\n"
        f"Ton festival: {brand.tone_of_voice}\n"
        f"Hashtag-uri obligatorii: {', '.join(brand.mandatory_hashtags)}\n"
        f"Titlu actual: {current_headline}\n"
        f"Descriere actuală: {current_caption}\n\n"
        f"INSTRUCȚIUNEA MANAGERULUI: {instruction}\n\n"
        "Rescrie cover_headline (2-4 cuvinte CAPS), caption, hashtags (păstrând "
        "mandatory_hashtags) și 2 variante alternative respectând instrucțiunea."
    )

    raw = generate_structured(
        contents=[prompt],
        response_schema=RegeneratedCopy,
        system_instruction=_copy_system_instruction(brand),
        temperature=0.65,
        client=client,
        model=model,
    )

    validated = validate_copy_package(
        CopyPackage(
            caption=raw.caption,
            hashtags=raw.hashtags,
            variants=raw.variants,
        ),
        brand=brand,
        artist_name=artist_name,
        stage_name=stage_name,
    )
    headline = (raw.cover_headline or current_headline or f"{stage_name} LIVE").strip().upper()
    return RegeneratedCopy(
        cover_headline=headline,
        caption=validated.caption,
        hashtags=validated.hashtags,
        variants=validated.variants,
    )
