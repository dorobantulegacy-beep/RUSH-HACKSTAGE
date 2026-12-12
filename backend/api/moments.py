"""Rute Momente & Assets (endpoint-urile 6–12 din plan §4)."""
import asyncio
import logging
import math
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, field_validator

from api import orchestrator
from api.auth import require_festival_access
from api.geolocation import (
    extract_media_metadata,
    resolve_asset_location,
    resolve_zone_from_gps,
    resolve_zone_from_label,
)
from api.common import (
    brand_profile,
    dump_json,
    has_control_chars,
    load_json,
    new_id,
    require_festival,
    require_moment,
    row_to_dict,
    sanitize_error_detail,
    save_upload,
)
from api.youtube_ingest import download_youtube_stream, validate_youtube_url
from db.connection import db_session, get_db
from paths import STORAGE_DIR, public_url

logger = logging.getLogger("rush.moments")

router = APIRouter(prefix="/api/moments", tags=["moments"])

MAX_ASSET_BYTES = 200 * 1024 * 1024
MAX_FILES_PER_UPLOAD = 300
MAX_TOTAL_ASSET_BYTES = 1024 * 1024 * 1024
IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif",
    ".arw", ".dng", ".tif", ".tiff", ".bmp",
}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
LIVE_HINTS = ("live", "stream", "obs", "pgm")
CONTENT_TYPE_TO_IMAGE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heic",
    "image/gif": ".gif",
    "image/tiff": ".tiff",
    "image/bmp": ".bmp",
    "image/x-sony-arw": ".arw",
    "image/x-adobe-dng": ".dng",
}
CONTENT_TYPE_TO_VIDEO_EXT = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/x-m4v": ".m4v",
    "video/webm": ".webm",
    "video/x-matroska": ".mkv",
    "video/x-msvideo": ".avi",
}
VALID_CROP_FOCUS = {"center", "top", "left", "right"}


class MomentCreate(BaseModel):
    festival_id: str = Field(min_length=1, max_length=120)
    artist_name: str = Field(min_length=1, max_length=160)
    stage_name: str = Field(min_length=1, max_length=160)

    @field_validator("festival_id", "artist_name", "stage_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Câmpul nu poate fi gol.")
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value


class RegenerateCopyRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=2000)

    @field_validator("instruction")
    @classmethod
    def _instruction_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Instrucțiunea nu poate fi goală.")
        if has_control_chars(value, allow_newlines=True):
            raise ValueError("Instrucțiunea conține caractere de control invalide.")
        return value


class RerenderCarouselRequest(BaseModel):
    selected_photo_ids: list[str] = Field(min_length=4, max_length=6)
    cover_headline: str | None = Field(default=None, max_length=120)
    crop_overrides: dict[str, str] | None = None

    @field_validator("cover_headline")
    @classmethod
    def _clean_headline(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("cover_headline conține caractere de control invalide.")
        return value

    @field_validator("selected_photo_ids")
    @classmethod
    def _unique_non_blank_ids(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value]
        if any(not item or has_control_chars(item, allow_newlines=False) for item in cleaned):
            raise ValueError("file_id nu poate fi gol sau invalid.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("selected_photo_ids nu poate conține duplicate.")
        return cleaned

    @field_validator("crop_overrides")
    @classmethod
    def _valid_crop_overrides(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        if len(value) > 20:
            raise ValueError("crop_overrides acceptă maxim 20 intrări.")
        cleaned: dict[str, str] = {}
        for k, v in value.items():
            key = k.strip()
            crop = v.strip().lower()
            if not key or has_control_chars(key, allow_newlines=False):
                raise ValueError("Cheie invalidă în crop_overrides.")
            if crop not in VALID_CROP_FOCUS:
                raise ValueError(f"crop_focus invalid '{v}' pentru '{key}'.")
            cleaned[key] = crop
        return cleaned


def _classify_and_suffix(filename: str | None, content_type: str | None) -> tuple[str, str]:
    """Auto-clasificare strictă cu allowlist de extensii (blochează Content-Type spoofing)."""
    suffix = Path(filename or "").suffix.lower()
    name = (filename or "").lower()
    mime = (content_type or "").split(";", 1)[0].strip().lower()

    if suffix:
        if suffix in VIDEO_EXTENSIONS:
            media_type = "live" if any(hint in name for hint in LIVE_HINTS) else "video"
            return media_type, suffix
        if suffix in IMAGE_EXTENSIONS:
            return "photo", suffix
        raise HTTPException(
            status_code=415,
            detail=f"Tip de fișier neacceptat: '{filename}'. Acceptăm poze și clipuri video.",
        )

    # Fișier fără extensie (ex: blob de pe telefon): acceptăm strict MIME din allowlist.
    if mime in CONTENT_TYPE_TO_VIDEO_EXT:
        media_type = "live" if any(hint in name for hint in LIVE_HINTS) else "video"
        return media_type, CONTENT_TYPE_TO_VIDEO_EXT[mime]
    if mime in CONTENT_TYPE_TO_IMAGE_EXT:
        return "photo", CONTENT_TYPE_TO_IMAGE_EXT[mime]
    raise HTTPException(
        status_code=415,
        detail=f"Tip de fișier neacceptat: '{filename}'. Acceptăm poze și clipuri video.",
    )


def classify_media(filename: str | None, content_type: str | None) -> str:
    """Auto-clasificare upload: poză / video / livestream."""
    media_type, _ = _classify_and_suffix(filename, content_type)
    return media_type


def _preprocess(media_type: str, src: Path, file_id: str):
    """Apelurile către Omul 4 (semnături din plan). Dacă modulul lipsește, upload-ul continuă."""
    try:
        from media_engine.preprocessor import (  # type: ignore
            get_video_metadata,
            make_photo_thumb,
            make_video_proxy,
        )
    except ImportError:
        return None, None, None, None, None

    try:
        if media_type == "photo":
            thumb = STORAGE_DIR / "thumbs" / f"{file_id}.jpg"
            thumb.parent.mkdir(parents=True, exist_ok=True)
            make_photo_thumb(src, thumb, max_dim=1024)
            return public_url(thumb), None, None, None, None

        meta = get_video_metadata(src) or {}
        duration = meta.get("duration_sec", meta.get("duration"))
        width = meta.get("width")
        height = meta.get("height")
        # Pentru filmări lungi / livestream-uri (>60s sau >18MB), ai_engine.hype_detector
        # analizează direct originalul și extrage ferestre compacte; evităm transcodarea completă la upload.
        is_long_video = (
            (isinstance(duration, (int, float)) and duration > 60.0)
            or src.stat().st_size > 18_000_000
        )
        if is_long_video:
            return None, None, duration, width, height

        proxy = STORAGE_DIR / "proxies" / f"{file_id}.mp4"
        proxy.parent.mkdir(parents=True, exist_ok=True)
        make_video_proxy(src, proxy)
        return None, public_url(proxy), duration, width, height
    except Exception:
        # Curăță fișierele parțiale create de motorul media înainte de eșec.
        if media_type == "photo":
            (STORAGE_DIR / "thumbs" / f"{file_id}.jpg").unlink(missing_ok=True)
        else:
            (STORAGE_DIR / "proxies" / f"{file_id}.mp4").unlink(missing_ok=True)
        logger.exception("Pre-procesarea %s a eșuat; păstrez doar originalul.", src.name)
        return None, None, None, None, None


def _delete_public_file(url: str | None) -> None:
    if not url or not url.startswith("/storage/"):
        return
    path = (STORAGE_DIR / url.removeprefix("/storage/")).resolve()
    if STORAGE_DIR.resolve() in path.parents:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Nu am putut șterge fișierul: %s", path)


@router.post("", status_code=201)
def create_moment(body: MomentCreate, request: Request, db=Depends(get_db)):
    require_festival_access(db, body.festival_id, request)
    moment_id = new_id("moment")
    db.execute(
        "INSERT INTO moments (moment_id, festival_id, artist_name, stage_name) VALUES (?, ?, ?, ?)",
        (moment_id, body.festival_id, body.artist_name, body.stage_name),
    )
    return row_to_dict(require_moment(db, moment_id))


def _clean_opt_meta(value: str | None, field_name: str, max_len: int = 120) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len or has_control_chars(cleaned, allow_newlines=False):
        raise HTTPException(status_code=422, detail=f"Parametrul '{field_name}' este invalid.")
    return cleaned


def _serialize_asset(row) -> dict:
    item = row_to_dict(row)
    orig_name = item.get("original_name")
    if orig_name:
        item["name"] = orig_name
    elif item.get("original_path"):
        item["name"] = Path(item["original_path"]).name
    item["thumb_url"] = item.get("thumb_path")
    item["proxy_url"] = item.get("proxy_path")
    return item


@router.post("/{moment_id}/assets", status_code=201)
async def upload_assets(
    moment_id: str,
    request: Request,
    files: list[UploadFile] = File(...),
    source: str = Form("desktop"),
    contributor_tag: str | None = Form(None),
    creator_name: str | None = Form(None),
    creator_role: str | None = Form(None),
    location_label: str | None = Form(None),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
):
    clean_source = (source or "").strip() or "desktop"
    if len(clean_source) > 64 or has_control_chars(clean_source, allow_newlines=False):
        raise HTTPException(status_code=422, detail="Parametrul 'source' este invalid.")

    clean_contributor = _clean_opt_meta(contributor_tag, "contributor_tag", 120)
    clean_creator_name = _clean_opt_meta(creator_name, "creator_name", 120)
    clean_creator_role = _clean_opt_meta(creator_role, "creator_role", 32)
    if clean_creator_role is not None:
        clean_creator_role = clean_creator_role.lower()
        if clean_creator_role not in ("photographer", "videographer"):
            raise HTTPException(status_code=422, detail="creator_role trebuie să fie 'photographer' sau 'videographer'.")
    clean_location = _clean_opt_meta(location_label, "location_label", 160)
    if latitude is not None and (not math.isfinite(latitude) or not -90.0 <= latitude <= 90.0):
        raise HTTPException(status_code=422, detail="latitude trebuie să fie între -90 și 90.")
    if longitude is not None and (not math.isfinite(longitude) or not -180.0 <= longitude <= 180.0):
        raise HTTPException(status_code=422, detail="longitude trebuie să fie între -180 și 180.")

    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        festival_id = moment["festival_id"]
        require_festival_access(conn, festival_id, request)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Momentul este în procesare; nu poți încărca materiale noi acum.",
            )

    if not files:
        raise HTTPException(status_code=422, detail="Trimite cel puțin un fișier.")
    if len(files) > MAX_FILES_PER_UPLOAD:
        raise HTTPException(
            status_code=422,
            detail=f"Maxim {MAX_FILES_PER_UPLOAD} fișiere per upload.",
        )

    # Validează tot lotul înainte de a scrie ceva pe disc.
    prepared = []
    for file in files:
        media_type, suffix = _classify_and_suffix(file.filename, file.content_type)
        raw_name = Path(file.filename or "").name.strip()
        safe_orig_name = (
            raw_name[:180]
            if raw_name and not has_control_chars(raw_name, allow_newlines=False)
            else None
        )
        prepared.append((file, media_type, suffix, safe_orig_name))

    raw_dir = (STORAGE_DIR / "raw" / festival_id / moment_id).resolve()
    staged_rows: list[tuple] = []
    saved_paths: list[Path] = []
    total_size = 0
    try:
        # Fără tranzacție SQLite deschisă pe durata I/O-ului și a pre-procesării FFmpeg/Pillow.
        saved_items: list[tuple[str, str, Path, int, str | None]] = []
        for file, media_type, suffix, safe_orig_name in prepared:
            file_id = new_id("asset")
            dest = (raw_dir / f"{file_id}{suffix}").resolve()
            if raw_dir not in dest.parents:
                raise HTTPException(status_code=400, detail="Cale fișier invalidă.")

            remaining_batch = MAX_TOTAL_ASSET_BYTES - total_size
            if remaining_batch <= 0:
                raise HTTPException(
                    status_code=413,
                    detail="Lotul de upload depășește limita totală de 1 GB.",
                )
            per_file_cap = min(MAX_ASSET_BYTES, remaining_batch)
            limit_detail = (
                "Lotul de upload depășește limita totală de 1 GB."
                if remaining_batch < MAX_ASSET_BYTES
                else None
            )
            size = await save_upload(file, dest, per_file_cap, limit_detail=limit_detail)
            saved_paths.append(dest)
            if size == 0:
                raise HTTPException(
                    status_code=422,
                    detail=f"Fișierul '{file.filename}' este gol (0 bytes).",
                )
            total_size += size
            saved_items.append((file_id, media_type, dest, size, safe_orig_name))

        # Preprocesare + extracție EXIF/FFprobe GPS în paralel (maxim 4 worker-i simultani)
        sem = asyncio.Semaphore(4)

        async def _run_pre(item: tuple[str, str, Path, int, str | None]):
            fid, mtype, fdest, _, _ = item
            async with sem:
                pre_res = await asyncio.to_thread(_preprocess, mtype, fdest, fid)
                meta_res = await asyncio.to_thread(extract_media_metadata, fdest, mtype)
                return pre_res, meta_res

        preprocessed = await asyncio.gather(*(_run_pre(item) for item in saved_items))

        for (file_id, media_type, dest, size, safe_orig_name), (pre, exif_meta) in zip(
            saved_items, preprocessed
        ):
            thumb_path, proxy_path, duration, width, height = pre
            for url in (thumb_path, proxy_path):
                if url:
                    saved_paths.append(STORAGE_DIR / url.removeprefix("/storage/"))

            loc = resolve_asset_location(
                festival_id,
                exif_meta=exif_meta,
                form_lat=latitude,
                form_lng=longitude,
                form_label=clean_location,
            )

            staged_rows.append(
                (
                    file_id,
                    moment_id,
                    festival_id,
                    clean_source,
                    media_type,
                    public_url(dest),
                    thumb_path,
                    proxy_path,
                    size,
                    duration,
                    width,
                    height,
                    safe_orig_name,
                    clean_contributor,
                    clean_creator_name,
                    clean_creator_role,
                    loc["location_label"],
                    loc["latitude"],
                    loc["longitude"],
                    loc["zone_id"],
                    loc["location_source"],
                    loc["location_confidence"],
                    loc["captured_at"],
                )
            )

        created = []
        with db_session() as conn:
            current = require_moment(conn, moment_id)
            if current["status"] in ("analyzing_ai", "rendering_media"):
                raise HTTPException(
                    status_code=409,
                    detail="Momentul a intrat în procesare în timpul upload-ului.",
                )
            for row_params in staged_rows:
                conn.execute(
                    """
                    INSERT INTO assets (file_id, moment_id, festival_id, source, media_type, original_path,
                                        thumb_path, proxy_path, size_bytes, duration_sec, width, height,
                                        original_name, contributor_tag, creator_name, creator_role,
                                        location_label, latitude, longitude,
                                        zone_id, location_source, location_confidence, captured_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    row_params,
                )
                created.append(
                    _serialize_asset(
                        conn.execute(
                            "SELECT * FROM assets WHERE file_id = ?", (row_params[0],)
                        ).fetchone()
                    )
                )
    except Exception:
        # DB-ul face rollback; ștergem și toate fișierele deja scrise.
        for path in saved_paths:
            path.unlink(missing_ok=True)
        raise

    return {"moment_id": moment_id, "assets": created}


class AssetLocationUpdate(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)
    location_label: str | None = Field(default=None, max_length=160)
    zone_id: str | None = Field(default=None, max_length=64)

    @field_validator("location_label", "zone_id")
    @classmethod
    def _clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if has_control_chars(value, allow_newlines=False):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return value


@router.patch("/{moment_id}/assets/{file_id}/location")
def update_asset_location(
    moment_id: str,
    file_id: str,
    body: AssetLocationUpdate,
    request: Request,
    db=Depends(get_db),
):
    moment = require_moment(db, moment_id)
    festival_id = moment["festival_id"]
    require_festival_access(db, festival_id, request)
    asset = db.execute(
        "SELECT * FROM assets WHERE file_id = ? AND moment_id = ?", (file_id, moment_id)
    ).fetchone()
    if asset is None:
        raise HTTPException(
            status_code=404, detail=f"Fișierul '{file_id}' nu există în acest moment."
        )

    lat = body.latitude
    lng = body.longitude
    zone_id = body.zone_id
    label = body.location_label

    if lat is not None and lng is not None:
        geo = resolve_zone_from_gps(festival_id, lat, lng)
        zone_id = zone_id or geo["zone_id"]
        label = label or geo["location_label"]
        confidence = geo["confidence"]
    elif label or zone_id:
        matched = resolve_zone_from_label(festival_id, label or zone_id)
        if matched:
            zone_id = matched.zone_id
            label = label or matched.label
            lat = matched.lat
            lng = matched.lng
            confidence = 0.85
        else:
            confidence = 0.60
    else:
        raise HTTPException(
            status_code=422,
            detail="Trimite coordonate (latitude/longitude) sau location_label/zone_id.",
        )

    db.execute(
        """
        UPDATE assets
        SET latitude = ?, longitude = ?, zone_id = ?, location_label = ?,
            location_source = 'manual', location_confidence = ?
        WHERE file_id = ? AND moment_id = ?
        """,
        (lat, lng, zone_id, label, confidence, file_id, moment_id),
    )
    updated = db.execute("SELECT * FROM assets WHERE file_id = ?", (file_id,)).fetchone()
    return {"asset": _serialize_asset(updated)}


@router.delete("/{moment_id}/assets/{file_id}")
def delete_asset(moment_id: str, file_id: str, request: Request):
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        require_festival_access(conn, moment["festival_id"], request)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Nu poți șterge materiale în timp ce momentul este în procesare.",
            )
        asset = conn.execute(
            "SELECT * FROM assets WHERE file_id = ? AND moment_id = ?", (file_id, moment_id)
        ).fetchone()
        if asset is None:
            raise HTTPException(
                status_code=404, detail=f"Fișierul '{file_id}' nu există în acest moment."
            )
        urls_to_delete = (asset["original_path"], asset["thumb_path"], asset["proxy_path"])
        conn.execute("DELETE FROM assets WHERE file_id = ?", (file_id,))

    for url in urls_to_delete:
        _delete_public_file(url)
    return {"deleted": file_id, "moment_id": moment_id}


@router.post("/{moment_id}/process", status_code=202)
def process_moment(moment_id: str, background: BackgroundTasks, request: Request = None):
    # Commit explicit înainte de background task: altfel task-ul pornește cât timp
    # tranzacția rutei e încă deschisă și SQLite dă "database is locked".
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        require_festival_access(conn, moment["festival_id"], request)
        cursor = conn.execute(
            """
            UPDATE moments
            SET status = 'analyzing_ai', error_message = NULL
            WHERE moment_id = ?
              AND status NOT IN ('analyzing_ai', 'rendering_media')
            """,
            (moment_id,),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=409, detail="Momentul este deja în procesare.")

    background.add_task(orchestrator.run_moment, moment_id)
    return {"moment_id": moment_id, "status": "analyzing_ai"}


@router.get("/{moment_id}/status")
def moment_status(moment_id: str, request: Request, db=Depends(get_db)):
    moment = require_moment(db, moment_id)
    require_festival_access(db, moment["festival_id"], request)
    assets = db.execute(
        "SELECT * FROM assets WHERE moment_id = ? ORDER BY rowid ASC", (moment_id,)
    ).fetchall()
    rendered_package = load_json(moment["rendered_package_json"], None)
    return {
        **row_to_dict(moment),
        "error": moment["error_message"],
        "ai_package": load_json(moment["ai_package_json"], None),
        "rendered_package": rendered_package,
        "rendered": rendered_package,
        "assets": [_serialize_asset(row) for row in assets],
    }


@router.post("/{moment_id}/regenerate-copy")
async def regenerate_copy(moment_id: str, body: RegenerateCopyRequest, request: Request):
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        require_festival_access(conn, moment["festival_id"], request)
        ai_package = load_json(moment["ai_package_json"], None)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Momentul este în procesare; reîncearcă după finalizare.",
            )
        if not ai_package:
            raise HTTPException(status_code=409, detail="Momentul nu are încă un pachet AI.")
        moment_context = {
            "moment_id": moment_id,
            "festival_id": moment["festival_id"],
            "artist_name": moment["artist_name"],
            "stage_name": moment["stage_name"],
            "brand_profile": brand_profile(conn, moment["festival_id"]),
            "ai_package": ai_package,
        }

    try:
        from ai_engine.copywriter import regenerate_copy as ai_regenerate_copy  # type: ignore
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="ai_engine.copywriter (Omul 2) nu este disponibil.",
        ) from exc

    try:
        result = await asyncio.to_thread(
            ai_regenerate_copy, moment_context, body.instruction
        )
    except Exception as exc:
        logger.exception("regenerate_copy a eșuat pentru moment=%s", moment_id)
        raise HTTPException(status_code=503, detail=sanitize_error_detail(exc)) from exc

    if hasattr(result, "model_dump"):
        data = result.model_dump()
        copy = {
            "caption": data.get("caption", ""),
            "hashtags": data.get("hashtags", []),
            "variants": data.get("variants", []),
        }
        cover_headline = data.get("cover_headline")
    elif isinstance(result, dict):
        copy = {
            "caption": result.get("caption", ""),
            "hashtags": result.get("hashtags", []),
            "variants": result.get("variants", []),
        }
        cover_headline = result.get("cover_headline")
    else:
        copy = {"caption": str(result), "hashtags": [], "variants": []}
        cover_headline = None

    with db_session() as conn:
        latest = require_moment(conn, moment_id)
        if latest["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Momentul a intrat în procesare; reîncearcă după finalizare.",
            )
        merged_ai = load_json(latest["ai_package_json"], None) or ai_package
        merged_ai["copy"] = copy
        if cover_headline:
            if isinstance(merged_ai.get("carousel"), dict):
                merged_ai["carousel"]["cover_headline"] = cover_headline
            else:
                merged_ai["cover_headline"] = cover_headline
        conn.execute(
            "UPDATE moments SET ai_package_json = ? WHERE moment_id = ?",
            (dump_json(merged_ai), moment_id),
        )
    return {
        "moment_id": moment_id,
        "cover_headline": (
            cover_headline
            or (merged_ai.get("carousel") or {}).get("cover_headline")
            or merged_ai.get("cover_headline")
            or ""
        ),
        "caption": copy["caption"],
        "hashtags": copy["hashtags"],
        "variants": copy["variants"],
        "copy": copy,
    }


@router.post("/{moment_id}/rerender-carousel")
async def rerender_carousel(
    moment_id: str,
    body: RerenderCarouselRequest,
    request: Request,
):
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        require_festival_access(conn, moment["festival_id"], request)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Momentul este în procesare; reîncearcă după finalizare.",
            )
        if not moment["rendered_package_json"] or not moment["ai_package_json"]:
            raise HTTPException(
                status_code=409,
                detail="Momentul nu are încă un pachet randat pentru re-randarea caruselului.",
            )

    try:
        rendered = await orchestrator.rerender_moment_carousel(
            moment_id,
            body.selected_photo_ids,
            cover_headline=body.cover_headline,
            crop_overrides=body.crop_overrides,
        )
    except orchestrator.MomentBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return rendered


class ClipStyleRequest(BaseModel):
    style: str = Field(min_length=1, max_length=32)

    @field_validator("style")
    @classmethod
    def _valid_style(cls, value: str) -> str:
        clean = value.strip().lower()
        if clean not in ("hype", "funny", "emotional"):
            raise ValueError("Stilul trebuie să fie 'hype', 'funny' sau 'emotional'.")
        return clean


@router.post("/{moment_id}/livestream-clips")
async def extract_livestream_clips(moment_id: str, request: Request):
    """Extrage până la 5 clipuri virale din livestream cu AI + 3 stiluri de caption (hype/funny/emotional)."""
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        require_festival_access(conn, moment["festival_id"], request)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Momentul este în procesare; reîncearcă după finalizare.",
            )

    try:
        return await orchestrator.extract_moment_livestream_clips(moment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("extract_livestream_clips a eșuat pentru moment=%s", moment_id)
        raise HTTPException(status_code=503, detail=sanitize_error_detail(exc)) from exc


@router.post("/{moment_id}/livestream-clips/{rank}/style")
async def update_livestream_clip_style(
    moment_id: str,
    rank: int,
    body: ClipStyleRequest,
    request: Request,
):
    """Re-randează un singur clip din livestream cu alt stil de caption on-screen."""
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        require_festival_access(conn, moment["festival_id"], request)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Momentul este în procesare; reîncearcă după finalizare.",
            )

    try:
        return await orchestrator.rerender_livestream_clip_style(
            moment_id, rank, body.style
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception(
            "update_livestream_clip_style a eșuat pentru moment=%s rank=%s",
            moment_id,
            rank,
        )
        raise HTTPException(status_code=503, detail=sanitize_error_detail(exc)) from exc


class YoutubeIngestRequest(BaseModel):
    url: str = Field(min_length=10, max_length=500)
    clip_duration_sec: int = Field(default=90, ge=15, le=600)
    start_sec: int | None = Field(default=None, ge=0, le=36000)
    creator_name: str | None = Field(default=None, max_length=120)
    location_label: str | None = Field(default=None, max_length=160)

    @field_validator("url")
    @classmethod
    def _valid_youtube_url(cls, value: str) -> str:
        return validate_youtube_url(value)

    @field_validator("creator_name", "location_label")
    @classmethod
    def _clean_opt_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            return None
        if has_control_chars(clean, allow_newlines=False):
            raise ValueError("Câmpul conține caractere de control invalide.")
        return clean


@router.post("/{moment_id}/youtube-ingest", status_code=201)
async def ingest_youtube_stream(
    moment_id: str,
    body: YoutubeIngestRequest,
    request: Request,
):
    """Importă un livestream YouTube sau un clip YouTube direct ca asset 'livestream' în moment."""
    with db_session() as conn:
        moment = require_moment(conn, moment_id)
        festival_id = moment["festival_id"]
        require_festival_access(conn, festival_id, request)
        if moment["status"] in ("analyzing_ai", "rendering_media"):
            raise HTTPException(
                status_code=409,
                detail="Nu poți importa un stream cât timp momentul este în procesare.",
            )
        stage_fallback = moment["stage_name"]

    file_id = new_id("asset")
    dest = STORAGE_DIR / "raw" / festival_id / moment_id / f"{file_id}.mp4"
    saved_paths: list[Path] = []

    try:
        yt_info = await asyncio.to_thread(
            download_youtube_stream,
            body.url,
            dest,
            clip_duration_sec=body.clip_duration_sec,
            start_sec=body.start_sec,
        )
        saved_paths.append(dest)

        pre_res = await asyncio.to_thread(_preprocess, "video", dest, file_id)
        thumb_path, proxy_path, duration, width, height = pre_res
        for url_path in (thumb_path, proxy_path):
            if url_path:
                saved_paths.append(STORAGE_DIR / url_path.removeprefix("/storage/"))

        safe_title = yt_info["title"]
        safe_orig_name = f"{safe_title}.mp4"
        creator = body.creator_name or yt_info["uploader"] or "YouTube Live"
        loc = resolve_asset_location(
            festival_id,
            exif_meta=None,
            form_lat=None,
            form_lng=None,
            form_label=body.location_label or stage_fallback,
        )

        with db_session() as conn:
            current = require_moment(conn, moment_id)
            if current["status"] in ("analyzing_ai", "rendering_media"):
                raise HTTPException(
                    status_code=409,
                    detail="Momentul a intrat în procesare în timpul importului YouTube.",
                )
            conn.execute(
                """
                INSERT INTO assets (file_id, moment_id, festival_id, source, media_type, original_path,
                                    thumb_path, proxy_path, size_bytes, duration_sec, width, height,
                                    original_name, contributor_tag, creator_name, creator_role,
                                    location_label, latitude, longitude,
                                    zone_id, location_source, location_confidence, captured_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    file_id,
                    moment_id,
                    festival_id,
                    "livestream",
                    "video",
                    public_url(dest),
                    thumb_path,
                    proxy_path,
                    yt_info["size_bytes"],
                    duration,
                    width,
                    height,
                    safe_orig_name,
                    "YouTube Live",
                    creator,
                    "videographer",
                    loc["location_label"],
                    loc["latitude"],
                    loc["longitude"],
                    loc["zone_id"],
                    loc["location_source"],
                    loc["location_confidence"],
                    loc["captured_at"],
                ),
            )
            created = _serialize_asset(
                conn.execute("SELECT * FROM assets WHERE file_id = ?", (file_id,)).fetchone()
            )
    except HTTPException:
        for path in saved_paths:
            path.unlink(missing_ok=True)
        raise
    except ValueError as exc:
        for path in saved_paths:
            path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        for path in saved_paths:
            path.unlink(missing_ok=True)
        logger.exception("ingest_youtube_stream a eșuat pentru moment=%s", moment_id)
        raise HTTPException(
            status_code=502,
            detail=f"YouTube import failed: {sanitize_error_detail(exc)}",
        ) from exc

    return {
        "moment_id": moment_id,
        "asset": created,
        "youtube": {
            "title": yt_info["title"],
            "uploader": yt_info["uploader"],
            "is_live": yt_info["is_live"],
        },
    }
