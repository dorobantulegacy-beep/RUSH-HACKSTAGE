"""Modul 1 — Brand DNA Vision (brand_analyzer.py).

Analyzes 2-5 reference images from past festival editions via Gemini Vision
and extracts ai_style_notes, recommended_visual_preset, and tone rules.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from google import genai

from .client import generate_structured, make_image_part
from .schemas import BrandProfileInput, BrandStyleAnalysis

BRAND_SYSTEM_INSTRUCTION = """Ești un Creative Director specializat pe festivaluri de muzică și evenimente live.
Analizezi 2-5 fotografii de referință din edițiile trecute ale unui festival și extragi ADN-ul vizual și editorial.
Reguli stricte:
- Răspunde DOAR cu JSON valid conform schemei cerute.
- Scrie notele și regulile în limba română clară, concretă, directă (fără clișee corporatiste).
- Alege exact unul dintre cele 4 preset-uri vizuale disponibile:
  * "neon_high_contrast" (Stage Contrast — negru adânc, lumini tăioase, energie de mainstage de noapte)
  * "warm_sunset_film" (35mm Analog — tonuri calde de peliculă, atmosferă comunitară / apus)
  * "clean_editorial" (Clean Editorial — culori fidele, claritate de revistă, stadioane / arene)
  * "monochrome_stage" (Noir Backstage — alb-negru dramatic, portrete artist / backstage)
- NU inventa elemente care nu sunt vizibile în imagini."""


def analyze_brand_references(
    image_paths: Sequence[str | Path],
    brand: BrandProfileInput,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> BrandStyleAnalysis:
    """Extracts visual preset, style notes, and tone rules from 2-5 reference photos."""
    paths = [Path(p) for p in image_paths if Path(p).exists()][:5]
    if not paths:
        raise ValueError(
            "Sunt necesare 1-5 imagini de referință valide pentru analiza Brand DNA."
        )

    contents: list[Any] = [
        (
            f"Festival: {brand.name} ({brand.edition}, {brand.location}).\n"
            f"Ton actual configurat: {brand.tone_of_voice}\n"
            f"Culoare principală: {brand.primary_color} | Font: {brand.font_family}\n"
            f"Hashtag-uri obligatorii: {', '.join(brand.mandatory_hashtags) or 'niciunul'}\n\n"
            "Analizează imaginile de referință atașate mai jos și extrage ghidul vizual "
            "și regulile de stil pentru postările viitoare (carusele 4:5 și Reels 9:16)."
        )
    ]

    for idx, img_path in enumerate(paths, start=1):
        contents.append(f"Referință #{idx} ({img_path.name}):")
        contents.append(make_image_part(img_path, max_dim=1024))

    return generate_structured(
        contents=contents,
        response_schema=BrandStyleAnalysis,
        system_instruction=BRAND_SYSTEM_INSTRUCTION,
        temperature=0.3,
        client=client,
        model=model,
    )
