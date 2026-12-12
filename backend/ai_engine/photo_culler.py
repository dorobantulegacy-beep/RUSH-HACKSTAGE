"""Modul 2 — Photo Culling & Narrative Sequencing (photo_culler.py).

Uses a distinct, ranked shortlist of thumbnails (max 1024px) and brand_profile
and in ONE multimodal Gemini call returns:
  - cover_headline (2-4 words CAPS)
  - selected_photos[] (top 5-6 in narrative order: cover -> artist -> crowd -> final)
    with score, crop_focus (center/top/left/right), and reason in Romanian
  - rejected_photos[] with clear rejection reason (motion blur, duplicate, back turned)
"""

from __future__ import annotations

from typing import Any, Sequence

from google import genai

from .burst_prefilter import prefilter_burst
from .client import generate_structured, make_image_part
from .data_artifacts import is_beach_please, load_photo_scorer
from .schemas import BrandProfileInput, CarouselSelection, MediaAssetInput
from .validators import validate_carousel_selection

PHOTO_CULLER_SYSTEM_INSTRUCTION = """Ești un Photo Editor senior pentru echipe media de festivaluri (Instagram / TikTok).
Primești un batch de fotografii brute de la un moment de scenă și profilul de brand al festivalului.
Rolul tău este STRICT de regizor/editor — NU modifici și nu generezi pixeli, ci returnezi JSON strict executat determinist de motorul media.

Reguli obligatorii:
1. Construiește un carusel narativ de 5-6 cadre distincte. Dacă primești mai puțin de 5, folosește doar fotografiile disponibile.
   - Grupează vizual cadrele aproape identice după subiect, unghi și moment, chiar dacă au alt crop sau alte nume. Titlul fișierului servește drept identificator; evaluează conținutul imaginii pentru a decide rolul cadrului.
   - Din fiecare grup păstrează întâi cadrul cel mai clar și mai ușor de decupat la 4:5. Păstrează un singur cadru din fiecare grup vizual. Returnează mai puține slide-uri când grupurile distincte sunt insuficiente.
   - Slide 1 (role="cover"): cel mai puternic cadru — lumină spectaculoasă, artist sau scenă + public, claritate maximă.
   - Slide 2-3 (role="artist"): cadre expresive cu artistul, energie, detalii de scenă.
   - Slide 4-5 (role="crowd" / "detail"): reacția publicului, atmosferă, lasere/pyro.
   - Ultimul slide (role="final"): cadru de închidere memorabil.
2. Pentru fiecare poză selectată, stabilește crop_focus pentru decuparea 4:5 (1080x1350):
   - "top" când artistul sau subiectul principal e în partea superioară (ca să NU îi tăiem capul!).
   - "left" sau "right" dacă subiectul cheie este descentrat stânga/dreapta.
   - "center" pentru cadre echilibrate sau cadre largi de scenă/public.
3. Pune restul pozelor în rejected_photos[] cu un motiv concret în română (ex: "Motion blur pronunțat", "Duplicat aproape identic cu un cadru mai clar", "Spate întors / artist obturat", "Subexpus / fum prea dens").
4. Folosește EXACT valorile file_id primite în prompt — nu inventa și nu modifica niciun file_id.
5. Generează cover_headline scurt (2-4 cuvinte CAPS), adaptat stilului festivalului.
6. Scrie toate motivele (reason) în limba română, scurte (max 12 cuvinte)."""


def cull_photos(
    photos: Sequence[MediaAssetInput],
    brand: BrandProfileInput,
    artist_name: str,
    stage_name: str,
    *,
    max_photos: int = 20,
    client: genai.Client | None = None,
    model: str | None = None,
) -> CarouselSelection:
    """Run local quality, burst deduplication and ranking before Gemini selection."""
    scorer = load_photo_scorer() if is_beach_please(brand.festival_id, brand.name) else None
    candidates, prefiltered_out = prefilter_burst(photos, limit=max_photos, scorer=scorer)
    if not candidates:
        return CarouselSelection(
            cover_headline=f"{stage_name.upper()} LIVE",
            selected_photos=[],
            rejected_photos=prefiltered_out,
        )

    available_ids = [item.asset.file_id for item in candidates]

    style_notes = (
        f"\nNote stil AI extrase anterior: {brand.ai_style_notes}"
        if brand.ai_style_notes
        else ""
    )

    contents: list[Any] = [
        (
            f"Festival: {brand.name} ({brand.edition})\n"
            f"Moment: {artist_name} pe scena {stage_name}\n"
            f"Preset vizual: {brand.visual_preset} | Ton: {brand.tone_of_voice}"
            f"{style_notes}\n"
            f"Număr fotografii în batch: {len(candidates)}\n"
            f"Lista exactă de file_id disponibile: {', '.join(available_ids)}\n\n"
            "Evaluează fiecare fotografie de mai jos și construiește caruselul optim:"
        )
    ]

    for candidate in candidates:
        photo = candidate.asset
        contents.append(f"file_id: {photo.file_id}")
        contents.append(make_image_part(photo.path, max_dim=1024))

    raw_result = generate_structured(
        contents=contents,
        response_schema=CarouselSelection,
        system_instruction=PHOTO_CULLER_SYSTEM_INSTRUCTION,
        temperature=0.2,
        client=client,
        model=model,
    )

    selection = validate_carousel_selection(
        raw_result,
        available_photo_ids=available_ids,
        min_selected=5,
        max_selected=6,
        fallback_headline=f"{stage_name.upper()} ON FIRE",
    )
    selection.rejected_photos.extend(prefiltered_out)
    return selection
