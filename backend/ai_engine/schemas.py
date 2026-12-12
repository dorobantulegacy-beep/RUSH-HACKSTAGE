"""Strict Pydantic v2 contracts synchronized 1:1 with frontend/src/types/contracts.ts
and Section 5 (ai_package.json) of the RUSH Technical Plan."""

from __future__ import annotations

import warnings
from typing import Literal
from pydantic import BaseModel, Field, field_validator

warnings.filterwarnings(
    "ignore",
    message='Field name "copy" in "AIPackage" shadows an attribute in parent "BaseModel"',
    category=UserWarning,
)

VisualPresetId = Literal[
    "neon_high_contrast",
    "warm_sunset_film",
    "clean_editorial",
    "monochrome_stage",
]

VISUAL_PRESET_ALIASES: dict[str, VisualPresetId] = {
    "neon_high_contrast": "neon_high_contrast",
    "stage contrast": "neon_high_contrast",
    "warm_sunset_film": "warm_sunset_film",
    "35mm analog": "warm_sunset_film",
    "clean_editorial": "clean_editorial",
    "clean editorial": "clean_editorial",
    "monochrome_stage": "monochrome_stage",
    "noir backstage": "monochrome_stage",
}

VISUAL_PRESET_DISPLAY: dict[VisualPresetId, str] = {
    "neon_high_contrast": "Stage Contrast",
    "warm_sunset_film": "35mm Analog",
    "clean_editorial": "Clean Editorial",
    "monochrome_stage": "Noir Backstage",
}

CropFocus = Literal["center", "top", "left", "right"]

AssetSource = Literal["photographer", "videographer", "livestream"]

WatermarkPosition = Literal[
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
]


class BrandProfileInput(BaseModel):
    festival_id: str
    name: str
    edition: str = "EDIȚIA '26"
    location: str = ""
    primary_color: str = "#E11D48"
    font_family: str = "Space Grotesk"
    visual_preset: VisualPresetId = "neon_high_contrast"
    tone_of_voice: str = (
        "Direct, scurt, autentic de pe scenă. Română naturală, fără clișee."
    )
    mandatory_hashtags: list[str] = Field(default_factory=list)
    watermark_position: WatermarkPosition = "top_right"
    ai_style_notes: str | None = None

    @field_validator("edition", "location", "primary_color", "font_family", "tone_of_voice", mode="before")
    @classmethod
    def _coalesce_none_strings(cls, value: object, info) -> object:
        if value is None:
            return cls.model_fields[info.field_name].default
        return value

    @field_validator("visual_preset", mode="before")
    @classmethod
    def _normalize_visual_preset(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            return "neon_high_contrast"
        return VISUAL_PRESET_ALIASES.get(value.strip().lower(), "neon_high_contrast")

    @field_validator("watermark_position", mode="before")
    @classmethod
    def _normalize_watermark_position(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            return "top_right"
        normalized = value.strip().lower().replace("-", "_")
        if normalized in ("top_left", "top_right", "bottom_left", "bottom_right"):
            return normalized
        return "top_right"


class MediaAssetInput(BaseModel):
    """Descriptor passed by Omul 3 (orchestrator) or CLI into AI modules."""

    file_id: str
    path: str
    source: AssetSource
    media_type: Literal["photo", "video"]
    duration_sec: float | None = None
    width: int | None = None
    height: int | None = None


# --- Modul 1: Brand DNA Vision ---


class BrandStyleAnalysis(BaseModel):
    ai_style_notes: str = Field(
        description=(
            "Rezumat concis (2-3 fraze) în română despre stilul vizual, lumină, "
            "compoziție și ritm extrase din pozele de referință."
        )
    )
    recommended_visual_preset: VisualPresetId = Field(
        description=(
            "Unul din cele 4 preset-uri: neon_high_contrast (Stage Contrast), "
            "warm_sunset_film (35mm Analog), clean_editorial (Clean Editorial), "
            "monochrome_stage (Noir Backstage)."
        )
    )
    tone_rules: list[str] = Field(
        min_length=2,
        max_length=5,
        description="3-4 reguli concrete de ton editorial și compoziție pentru acest festival.",
    )
    suggested_cover_style: str = Field(
        description="Recomandare scurtă pentru titlul coperții (2-4 cuvinte, CAPS, poziție)."
    )
    color_mood: str = Field(
        description="Descriere scurtă a paletei dominante de lumină și culoare."
    )


# --- Modul 2: Photo Culling ---


class SelectedPhoto(BaseModel):
    file_id: str
    order: int = Field(ge=1)
    score: int = Field(ge=0, le=100)
    role: str = Field(
        description="Rolul narativ în carusel: cover, artist, crowd, detail, final"
    )
    crop_focus: CropFocus = Field(
        default="center",
        description="Zona cheie pentru crop 4:5 (top pentru a nu tăia capul artistului).",
    )
    reason: str = Field(
        description="Motiv scurt și clar în română (ex: Lumină puternică pe artist, public vizibil)."
    )


class RejectedPhoto(BaseModel):
    file_id: str
    score: int = Field(ge=0, le=100)
    reason: str = Field(
        description="Motiv concret de respingere în română (ex: Motion blur pronunțat, Duplicat, Spate întors)."
    )


class CarouselSelection(BaseModel):
    cover_headline: str = Field(
        description="Titlu scurt de copertă, 2-4 cuvinte, impact puternic, CAPS."
    )
    selected_photos: list[SelectedPhoto]
    rejected_photos: list[RejectedPhoto] = Field(default_factory=list)


# --- Modul 3: Video Highlighter (Reel EDL) ---


class ReelSegment(BaseModel):
    source: AssetSource
    file_id: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    reason: str = Field(
        description="Motiv scurt în română (ex: Drop audio + lumini stroboscopice)."
    )


class ReelEDL(BaseModel):
    target_duration_sec: int = Field(ge=5, le=35, default=17)
    segments: list[ReelSegment]


# --- Modul 4: Copywriter & Regenerate ---


class CopyPackage(BaseModel):
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    variants: list[str] = Field(
        default_factory=list,
        description="2 variante alternative distincte (ex: Hype și Scurtă).",
    )


class RegeneratedCopy(BaseModel):
    cover_headline: str = Field(
        description="Titlu scurt de copertă (2-4 cuvinte CAPS)."
    )
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    variants: list[str] = Field(
        default_factory=list,
        description="2 variante alternative distincte (ex: Hype și Scurtă).",
    )


# --- Contract #2: ai_package.json (Master Output) ---


class AIPackage(BaseModel):
    moment_id: str
    artist_name: str
    stage_name: str
    carousel: CarouselSelection
    reel_edl: ReelEDL
    copy: CopyPackage
