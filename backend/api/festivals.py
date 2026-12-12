"""Rute Festivaluri & Brand DNA (endpoint-urile 1–5 + I1 /join & /unlock)."""
import asyncio
import logging
import re
import sqlite3
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator

from api.auth import (
    check_auth_rate_limit,
    check_join_flood_limit,
    clear_auth_failures,
    client_ip_from_request,
    get_token_member,
    hash_password,
    issue_member_token,
    normalize_team_role,
    record_auth_failure,
    require_festival_access,
    sanitize_festival,
    verify_password,
)
from api.common import (
    brand_profile,
    dump_json,
    has_control_chars,
    load_json,
    require_festival,
    row_to_dict,
    sanitize_error_detail,
    save_upload,
    slugify,
)
from db.connection import db_session, get_db
from paths import STORAGE_DIR, public_url

logger = logging.getLogger("rush.festivals")

router = APIRouter(prefix="/api/festivals", tags=["festivals"])

MAX_LOGO_BYTES = 5 * 1024 * 1024
LOGO_EXTENSIONS = {".png", ".svg", ".jpg", ".jpeg", ".webp"}
COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_UNSAFE_SVG_RE = re.compile(
    rb"(?:<\s*script\b|<\s*foreignobject\b|javascript\s*:|\bon[a-z]+\s*=)",
    re.IGNORECASE,
)
PRIVATE_CHANNELS = (
    ("general", "Discuții generale ale echipei festivalului"),
    ("foto-video", "Coordonare fotografi, videografi și voluntari"),
    ("aprobare-live", "Aprobarea pachetelor în timp real"),
)


def _validate_optional_password(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if has_control_chars(value, allow_newlines=False):
        raise ValueError("Parola conține caractere de control invalide.")
    if not value.strip():
        raise ValueError("Parola nu poate conține doar spații.")
    if len(value) < 4:
        raise ValueError("Parola trebuie să aibă cel puțin 4 caractere.")
    return value


def _clean_hashtags_list(tags: list[str] | None) -> list[str] | None:
    if tags is None:
        return None
    clean: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        tag = tag.strip()
        if not tag:
            continue
        if has_control_chars(tag, allow_newlines=False):
            raise ValueError("Hashtag-ul conține caractere de control invalide.")
        if len(tag) > 100:
            raise ValueError("Hashtag prea lung (maxim 100 caractere).")
        key = tag.lower()
        if key not in seen:
            seen.add(key)
            clean.append(tag)
    return clean


class FestivalCreate(BaseModel):
    festival_id: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    edition: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=160)
    primary_color: str = "#FF3CAC"
    secondary_color: str = "#F4F4F6"
    font_family: str = Field(default="Space Grotesk", min_length=1, max_length=100)
    visual_preset: str = Field(default="Stage Contrast", min_length=1, max_length=64)
    tone_of_voice: str | None = Field(default=None, max_length=500)
    mandatory_hashtags: list[str] = Field(default_factory=list, max_length=30)
    watermark_position: str = Field(default="bottom-right", min_length=1, max_length=32)
    password: str | None = Field(default=None, max_length=128)
    organizer_name: str = Field(default="Organizator", min_length=1, max_length=120)

    @field_validator("name", "organizer_name", "font_family", "visual_preset", "watermark_position")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Câmpul nu poate fi gol.")
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value

    @field_validator("festival_id", "edition", "location")
    @classmethod
    def _opt_single_line(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value

    @field_validator("tone_of_voice")
    @classmethod
    def _opt_multiline(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if has_control_chars(value, allow_newlines=True):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value

    @field_validator("mandatory_hashtags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        return _clean_hashtags_list(value) or []

    @field_validator("primary_color", "secondary_color")
    @classmethod
    def _valid_color(cls, value: str) -> str:
        if not COLOR_RE.match(value):
            raise ValueError("Culoarea trebuie să fie #RGB sau #RRGGBB.")
        return value

    @field_validator("password")
    @classmethod
    def _valid_password(cls, value: str | None) -> str | None:
        return _validate_optional_password(value)


class BrandUpdate(BaseModel):
    primary_color: str | None = None
    secondary_color: str | None = None
    font_family: str | None = Field(default=None, min_length=1, max_length=100)
    visual_preset: str | None = Field(default=None, min_length=1, max_length=64)
    tone_of_voice: str | None = Field(default=None, max_length=500)
    mandatory_hashtags: list[str] | None = Field(default=None, max_length=30)
    watermark_position: str | None = Field(default=None, min_length=1, max_length=32)
    ai_style_notes: str | None = Field(default=None, max_length=2000)
    password: str | None = Field(default=None, max_length=128)

    @field_validator("primary_color", "secondary_color")
    @classmethod
    def _valid_color(cls, value: str | None) -> str | None:
        if value is not None and not COLOR_RE.match(value):
            raise ValueError("Culoarea trebuie să fie #RGB sau #RRGGBB.")
        return value

    @field_validator("font_family", "visual_preset", "watermark_position")
    @classmethod
    def _valid_single_line(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Câmpul nu poate fi gol.")
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value

    @field_validator("tone_of_voice", "ai_style_notes")
    @classmethod
    def _valid_multiline(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if has_control_chars(value, allow_newlines=True):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value

    @field_validator("mandatory_hashtags")
    @classmethod
    def _clean_tags(cls, value: list[str] | None) -> list[str] | None:
        return _clean_hashtags_list(value)

    @field_validator("password")
    @classmethod
    def _valid_password(cls, value: str | None) -> str | None:
        return _validate_optional_password(value)


class FestivalJoinRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=120)
    role: str = Field(default="member", max_length=40)

    @field_validator("display_name", "email", "name")
    @classmethod
    def _clean_optional_identity(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Numele/email-ul conține caractere de control invalide.")
        return value

    @field_validator("role")
    @classmethod
    def _valid_role(cls, value: str) -> str:
        # Validează strict prin allowlist-ul din auth.normalize_team_role.
        normalize_team_role(value)
        return value

    @model_validator(mode="after")
    def _ensure_non_empty_display_name(self):
        # Dacă display_name a fost trimis explicit gol (și lipsesc email/name), respingem cu 422.
        if "display_name" in self.model_fields_set and self.display_name is None and not (self.name or self.email):
            raise ValueError("Numele afișat nu poate fi gol.")
        return self

    def resolved_display_name(self) -> str:
        return self.display_name or self.name or self.email or "Membru"

    def resolved_roles(self) -> tuple[str, str]:
        return normalize_team_role(self.role)


@router.get("")
def list_festivals(db=Depends(get_db)):
    rows = db.execute(
        """
        SELECT f.*,
               (SELECT COUNT(*) FROM feed_posts p WHERE p.festival_id = f.festival_id) AS posts_count,
               (SELECT COUNT(*) FROM assets a WHERE a.festival_id = f.festival_id) AS assets_count
        FROM festivals f
        ORDER BY f.rowid ASC
        """
    ).fetchall()
    return {"festivals": [sanitize_festival(row_to_dict(row)) for row in rows]}


@router.post("", status_code=201)
def create_festival(body: FestivalCreate, db=Depends(get_db)):
    base = slugify(body.festival_id) if body.festival_id else slugify(body.name)
    pw_hash = hash_password(body.password) if body.password else None

    festival_id = base
    suffix = 2
    for _ in range(30):
        while db.execute("SELECT 1 FROM festivals WHERE festival_id = ?", (festival_id,)).fetchone():
            festival_id = f"{base}-{suffix}"
            suffix += 1
        try:
            db.execute(
                """
                INSERT INTO festivals (festival_id, name, edition, location, primary_color, secondary_color,
                                       font_family, visual_preset, tone_of_voice, mandatory_hashtags_json,
                                       watermark_position, password_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    festival_id,
                    body.name,
                    body.edition,
                    body.location,
                    body.primary_color,
                    body.secondary_color,
                    body.font_family,
                    body.visual_preset,
                    body.tone_of_voice,
                    dump_json(body.mandatory_hashtags),
                    body.watermark_position,
                    pw_hash,
                ),
            )
            break
        except sqlite3.IntegrityError:
            festival_id = f"{base}-{suffix}-{uuid.uuid4().hex[:4]}"
            suffix += 1
    else:
        raise HTTPException(status_code=409, detail="Nu am putut aloca un festival_id unic.")

    for name, topic in PRIVATE_CHANNELS:
        channel_id = f"ch_{festival_id}_{slugify(name)}"
        db.execute(
            "INSERT INTO chat_channels (channel_id, scope, festival_id, name, topic) VALUES (?, 'festival', ?, ?, ?)",
            (channel_id, festival_id, f"#{name}", topic),
        )

    auth_payload = (
        issue_member_token(db, festival_id, body.organizer_name, role="organizer")
        if pw_hash
        else None
    )

    festival = sanitize_festival(row_to_dict(require_festival(db, festival_id)))
    response = {
        "festival": festival,
        "brand_profile": brand_profile(db, festival_id),
    }
    if auth_payload is not None:
        response["auth"] = auth_payload
        response["token"] = auth_payload["token"]
    return response


def _handle_join(festival_id: str, body: FestivalJoinRequest, request: Request, db):
    client_ip = client_ip_from_request(request)
    check_join_flood_limit(client_ip)
    festival = require_festival(db, festival_id)
    has_password = bool(festival["password_hash"])
    auth_role, team_role = body.resolved_roles()
    display_name = body.resolved_display_name()

    if has_password:
        check_auth_rate_limit(client_ip, festival_id)
        if not body.password or not verify_password(body.password, festival["password_hash"]):
            record_auth_failure(client_ip, festival_id)
            raise HTTPException(
                status_code=401,
                detail="Parolă incorectă pentru acest festival.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        clear_auth_failures(client_ip, festival_id)

        if auth_role == "organizer":
            existing_org = db.execute(
                "SELECT 1 FROM festival_members WHERE festival_id = ? AND role = 'organizer' LIMIT 1",
                (festival_id,),
            ).fetchone()
            if existing_org is not None:
                caller = get_token_member(db, request)
                if not caller or caller["festival_id"] != festival_id or caller["role"] != "organizer":
                    raise HTTPException(
                        status_code=403,
                        detail="Doar un organizer existent poate acorda rolul 'organizer'.",
                    )

    issued = issue_member_token(db, festival_id, display_name, role=auth_role)
    return {**issued, "unlocked": True, "team_role": team_role, "has_password": has_password}


@router.post("/{festival_id}/join")
def join_festival(
    festival_id: str,
    body: FestivalJoinRequest,
    request: Request,
    db=Depends(get_db),
):
    return _handle_join(festival_id, body, request, db)


@router.post("/{festival_id}/unlock")
def unlock_festival(
    festival_id: str,
    body: FestivalJoinRequest,
    request: Request,
    db=Depends(get_db),
):
    return _handle_join(festival_id, body, request, db)


@router.put("/{festival_id}/brand")
def update_brand(
    festival_id: str,
    body: BrandUpdate,
    request: Request,
    db=Depends(get_db),
):
    caller = require_festival_access(db, festival_id, request, required_role="organizer")
    prev = require_festival(db, festival_id)
    had_password = bool(prev["password_hash"])

    updates: dict = {}
    for field in ("primary_color", "secondary_color", "font_family", "visual_preset", "tone_of_voice",
                  "watermark_position", "ai_style_notes"):
        value = getattr(body, field)
        if value is not None:
            updates[field] = value
    if body.mandatory_hashtags is not None:
        updates["mandatory_hashtags_json"] = dump_json(body.mandatory_hashtags)
    if body.password is not None:
        updates["password_hash"] = hash_password(body.password)

    if updates:
        setters = ", ".join(f"{column} = ?" for column in updates)
        db.execute(
            f"UPDATE festivals SET {setters} WHERE festival_id = ?",
            (*updates.values(), festival_id),
        )

    auth_payload = None
    if body.password is not None:
        if had_password and caller is not None and caller.get("member_id"):
            # Rotirea parolei revocă toate celelalte token-uri active ale festivalului.
            db.execute(
                "DELETE FROM festival_members WHERE festival_id = ? AND member_id != ?",
                (festival_id, caller["member_id"]),
            )
        else:
            # Blocarea unui festival deschis (sau rotirea cu autentificare pe parolă) revocă TOATE
            # token-urile vechi și emite un token nou de organizer.
            db.execute("DELETE FROM festival_members WHERE festival_id = ?", (festival_id,))
            owner_name = caller["display_name"] if caller else "Organizator"
            auth_payload = issue_member_token(db, festival_id, owner_name, role="organizer")

    festival = sanitize_festival(row_to_dict(require_festival(db, festival_id)))
    result = {"festival": festival, "brand_profile": brand_profile(db, festival_id)}
    if auth_payload is not None:
        result["auth"] = auth_payload
        result["token"] = auth_payload["token"]
    return result


def _delete_old_logo(url: str | None) -> None:
    if not url or not url.startswith("/storage/"):
        return
    path = (STORAGE_DIR / url.removeprefix("/storage/")).resolve()
    if STORAGE_DIR.resolve() in path.parents:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Nu am putut șterge logo-ul vechi: %s", path)


@router.post("/{festival_id}/logo")
async def upload_logo(
    festival_id: str,
    request: Request,
    file: UploadFile = File(...),
    db=Depends(get_db),
):
    require_festival_access(db, festival_id, request, required_role="organizer")
    festival = require_festival(db, festival_id)

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in LOGO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Logo acceptat: PNG, SVG, JPG sau WEBP.",
        )

    logos_dir = (STORAGE_DIR / "raw" / "logos").resolve()
    dest = (logos_dir / f"{festival_id}{suffix}").resolve()
    if logos_dir not in dest.parents:
        raise HTTPException(status_code=400, detail="Cale logo invalidă.")
    tmp = dest.with_name(f".{dest.name}.{uuid.uuid4().hex}.tmp")
    try:
        size = await save_upload(file, tmp, MAX_LOGO_BYTES)
        if size == 0:
            raise HTTPException(status_code=422, detail="Fișierul logo este gol.")
        if suffix == ".svg":
            svg_bytes = tmp.read_bytes()
            if _UNSAFE_SVG_RE.search(svg_bytes):
                raise HTTPException(
                    status_code=422,
                    detail="Logo SVG respins: conține scripturi sau handlere active.",
                )
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

    logo_path = public_url(dest)
    old_logo = festival["logo_path"]
    db.execute("UPDATE festivals SET logo_path = ? WHERE festival_id = ?", (logo_path, festival_id))
    if old_logo and old_logo != logo_path:
        _delete_old_logo(old_logo)
    return {"festival_id": festival_id, "logo_path": logo_path, "logo_url": logo_path, "size_bytes": size}


@router.post("/{festival_id}/brand/analyze")
async def analyze_brand(
    festival_id: str,
    request: Request,
    files: list[UploadFile] = File(...),
):
    with db_session() as conn:
        require_festival_access(conn, festival_id, request, required_role="organizer")
        profile = brand_profile(conn, festival_id)

    if not 2 <= len(files) <= 5:
        raise HTTPException(
            status_code=422,
            detail="Trimite 2–5 imagini de referință pentru Brand DNA.",
        )

    allowed = {".jpg", ".jpeg", ".png", ".webp"}
    suffixes = [Path(file.filename or "").suffix.lower() for file in files]
    if any(suffix not in allowed for suffix in suffixes):
        raise HTTPException(
            status_code=415,
            detail="Imagini acceptate: JPG, PNG sau WEBP.",
        )

    try:
        from ai_engine.brand_analyzer import analyze_brand_references
        from ai_engine.schemas import BrandProfileInput
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="ai_engine.brand_analyzer (Omul 2) nu este disponibil.",
        ) from exc

    try:
        brand = BrandProfileInput.model_validate(profile)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=f"Brand profile invalid: {exc}") from exc

    refs_dir = STORAGE_DIR / "raw" / "brand_refs" / festival_id
    paths: list[Path] = []
    try:
        for file, suffix in zip(files, suffixes):
            dest = refs_dir / f"{uuid.uuid4().hex}{suffix}"
            await save_upload(file, dest, 15 * 1024 * 1024)
            paths.append(dest)

        try:
            analysis = await asyncio.to_thread(analyze_brand_references, paths, brand)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Analiza Brand DNA a eșuat pentru festival=%s", festival_id)
            raise HTTPException(
                status_code=503,
                detail=f"Analiza Brand DNA a eșuat: {sanitize_error_detail(exc)}",
            ) from exc
    finally:
        # Referințele nu sunt persistate în DB; nu lăsăm fișiere orfane.
        for path in paths:
            path.unlink(missing_ok=True)

    preset_map = {
        "neon_high_contrast": "Stage Contrast",
        "warm_sunset_film": "35mm Analog",
        "clean_editorial": "Clean Editorial",
        "monochrome_stage": "Noir Backstage",
    }
    visual_preset = preset_map.get(
        analysis.recommended_visual_preset, analysis.recommended_visual_preset
    )
    with db_session() as conn:
        conn.execute(
            "UPDATE festivals SET ai_style_notes = ?, visual_preset = ? WHERE festival_id = ?",
            (analysis.ai_style_notes, visual_preset, festival_id),
        )
    return {
        "festival_id": festival_id,
        "ai_style_notes": analysis.ai_style_notes,
        "recommended_visual_preset": analysis.recommended_visual_preset,
        "visual_preset": visual_preset,
        "tone_rules": analysis.tone_rules,
        "suggested_cover_style": analysis.suggested_cover_style,
        "color_mood": analysis.color_mood,
    }


_BRANDBOOK_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
_KNOWN_BRAND_FONTS = (
    "Bricolage Grotesque",
    "Space Grotesk",
    "Montserrat",
    "Syne",
    "Inter",
    "Bebas Neue",
)
_HEX_TOKEN_RE = re.compile(r"#[0-9a-fA-F]{6}\b")
_TAG_TOKEN_RE = re.compile(r"#[A-Za-z][A-Za-z0-9_]{2,28}")
_UNSAFE_SOCIAL_SCHEME_RE = re.compile(r"^\s*(?:javascript|data|vbscript|file)\s*:", re.IGNORECASE)
_PRESET_UI_TO_DISPLAY = {
    "neon_high_contrast": "Stage Contrast",
    "warm_sunset_film": "35mm Analog",
    "clean_editorial": "Clean Editorial",
    "monochrome_stage": "Noir Backstage",
}
_PRESET_DISPLAY_TO_UI = {
    "stage contrast": "neon_high_contrast",
    "neon_high_contrast": "neon_high_contrast",
    "35mm analog": "warm_sunset_film",
    "warm_sunset_film": "warm_sunset_film",
    "clean editorial": "clean_editorial",
    "clean_editorial": "clean_editorial",
    "noir backstage": "monochrome_stage",
    "monochrome_stage": "monochrome_stage",
}


def _preset_to_ui(raw: str | None) -> str:
    if not raw:
        return "neon_high_contrast"
    return _PRESET_DISPLAY_TO_UI.get(raw.strip().lower(), "neon_high_contrast")


def _watermark_to_ui(raw: str | None) -> str:
    norm = (raw or "bottom_right").strip().lower().replace("-", "_")
    return norm if norm in ("top_left", "top_right", "bottom_left", "bottom_right") else "bottom_right"


def _extract_palette_from_image(path: Path, fallback_primary: str, fallback_secondary: str) -> tuple[list[str], str, str]:
    """Extrage paleta dominantă reală din imagine cu Pillow (fără dependențe externe)."""
    from PIL import Image

    with Image.open(path) as img:
        rgb = img.convert("RGB")
        rgb.thumbnail((160, 160))
        quantized = rgb.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
        raw_palette = quantized.getpalette() or []
        counts = sorted(quantized.getcolors() or [], reverse=True)

    colors: list[tuple[int, int, int]] = []
    for _, idx in counts:
        base = idx * 3
        if base + 2 >= len(raw_palette):
            continue
        r, g, b = raw_palette[base], raw_palette[base + 1], raw_palette[base + 2]
        if all(abs(r - cr) + abs(g - cg) + abs(b - cb) > 45 for cr, cg, cb in colors):
            colors.append((r, g, b))
        if len(colors) >= 6:
            break

    if not colors:
        return [fallback_primary, fallback_secondary, "#0B0B0C", "#F2F1EC"], "neon_high_contrast", "contrast energic de scenă"

    # Alege culoarea cea mai vibrantă (saturație mare, luminozitate medie) ca primary_color.
    def _vibrance(c: tuple[int, int, int]) -> float:
        r, g, b = c
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / 255.0
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        return sat * (1.0 - abs(lum - 0.52))

    ranked = sorted(colors, key=_vibrance, reverse=True)
    hex_palette = [f"#{r:02X}{g:02X}{b:02X}" for r, g, b in ranked[:4]]
    while len(hex_palette) < 4:
        hex_palette.append(fallback_secondary if len(hex_palette) == 1 else "#0B0B0C")

    avg_sat = sum((max(c) - min(c)) / 255.0 for c in colors) / len(colors)
    avg_lum = sum((0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255.0 for c in colors) / len(colors)
    avg_warmth = sum((c[0] - c[2]) / 255.0 for c in colors) / len(colors)

    if avg_sat < 0.14:
        preset, mood = "monochrome_stage", "monocrom dramatic, contrast ridicat"
    elif avg_warmth > 0.18:
        preset, mood = "warm_sunset_film", "tonuri calde cinematografice 35mm"
    elif avg_lum > 0.62:
        preset, mood = "clean_editorial", "editorial curat, luminozitate naturală"
    else:
        preset, mood = "neon_high_contrast", "neon high-contrast de scenă nocturnă"
    return hex_palette, preset, mood


def _extract_from_pdf_bytes(raw: bytes, fallback_primary: str, fallback_secondary: str, fallback_font: str) -> tuple[list[str], str, list[str]]:
    """Extrage în siguranță culori hex, fonturi cunoscute și hashtag-uri din PDF (fără execuție externă)."""
    sample = raw[: 2 * 1024 * 1024].decode("latin-1", errors="ignore")
    hexes: list[str] = []
    seen_hex: set[str] = set()
    for match in _HEX_TOKEN_RE.findall(sample):
        h = match.upper()
        if h not in seen_hex and h not in ("#000000", "#FFFFFF"):
            seen_hex.add(h)
            hexes.append(h)
        if len(hexes) >= 4:
            break
    if not hexes:
        hexes = [fallback_primary, fallback_secondary, "#0B0B0C", "#F2F1EC"]
    while len(hexes) < 4:
        hexes.append(fallback_secondary if len(hexes) == 1 else "#0B0B0C")

    sample_lower = sample.lower()
    detected_font = fallback_font
    for font in _KNOWN_BRAND_FONTS:
        if font.lower() in sample_lower:
            detected_font = font
            break

    tags: list[str] = []
    seen_tags: set[str] = set()
    for tag in _TAG_TOKEN_RE.findall(sample):
        low = tag.lower()
        if low not in seen_tags and not low[1:].isdigit():
            seen_tags.add(low)
            tags.append(tag)
        if len(tags) >= 5:
            break
    return hexes, detected_font, tags


class BrandSocialsRequest(BaseModel):
    instagram: str = Field(default="", max_length=300)
    facebook: str = Field(default="", max_length=300)
    tiktok: str = Field(default="", max_length=300)
    youtube: str = Field(default="", max_length=300)
    website: str = Field(default="", max_length=300)

    @field_validator("instagram", "facebook", "tiktok", "youtube", "website")
    @classmethod
    def _clean_social_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return ""
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Link-ul social conține caractere de control invalide.")
        if _UNSAFE_SOCIAL_SCHEME_RE.match(value):
            raise ValueError("Schemă URL neacceptată.")
        return value


@router.post("/{festival_id}/brand/extract-brandbook")
async def extract_brandbook(
    festival_id: str,
    request: Request,
    file: UploadFile = File(...),
):
    with db_session() as conn:
        require_festival_access(conn, festival_id, request, required_role="organizer")
        profile = brand_profile(conn, festival_id)

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _BRANDBOOK_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Brandbook acceptat: PDF, PNG, JPG sau WEBP.",
        )

    refs_dir = (STORAGE_DIR / "raw" / "brand_refs" / festival_id).resolve()
    dest = (refs_dir / f"brandbook_{uuid.uuid4().hex}{suffix}").resolve()
    if refs_dir not in dest.parents:
        raise HTTPException(status_code=400, detail="Cale brandbook invalidă.")

    primary = profile["primary_color"]
    secondary = profile.get("secondary_color") or "#F4F4F6"
    font_family = profile["font_family"] if profile["font_family"] in _KNOWN_BRAND_FONTS else "Bricolage Grotesque"
    hashtags = list(profile.get("mandatory_hashtags") or [])
    preset_ui = _preset_to_ui(profile.get("visual_preset"))
    color_mood = "contrast energic de scenă"
    tone_rules = [
        "Titluri scurte de copertă (2–4 cuvinte ALL CAPS)",
        "Cadre curate cu public + scenă și lumini de festival",
        "Copy concis, ritm rapid, fără clișee corporate",
    ]
    suggested_cover_style = "ALL CAPS · 2–4 cuvinte cu accent brand"
    ai_style_notes = profile.get("ai_style_notes") or ""

    try:
        size = await save_upload(file, dest, 15 * 1024 * 1024)
        if size == 0:
            raise HTTPException(status_code=422, detail="Fișierul brandbook este gol.")

        if suffix == ".pdf":
            with dest.open("rb") as pdf_fp:
                pdf_head = pdf_fp.read(2 * 1024 * 1024)
            if not pdf_head.lstrip().startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=422,
                    detail="Fișierul PDF brandbook este invalid sau corupt.",
                )
            palette, font_family, pdf_tags = await asyncio.to_thread(
                _extract_from_pdf_bytes, pdf_head, primary, secondary, font_family
            )
            primary, secondary = palette[0], palette[1]
            for tag in pdf_tags:
                if tag.lower() not in {t.lower() for t in hashtags}:
                    hashtags.append(tag)
            ai_style_notes = (
                f"Brandbook PDF ({Path(file.filename or 'brandbook.pdf').name}): "
                f"paletă {', '.join(palette[:3])}, font {font_family}, titluri ALL CAPS scurte."
            )
        else:
            try:
                palette, preset_ui, color_mood = await asyncio.to_thread(
                    _extract_palette_from_image, dest, primary, secondary
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422,
                    detail="Imaginea brandbook este invalidă sau coruptă.",
                ) from exc
            primary, secondary = palette[0], palette[1]
            ai_style_notes = (
                f"Brandbook vizual ({Path(file.filename or 'brandbook.png').name}): "
                f"mood {color_mood}, accent {primary} + {secondary}, titluri 2–4 cuvinte ALL CAPS."
            )
    finally:
        dest.unlink(missing_ok=True)

    tone_of_voice = profile.get("tone_of_voice") or (
        f"Energic, autentic, aliniat cu identitatea {profile['name']}."
    )
    watermark_ui = _watermark_to_ui(profile.get("watermark_position"))
    display_preset = _PRESET_UI_TO_DISPLAY.get(preset_ui, "Stage Contrast")
    safe_name = Path(file.filename or f"brandbook{suffix}").name

    with db_session() as conn:
        conn.execute(
            """
            UPDATE festivals
            SET primary_color = ?, secondary_color = ?, font_family = ?, visual_preset = ?,
                tone_of_voice = ?, mandatory_hashtags_json = ?, ai_style_notes = ?
            WHERE festival_id = ?
            """,
            (
                primary,
                secondary,
                font_family,
                display_preset,
                tone_of_voice,
                dump_json(hashtags[:30]),
                ai_style_notes,
                festival_id,
            ),
        )
        updated_profile = brand_profile(conn, festival_id)

    return {
        "festival_id": festival_id,
        "ai_style_notes": ai_style_notes,
        "recommended_visual_preset": preset_ui,
        "visual_preset": display_preset,
        "tone_rules": tone_rules,
        "suggested_cover_style": suggested_cover_style,
        "color_mood": color_mood,
        "primary_color": primary,
        "secondary_color": secondary,
        "color_palette": palette,
        "font_family": font_family,
        "tone_of_voice": tone_of_voice,
        "mandatory_hashtags": hashtags[:30],
        "watermark_position": watermark_ui,
        "detected_sources": [f"Brandbook ({safe_name})"],
        "brand_profile": updated_profile,
    }


def _extract_handle(raw: str) -> str:
    clean = raw.strip().rstrip("/")
    clean = re.sub(r"^https?://", "", clean, flags=re.IGNORECASE)
    parts = [p for p in clean.split("/") if p]
    if not parts:
        return ""
    candidate = parts[-1].split("?")[0].split("#")[0].lstrip("@")
    return candidate


@router.post("/{festival_id}/brand/extract-socials")
def extract_brand_socials(
    festival_id: str,
    body: BrandSocialsRequest,
    request: Request,
    db=Depends(get_db),
):
    require_festival_access(db, festival_id, request, required_role="organizer")
    profile = brand_profile(db, festival_id)

    detected_sources: list[str] = []
    discovered_tags: list[str] = list(profile.get("mandatory_hashtags") or [])
    seen_tags = {t.lower() for t in discovered_tags}

    def _add_tag(raw_word: str) -> None:
        cleaned = re.sub(r"[^A-Za-z0-9]", "", raw_word)
        if len(cleaned) >= 3:
            tag = f"#{cleaned}"
            if tag.lower() not in seen_tags:
                seen_tags.add(tag.lower())
                discovered_tags.append(tag)

    for platform, raw_val in (
        ("Instagram", body.instagram),
        ("Facebook", body.facebook),
        ("TikTok", body.tiktok),
        ("YouTube", body.youtube),
        ("Website", body.website),
    ):
        if not raw_val:
            continue
        handle = _extract_handle(raw_val)
        if platform == "Website":
            raw_host = re.sub(r"^https?://", "", raw_val, flags=re.IGNORECASE).split("/")[0]
            host = raw_host.split("@")[-1].split("?")[0].split("#")[0]
            detected_sources.append(f"Website ({host})" if host else "Website")
        elif handle:
            detected_sources.append(f"{platform} (@{handle})")
            _add_tag(handle)
        else:
            detected_sources.append(platform)

    if not detected_sources:
        raise HTTPException(
            status_code=422,
            detail="Introdu cel puțin un link/handle social sau website pentru analiză.",
        )

    _add_tag(profile["name"])
    primary = profile["primary_color"]
    secondary = profile.get("secondary_color") or "#F4F4F6"
    font_family = profile["font_family"] if profile["font_family"] in _KNOWN_BRAND_FONTS else "Bricolage Grotesque"
    preset_ui = _preset_to_ui(profile.get("visual_preset"))
    display_preset = _PRESET_UI_TO_DISPLAY.get(preset_ui, "Stage Contrast")
    watermark_ui = _watermark_to_ui(profile.get("watermark_position"))

    has_shortform = bool(body.tiktok or body.instagram)
    tone_of_voice = profile.get("tone_of_voice") or (
        "Direct, punchy, ritm rapid optimizat pentru Reels & TikTok."
        if has_shortform
        else f"Autentic, energic, aliniat cu comunitatea {profile['name']}."
    )
    tone_rules = [
        "Hook vizual în primele 2 secunde (cadru larg public + drop de scenă)",
        "Titluri 2–4 cuvinte ALL CAPS pe coperta caruselului",
        "Hashtag-uri oficiale de festival + call-to-action scurt",
    ]
    ai_style_notes = (
        f"Sincronizat din {', '.join(detected_sources)}: "
        f"ton orientat spre comunitate live, hashtag-uri oficiale {', '.join(discovered_tags[:4])}."
    )
    palette = [primary, secondary, "#0B0B0C", "#F2F1EC"]

    db.execute(
        """
        UPDATE festivals
        SET tone_of_voice = ?, mandatory_hashtags_json = ?, ai_style_notes = ?
        WHERE festival_id = ?
        """,
        (tone_of_voice, dump_json(discovered_tags[:30]), ai_style_notes, festival_id),
    )
    updated_profile = brand_profile(db, festival_id)

    return {
        "festival_id": festival_id,
        "ai_style_notes": ai_style_notes,
        "recommended_visual_preset": preset_ui,
        "visual_preset": display_preset,
        "tone_rules": tone_rules,
        "suggested_cover_style": "ALL CAPS · 2–4 cuvinte cu contrast ridicat",
        "color_mood": "paletă oficială de festival sincronizată din canalele sociale",
        "primary_color": primary,
        "secondary_color": secondary,
        "color_palette": palette,
        "font_family": font_family,
        "tone_of_voice": tone_of_voice,
        "mandatory_hashtags": discovered_tags[:30],
        "watermark_position": watermark_ui,
        "detected_sources": detected_sources,
        "brand_profile": updated_profile,
    }


def _serialize_moment_asset(row) -> dict:
    item = row_to_dict(row)
    orig_name = item.get("original_name")
    if orig_name:
        item["name"] = orig_name
    elif item.get("original_path"):
        item["name"] = Path(item["original_path"]).name
    item["thumb_url"] = item.get("thumb_path")
    item["proxy_url"] = item.get("proxy_path")
    return item


@router.get("/{festival_id}/moments")
def list_festival_moments(
    festival_id: str,
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
    db=Depends(get_db),
):
    require_festival_access(db, festival_id, request)
    rows = db.execute(
        """
        SELECT m.*
        FROM moments m
        WHERE m.festival_id = ?
        ORDER BY m.rowid DESC
        LIMIT ?
        """,
        (festival_id, limit),
    ).fetchall()

    moment_ids = [row["moment_id"] for row in rows]
    assets_by_moment: dict[str, list[dict]] = defaultdict(list)
    if moment_ids:
        placeholders = ",".join("?" for _ in moment_ids)
        asset_rows = db.execute(
            f"""
            SELECT *
            FROM assets
            WHERE festival_id = ? AND moment_id IN ({placeholders})
            ORDER BY rowid ASC
            """,
            [festival_id, *moment_ids],
        ).fetchall()
        for arow in asset_rows:
            assets_by_moment[arow["moment_id"]].append(_serialize_moment_asset(arow))

    moments: list[dict] = []
    for row in rows:
        mid = row["moment_id"]
        m_assets = assets_by_moment.get(mid, [])
        moments.append(
            {
                "moment_id": mid,
                "festival_id": row["festival_id"],
                "artist_name": row["artist_name"],
                "stage_name": row["stage_name"],
                "status": row["status"],
                "processing_time_sec": row["processing_time_sec"],
                "error_message": row["error_message"],
                "error": row["error_message"],
                "created_at": row["created_at"],
                "assets_count": len(m_assets),
                "assets": m_assets,
                "ai_package": load_json(row["ai_package_json"], None),
                "rendered_package": load_json(row["rendered_package_json"], None),
            }
        )

    return {"festival_id": festival_id, "moments": moments}
