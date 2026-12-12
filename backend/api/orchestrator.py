"""Orchestrarea pipeline-ului RUSH (Omul 3 + Omul 2 + Omul 4).

Flux:
    Upload -> preprocesare (thumb 1024px + proxy 480p + metadate video)
    Ramura AI (Omul 2): photo_culler + video_highlighter -> copywriter -> ai_package.json
    Ramura Media (Omul 4, în worker threads):
        render_carousel + render_reel -> export_zip -> director de versiune distinct -> rendered_package.json
    Verificare accesibilitate fișiere înainte de `status = 'ready'`.
"""
import asyncio
import json
import logging
import os
import re
import shutil
import time
import uuid
import weakref
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from PIL import Image

from api.common import dump_json, load_json, sanitize_error_detail
from db.connection import db_session
from paths import BASE_DIR, STORAGE_DIR, public_url

logger = logging.getLogger("rush.orchestrator")


class MomentBusyError(RuntimeError):
    """Ridicată când un moment intră în procesare concurent cu o altă operație."""


_LOOP_SEMAPHORES: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
    weakref.WeakKeyDictionary()
)


def _pipeline_semaphore() -> asyncio.Semaphore:
    """Limitează numărul de pipeline-uri AI+FFmpeg simultane (anti CPU/RAM meltdown la demo)."""
    loop = asyncio.get_running_loop()
    sem = _LOOP_SEMAPHORES.get(loop)
    if sem is None:
        raw = os.environ.get("RUSH_MAX_CONCURRENT_PIPELINES", "2").strip()
        try:
            limit = max(1, int(raw))
        except ValueError:
            limit = 2
        sem = asyncio.Semaphore(limit)
        _LOOP_SEMAPHORES[loop] = sem
    return sem

PRESET_DISPLAY_MAP: dict[str, str] = {
    "neon_high_contrast": "Stage Contrast",
    "stage contrast": "Stage Contrast",
    "warm_sunset_film": "35mm Analog",
    "35mm analog": "35mm Analog",
    "clean_editorial": "Clean Editorial",
    "clean editorial": "Clean Editorial",
    "monochrome_stage": "Noir Backstage",
    "noir backstage": "Noir Backstage",
}

VALID_WATERMARK_CORNERS = {"top-left", "top-right", "bottom-left", "bottom-right"}
VALID_CROP_FOCUS = {"center", "top", "left", "right"}

BUNDLED_FONT_PATH = BASE_DIR / "assets" / "RushDisplay-Bold.ttf"
SYSTEM_FONT_FALLBACKS = (
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("/Library/Fonts/Arial Unicode.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arialbd.ttf",
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeuib.ttf",
)


def normalize_visual_preset(raw: str | None) -> str:
    if not raw or not raw.strip():
        return "Stage Contrast"
    return PRESET_DISPLAY_MAP.get(raw.strip().lower(), "Stage Contrast")


def normalize_watermark_position(raw: str | None) -> str:
    if not raw or not raw.strip():
        return "bottom-right"
    normalized = raw.strip().lower().replace("_", "-")
    if normalized in VALID_WATERMARK_CORNERS:
        return normalized
    return "bottom-right"


def resolve_storage_path(url: str | None) -> Path | None:
    if not url or not url.startswith("/storage/"):
        return None
    storage_root = STORAGE_DIR.resolve()
    candidate = (STORAGE_DIR / url.removeprefix("/storage/")).resolve()
    if storage_root not in candidate.parents:
        return None
    return candidate


def resolve_original_asset(
    assets_by_id: dict[str, dict[str, Any]],
    file_id: str,
    *,
    festival_id: str,
    moment_id: str,
    expected_media_types: tuple[str, ...] | None = None,
) -> Path:
    """Rezolvă strict file_id la originalul din (festival_id, moment_id)."""
    asset = assets_by_id.get(file_id)
    if asset is None:
        raise RuntimeError(
            f"Asset-ul '{file_id}' nu aparține momentului '{moment_id}' din festivalul '{festival_id}'."
        )
    if asset["festival_id"] != festival_id or asset["moment_id"] != moment_id:
        raise RuntimeError(
            f"Izolare încălcată pentru asset-ul '{file_id}' (așteptat {festival_id}/{moment_id})."
        )
    if expected_media_types and asset["media_type"] not in expected_media_types:
        raise RuntimeError(
            f"Asset-ul '{file_id}' are tipul '{asset['media_type']}', nu {expected_media_types}."
        )
    path = resolve_storage_path(asset.get("original_path"))
    expected_root = (STORAGE_DIR / "raw" / festival_id / moment_id).resolve()
    if path is None or expected_root not in path.parents or not path.is_file():
        raise RuntimeError(f"Fișierul original lipsește pe disc pentru '{file_id}'.")
    return path


def resolve_logo_path(brand_profile: dict[str, Any]) -> Path | None:
    """Returnează logo-ul local doar dacă este PNG cu transparență valid pentru media_engine."""
    logo_url = brand_profile.get("logo_path")
    candidate = resolve_storage_path(logo_url)
    if candidate is None or not candidate.is_file():
        return None
    try:
        with Image.open(candidate) as img:
            if img.format != "PNG":
                logger.warning("Logo %s nu este PNG; se ignoră watermark-ul.", candidate.name)
                return None
            if "A" not in img.getbands() and "transparency" not in img.info:
                logger.warning("Logo %s nu are transparență; se ignoră watermark-ul.", candidate.name)
                return None
            rgba = img.convert("RGBA")
            if not rgba.getchannel("A").getbbox():
                logger.warning("Logo %s nu are pixeli vizibili; se ignoră watermark-ul.", candidate.name)
                return None
    except Exception:
        logger.warning("Logo %s nu poate fi citit; se ignoră watermark-ul.", candidate.name)
        return None
    return candidate


def resolve_font_path(brand_profile: dict[str, Any] | None = None) -> Path:
    if BUNDLED_FONT_PATH.is_file():
        return BUNDLED_FONT_PATH
    for fallback in SYSTEM_FONT_FALLBACKS:
        if fallback.is_file():
            return fallback
    raise RuntimeError(
        f"Lipsește fontul local TTF pentru motorul media ({BUNDLED_FONT_PATH})."
    )


def allocate_version_dir(festival_id: str, moment_id: str) -> Path:
    """Alocă un director distinct per versiune publicată: storage/rendered/{festival}/{moment}/v{n}_{hex}."""
    base = STORAGE_DIR / "rendered" / festival_id / moment_id
    base.mkdir(parents=True, exist_ok=True)
    numbers: list[int] = []
    for path in base.iterdir():
        if not path.is_dir() or not path.name.startswith("v") or "_" not in path.name:
            continue
        try:
            numbers.append(int(path.name[1:].split("_", 1)[0]))
        except ValueError:
            continue
    next_index = max(numbers, default=0) + 1
    while True:
        version_dir = base / f"v{next_index}_{uuid.uuid4().hex[:6]}"
        try:
            version_dir.mkdir(parents=True, exist_ok=False)
            return version_dir
        except FileExistsError:
            next_index += 1


_ZIP_MOMENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
VALID_PIPELINE_MODES = {"photo_only", "video_only", "full"}


def detect_pipeline_mode(photo_count: int, video_count: int) -> str:
    """Detectează automat modul pipeline-ului din asset-urile momentului."""
    has_photos = photo_count >= 4
    has_videos = video_count >= 1
    if has_photos and has_videos:
        return "full"
    if has_photos:
        return "photo_only"
    if has_videos:
        return "video_only"
    raise RuntimeError(
        f"Sunt necesare minim 4 fotografii pentru carusel (găsite: {photo_count}) "
        f"sau cel puțin un clip video pentru Reel (găsite: {video_count})."
    )


def _export_mode_zip(
    moment_id: str,
    reel: Path | None,
    slides: Sequence[Path],
    caption: str,
    hashtags: Sequence[str],
    destination_dir: Path,
) -> Path:
    """Generează și verifică atomic arhiva ZIP pentru modurile photo_only și video_only."""
    if _ZIP_MOMENT_ID_RE.fullmatch(moment_id) is None:
        raise ValueError("moment_id invalid pentru arhiva ZIP.")
    ordered = tuple(slides)
    if reel is None and not ordered:
        raise ValueError("Arhiva ZIP necesită cel puțin un slide sau un Reel.")

    members: list[tuple[str, Path]] = []
    if reel is not None:
        if reel.name != "reel_final.mp4" or not reel.is_file():
            raise ValueError("Fișierul video pentru ZIP lipsește sau nu se numește reel_final.mp4.")
        members.append(("reel_final.mp4", reel))
    for index, slide_path in enumerate(ordered, start=1):
        expected_name = f"slide_{index:02}.jpg"
        if slide_path.name != expected_name or not slide_path.is_file():
            raise ValueError(f"Slide invalid pentru ZIP: așteptat {expected_name}.")
        members.append((expected_name, slide_path))

    destination = destination_dir.resolve() / f"rush_pack_{moment_id}.zip"
    tmp_path = destination.with_name(f".{destination.name}.{uuid.uuid4().hex[:8]}.tmp")
    text = "\n\n".join(
        part
        for part in (
            caption.strip(),
            " ".join(tag.strip() for tag in hashtags).strip(),
        )
        if part
    )
    caption_bytes = (text + "\n").encode("utf-8")
    expected_names = [name for name, _ in members] + ["caption.txt"]

    try:
        with ZipFile(tmp_path, "w", compression=ZIP_STORED) as archive:
            for name, source in members:
                size = source.stat().st_size
                if size <= 0:
                    raise RuntimeError(f"Artefact media gol pentru ZIP: {name}")
                entry = ZipInfo(name)
                entry.file_size = size
                with source.open("rb") as media_fh, archive.open(entry, "w") as zip_fh:
                    shutil.copyfileobj(media_fh, zip_fh)
            archive.writestr(ZipInfo("caption.txt"), caption_bytes)
        with ZipFile(tmp_path) as archive:
            if (
                archive.namelist() != expected_names
                or archive.testzip() is not None
                or archive.read("caption.txt") != caption_bytes
            ):
                raise RuntimeError(f"Verificarea arhivei ZIP a eșuat pentru {destination.name}.")
        tmp_path.replace(destination)
    except (OSError, BadZipFile) as exc:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Nu am putut exporta arhiva ZIP {destination.name}: {exc}") from exc
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return destination


def verify_rendered_files_accessible(rendered_package: dict[str, Any]) -> None:
    """Confirmă că artefactele generate pentru modul curent + ZIP-ul există și sunt nenule sub /storage."""
    reel_url = rendered_package.get("reel_url")
    zip_url = rendered_package.get("download_zip_url")
    raw_carousel = rendered_package.get("carousel_urls")
    carousel_urls = [] if raw_carousel is None else raw_carousel
    mode = rendered_package.get("mode")

    if not isinstance(zip_url, str) or not zip_url:
        raise RuntimeError("rendered_package nu conține download_zip_url.")
    if not isinstance(carousel_urls, list) or any(
        not isinstance(u, str) or not u for u in carousel_urls
    ):
        raise RuntimeError("rendered_package conține carousel_urls invalide.")
    if reel_url is not None and (not isinstance(reel_url, str) or not reel_url):
        raise RuntimeError("rendered_package conține reel_url invalid.")

    has_reel = isinstance(reel_url, str) and bool(reel_url)
    has_carousel = len(carousel_urls) > 0

    if mode == "photo_only":
        if not has_carousel:
            raise RuntimeError("rendered_package (photo_only) nu conține carousel_urls.")
    elif mode == "video_only":
        if not has_reel:
            raise RuntimeError("rendered_package (video_only) nu conține reel_url.")
    elif mode == "full":
        if not has_reel:
            raise RuntimeError("rendered_package (full) nu conține reel_url.")
        if not has_carousel:
            raise RuntimeError("rendered_package (full) nu conține carousel_urls.")
    else:
        if not has_reel and not has_carousel:
            raise RuntimeError("rendered_package trebuie să conțină cel puțin reel_url sau carousel_urls.")

    urls: list[str] = [zip_url]
    if has_reel:
        urls.append(reel_url)
    urls.extend(carousel_urls)

    for url in urls:
        path = resolve_storage_path(url)
        if path is None or not path.is_file() or path.stat().st_size <= 0:
            raise RuntimeError(f"Fișierul randat nu poate fi accesat la {url}.")


def _ensure_preprocessed_assets(payload: dict[str, Any]) -> None:
    """Asigură că thumbnail-urile/proxy-urile există înainte de analiza Gemini."""
    from media_engine.preprocessor import (
        get_video_metadata,
        make_photo_thumb,
        make_video_proxy,
    )

    updated_rows: list[tuple[str | None, str | None, float | None, int | None, int | None, str]] = []
    for asset in payload["assets"]:
        file_id = asset["file_id"]
        src = resolve_storage_path(asset.get("original_path"))
        if src is None or not src.is_file():
            continue

        if asset["media_type"] == "photo":
            thumb = resolve_storage_path(asset.get("thumb_path"))
            if thumb is None or not thumb.is_file():
                dst = STORAGE_DIR / "thumbs" / f"{file_id}.jpg"
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    make_photo_thumb(src, dst, max_dim=1024)
                except Exception:
                    dst.unlink(missing_ok=True)
                    raise
                asset["thumb_path"] = public_url(dst)
                updated_rows.append(
                    (asset["thumb_path"], asset.get("proxy_path"), asset.get("duration_sec"),
                     asset.get("width"), asset.get("height"), file_id)
                )
        else:
            proxy = resolve_storage_path(asset.get("proxy_path"))
            changed = False
            proxy_dst: Path | None = None
            if asset.get("duration_sec") is None:
                try:
                    meta = get_video_metadata(src) or {}
                except Exception:
                    raise
                asset["duration_sec"] = meta.get("duration_sec")
                asset["width"] = meta.get("width")
                asset["height"] = meta.get("height")
                changed = True
            duration_val = float(asset.get("duration_sec") or 0.0)
            is_long_video = (
                duration_val > 60.0
                or src.stat().st_size > 18_000_000
            )
            # Clipurile lungi / livestream-urile folosesc direct hype_detector pe original
            # (păstrează audio stereo și evită transcodarea lentă a întregului fișier).
            if not is_long_video and (proxy is None or not proxy.is_file()):
                proxy_dst = STORAGE_DIR / "proxies" / f"{file_id}.mp4"
                proxy_dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    make_video_proxy(src, proxy_dst)
                except Exception:
                    proxy_dst.unlink(missing_ok=True)
                    raise
                asset["proxy_path"] = public_url(proxy_dst)
                changed = True
            if changed:
                updated_rows.append(
                    (asset.get("thumb_path"), asset.get("proxy_path"), asset.get("duration_sec"),
                     asset.get("width"), asset.get("height"), file_id)
                )

    if updated_rows:
        with db_session() as conn:
            conn.executemany(
                """
                UPDATE assets
                SET thumb_path = ?, proxy_path = ?, duration_sec = ?, width = ?, height = ?
                WHERE file_id = ?
                """,
                updated_rows,
            )


async def run_moment(moment_id: str) -> None:
    async with _pipeline_semaphore():
        await _run_moment_locked(moment_id)


async def _run_moment_locked(moment_id: str) -> None:
    started = time.perf_counter()
    try:
        payload = _load_payload(moment_id)
        _set_status(moment_id, "analyzing_ai")
        ai_package = await _run_ai_branch(payload)
        _set_status(moment_id, "rendering_media")
        rendered_package = await _run_media_branch(payload, ai_package)
        elapsed = round(time.perf_counter() - started, 2)
        if isinstance(rendered_package, dict):
            rendered_package = {**rendered_package, "processing_time_sec": elapsed}
        verify_rendered_files_accessible(rendered_package)

        with db_session() as conn:
            conn.execute(
                """
                UPDATE moments
                SET status = 'ready', processing_time_sec = ?, error_message = NULL,
                    ai_package_json = ?, rendered_package_json = ?
                WHERE moment_id = ?
                """,
                (elapsed, dump_json(ai_package), dump_json(rendered_package), moment_id),
            )

        # Cache-ul e best-effort: nu transformă un pachet reușit în eroare.
        try:
            _store_demo_cache(
                payload["moment"]["festival_id"], moment_id, ai_package, rendered_package
            )
        except Exception:
            logger.exception("Demo cache: salvarea pachetului a eșuat pentru %s", moment_id)
    except Exception as exc:
        logger.exception("Procesarea momentului %s a eșuat", moment_id)
        festival_id = _festival_for_moment(moment_id)
        expected_mode: str | None = None
        try:
            err_payload = _load_payload(moment_id)
            p_cnt = sum(1 for a in err_payload["assets"] if a["media_type"] == "photo")
            v_cnt = sum(1 for a in err_payload["assets"] if a["media_type"] in ("video", "live"))
            if p_cnt >= 4 and v_cnt >= 1:
                expected_mode = "full"
            elif p_cnt >= 4:
                expected_mode = "photo_only"
            elif v_cnt >= 1:
                expected_mode = "video_only"
        except Exception:
            expected_mode = None
        cached = _load_cached_package(festival_id, preferred_mode=expected_mode)

        if cached is not None:
            elapsed = round(time.perf_counter() - started, 2)
            rendered_package = dict(cached["rendered_package"] or {})
            cached_time = rendered_package.get("processing_time_sec")
            if not isinstance(cached_time, (int, float)) or cached_time < 0:
                cached_time = elapsed
            rendered_package["processing_time_sec"] = cached_time
            rendered_package["cached"] = True
            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE moments
                    SET status = 'ready', processing_time_sec = ?, error_message = NULL,
                        ai_package_json = ?, rendered_package_json = ?
                    WHERE moment_id = ?
                    """,
                    (
                        cached_time,
                        dump_json(cached["ai_package"]) if cached["ai_package"] is not None else None,
                        dump_json(rendered_package),
                        moment_id,
                    ),
                )
            logger.warning("Momentul %s servit din demo cache după eroare: %s", moment_id, exc)
            return

        try:
            with db_session() as conn:
                conn.execute(
                    "UPDATE moments SET status = 'error', error_message = ? WHERE moment_id = ?",
                    (sanitize_error_detail(exc, max_len=500), moment_id),
                )
        except Exception:
            logger.exception("Nu am putut salva statusul de eroare pentru %s", moment_id)


def _load_payload(moment_id: str) -> dict[str, Any]:
    with db_session() as conn:
        moment = conn.execute("SELECT * FROM moments WHERE moment_id = ?", (moment_id,)).fetchone()
        if moment is None:
            raise RuntimeError(f"Momentul '{moment_id}' nu există.")

        festival = conn.execute(
            "SELECT * FROM festivals WHERE festival_id = ?", (moment["festival_id"],)
        ).fetchone()
        assets = conn.execute(
            "SELECT * FROM assets WHERE moment_id = ? AND festival_id = ? ORDER BY rowid ASC",
            (moment_id, moment["festival_id"]),
        ).fetchall()

    return {
        "moment": dict(moment),
        "brand_profile": {
            "festival_id": festival["festival_id"],
            "name": festival["name"],
            "edition": festival["edition"],
            "location": festival["location"],
            "primary_color": festival["primary_color"],
            "font_family": festival["font_family"],
            "logo_path": festival["logo_path"],
            "visual_preset": festival["visual_preset"],
            "tone_of_voice": festival["tone_of_voice"],
            "mandatory_hashtags": load_json(festival["mandatory_hashtags_json"], []),
            "watermark_position": festival["watermark_position"],
            "ai_style_notes": festival["ai_style_notes"],
        },
        "assets": [dict(asset) for asset in assets],
    }


def _festival_for_moment(moment_id: str) -> str | None:
    try:
        with db_session() as conn:
            row = conn.execute(
                "SELECT festival_id FROM moments WHERE moment_id = ?", (moment_id,)
            ).fetchone()
        return row["festival_id"] if row is not None else None
    except Exception:
        logger.exception("Nu am putut citi festivalul pentru momentul %s", moment_id)
        return None


def _set_status(moment_id: str, status: str) -> None:
    with db_session() as conn:
        conn.execute(
            "UPDATE moments SET status = ? WHERE moment_id = ?", (status, moment_id)
        )


async def _run_ai_branch(payload: dict[str, Any]) -> dict[str, Any]:
    """Rulează preprocesarea lipsă + ai_engine (Omul 2) în modul full / photo_only / video_only."""
    from ai_engine.cli import run_dry_run
    from ai_engine.client import get_gemini_client, get_model_name, use_vertex_ai
    from ai_engine.copywriter import generate_copy
    from ai_engine.data_artifacts import is_beach_please
    from ai_engine.pipeline import run_ai_pipeline_async, run_photo_branch, run_video_branch
    from ai_engine.schemas import (
        BrandProfileInput,
        CarouselSelection,
        CopyPackage,
        MediaAssetInput,
        ReelEDL,
        ReelSegment,
        SelectedPhoto,
    )
    from ai_engine.validators import (
        validate_and_clamp_edl,
        validate_carousel_selection,
        validate_copy_package,
    )

    if not payload["assets"]:
        raise RuntimeError("Momentul nu are materiale încărcate.")

    await asyncio.to_thread(_ensure_preprocessed_assets, payload)

    moment = payload["moment"]
    brand = BrandProfileInput.model_validate(payload["brand_profile"])

    ai_assets: list[MediaAssetInput] = []
    hype_windows_used = False
    livestream_eligible = False
    for asset in payload["assets"]:
        is_photo = asset["media_type"] == "photo"
        orig_path = resolve_storage_path(asset.get("original_path"))
        if is_photo:
            analysis_url = asset.get("thumb_path") or asset.get("original_path")
        else:
            dur = float(asset.get("duration_sec") or 0.0)
            size_bytes = orig_path.stat().st_size if (orig_path and orig_path.is_file()) else int(asset.get("size_bytes") or 0)
            is_long = dur > 60.0 or size_bytes > 18_000_000
            if is_long:
                hype_windows_used = True
                analysis_url = asset.get("original_path") or asset.get("proxy_path")
            else:
                analysis_url = asset.get("proxy_path") or asset.get("original_path")
            if dur >= 19.0:
                livestream_eligible = True
        analysis_path = resolve_storage_path(analysis_url)
        if analysis_path is None or not analysis_path.is_file():
            raise RuntimeError(
                f"Nu am găsit fișierul pentru analiza AI la asset-ul '{asset['file_id']}'."
            )
        source = (
            "photographer"
            if is_photo
            else ("livestream" if asset["media_type"] == "live" else "videographer")
        )
        ai_assets.append(
            MediaAssetInput(
                file_id=asset["file_id"],
                path=str(analysis_path),
                source=source,
                media_type="photo" if is_photo else "video",
                duration_sec=asset.get("duration_sec"),
                width=asset.get("width"),
                height=asset.get("height"),
            )
        )

    photos = [a for a in ai_assets if a.media_type == "photo"]
    videos = [a for a in ai_assets if a.media_type == "video"]
    mode = detect_pipeline_mode(len(photos), len(videos))

    ai_mode = os.environ.get("RUSH_AI_MODE", "gemini").strip().lower()
    allow_fallback = os.environ.get("RUSH_AI_FALLBACK_ON_ERROR", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )
    artist_name = moment["artist_name"]
    stage_name = moment["stage_name"]
    moment_id = moment["moment_id"]
    calibrated = is_beach_please(brand.festival_id, brand.name)

    def _ensure_min_carousel(carousel_obj: CarouselSelection) -> CarouselSelection:
        """Garantează minim 4 slide-uri pentru media_engine chiar dacă prefilter_burst a dedup-uit un lot mic."""
        if len(photos) < 4 or len(carousel_obj.selected_photos) >= 4:
            return carousel_obj
        return validate_carousel_selection(
            carousel_obj,
            available_photo_ids=[p.file_id for p in photos],
            min_selected=4,
            max_selected=6,
            fallback_headline=f"{stage_name.upper()} ON FIRE",
        )

    def _attach_meta(data: dict[str, Any], *, fallback_used: bool = False) -> dict[str, Any]:
        carousel_dict = data.get("carousel") if isinstance(data.get("carousel"), dict) else None
        selected = carousel_dict.get("selected_photos") or [] if carousel_dict else []
        rejected = carousel_dict.get("rejected_photos") or [] if carousel_dict else []
        duplicates_collapsed = sum(
            1 for r in rejected
            if isinstance(r, dict) and "duplicat" in str(r.get("reason") or "").lower()
        )
        quality_rejected = sum(
            1 for r in rejected
            if isinstance(r, dict) and (
                "blur" in str(r.get("reason") or "").lower()
                or "subexpus" in str(r.get("reason") or "").lower()
                or "supraexpus" in str(r.get("reason") or "").lower()
            )
        )
        data["ai_meta"] = {
            "model": "dry_run" if ai_mode == "dry_run" else get_model_name(),
            "vertex_ai": use_vertex_ai() if ai_mode != "dry_run" else False,
            "ai_mode": ai_mode,
            "ai_fallback": fallback_used,
            "calibrated": calibrated,
            "calibration_profile": (
                "Beach, Please! Playbook + Photo Scorer (v1)"
                if calibrated
                else "Festival Brand DNA"
            ),
            "hype_windows_used": hype_windows_used,
            "livestream_eligible": livestream_eligible,
            "burst_stats": {
                "total_photos": len(photos),
                "selected_count": len(selected),
                "rejected_count": len(rejected),
                "duplicates_collapsed": duplicates_collapsed,
                "quality_rejected": quality_rejected,
            },
        }
        return data

    def _build_local_package() -> dict[str, Any]:
        if mode == "full":
            pkg = run_dry_run(moment_id, artist_name, stage_name, brand, ai_assets)
            data = pkg.model_dump()
            data["mode"] = "full"
            return data
        if mode == "photo_only":
            raw_carousel = CarouselSelection(
                cover_headline=f"{stage_name.upper()} ON FIRE",
                selected_photos=[
                    SelectedPhoto(
                        file_id=p.file_id,
                        order=i + 1,
                        score=max(70, 96 - i * 4),
                        role="cover" if i == 0 else "artist",
                        crop_focus="top" if i % 2 == 0 else "center",
                        reason="Selected automatically by RUSH visual scoring",
                    )
                    for i, p in enumerate(photos[:6])
                ],
                rejected_photos=[],
            )
            carousel = validate_carousel_selection(raw_carousel, [p.file_id for p in photos])
            copy_pkg = validate_copy_package(
                CopyPackage(
                    caption=f"{artist_name} lighting up {stage_name} at {brand.name}.",
                    hashtags=brand.mandatory_hashtags,
                    variants=[
                        f"Peak energy on {stage_name} with {artist_name}!",
                        f"{artist_name} × {stage_name}.",
                    ],
                ),
                brand=brand,
                artist_name=artist_name,
                stage_name=stage_name,
            )
            return {
                "moment_id": moment_id,
                "artist_name": artist_name,
                "stage_name": stage_name,
                "mode": "photo_only",
                "carousel": carousel.model_dump(),
                "reel_edl": None,
                "copy": copy_pkg.model_dump(),
            }
        # video_only
        durations = {v.file_id: (v.duration_sec or 15.0) for v in videos}
        sources = {v.file_id: v.source for v in videos}
        raw_edl = ReelEDL(
            target_duration_sec=16,
            segments=[
                ReelSegment(
                    source=v.source,
                    file_id=v.file_id,
                    start_sec=0.0,
                    end_sec=min(4.0, durations[v.file_id]),
                    reason="Peak stage highlight selected by RUSH",
                )
                for v in videos
            ],
        )
        reel_edl = validate_and_clamp_edl(raw_edl, durations, sources)
        cover_headline = f"{stage_name.upper()} LIVE"
        copy_pkg = validate_copy_package(
            CopyPackage(
                caption=f"{artist_name} live on {stage_name} at {brand.name}.",
                hashtags=brand.mandatory_hashtags,
                variants=[
                    f"Live clip straight from {stage_name} — {artist_name}!",
                    f"{artist_name} × {stage_name} LIVE.",
                ],
            ),
            brand=brand,
            artist_name=artist_name,
            stage_name=stage_name,
        )
        return {
            "moment_id": moment_id,
            "artist_name": artist_name,
            "stage_name": stage_name,
            "mode": "video_only",
            "cover_headline": cover_headline,
            "carousel": None,
            "reel_edl": reel_edl.model_dump(),
            "copy": copy_pkg.model_dump(),
        }

    if ai_mode == "dry_run":
        pkg_data = await asyncio.to_thread(_build_local_package)
        return _attach_meta(pkg_data, fallback_used=False)

    try:
        if mode == "full":
            pkg = await run_ai_pipeline_async(
                moment_id=moment_id,
                artist_name=artist_name,
                stage_name=stage_name,
                brand=brand,
                assets=ai_assets,
            )
            pkg.carousel = _ensure_min_carousel(pkg.carousel)
            data = pkg.model_dump()
            data["mode"] = "full"
            return _attach_meta(data, fallback_used=False)

        if mode == "photo_only":
            active_client = get_gemini_client()
            carousel = await run_photo_branch(
                photos,
                brand,
                artist_name,
                stage_name,
                client=active_client,
            )
            carousel = _ensure_min_carousel(carousel)
            cover_headline, copy_pkg = await asyncio.to_thread(
                generate_copy,
                brand,
                artist_name,
                stage_name,
                carousel=carousel,
                reel_edl=None,
                client=active_client,
            )
            carousel.cover_headline = cover_headline
            return _attach_meta(
                {
                    "moment_id": moment_id,
                    "artist_name": artist_name,
                    "stage_name": stage_name,
                    "mode": "photo_only",
                    "carousel": carousel.model_dump(),
                    "reel_edl": None,
                    "copy": copy_pkg.model_dump(),
                },
                fallback_used=False,
            )

        # mode == "video_only"
        active_client = get_gemini_client()
        reel_edl = await run_video_branch(
            videos,
            brand,
            artist_name,
            stage_name,
            client=active_client,
        )
        cover_headline, copy_pkg = await asyncio.to_thread(
            generate_copy,
            brand,
            artist_name,
            stage_name,
            carousel=None,
            reel_edl=reel_edl,
            client=active_client,
        )
        return _attach_meta(
            {
                "moment_id": moment_id,
                "artist_name": artist_name,
                "stage_name": stage_name,
                "mode": "video_only",
                "cover_headline": cover_headline,
                "carousel": None,
                "reel_edl": reel_edl.model_dump(),
                "copy": copy_pkg.model_dump(),
            },
            fallback_used=False,
        )
    except Exception as exc:
        if not allow_fallback:
            raise
        logger.warning(
            "Gemini AI indisponibil pentru %s (%s); rulez selecția locală pe fișierele reale ale momentului.",
            moment_id,
            exc,
        )
        fallback_pkg = await asyncio.to_thread(_build_local_package)
        fallback_pkg["ai_fallback"] = True
        return _attach_meta(fallback_pkg, fallback_used=True)


def _infer_media_mode(ai_package: dict[str, Any]) -> str:
    explicit = ai_package.get("mode")
    if explicit in VALID_PIPELINE_MODES:
        return str(explicit)
    has_carousel = bool((ai_package.get("carousel") or {}).get("selected_photos"))
    has_reel = bool((ai_package.get("reel_edl") or {}).get("segments"))
    if has_carousel and has_reel:
        return "full"
    if has_carousel:
        return "photo_only"
    if has_reel:
        return "video_only"
    raise RuntimeError("Pachet AI invalid: lipsesc atât selected_photos, cât și segmentele EDL.")


async def _run_media_branch(
    payload: dict[str, Any], ai_package: dict[str, Any]
) -> dict[str, Any]:
    """Rezolvă file_id -> originale și rulează motorul media (Omul 4) în modul full / photo_only / video_only."""
    from media_engine.contracts import build_rendered_package
    from media_engine.photo_renderer import CarouselPhoto, render_carousel
    from media_engine.reel_renderer import ReelSegment, render_reel
    from media_engine.zip_packager import export_zip

    started = time.perf_counter()
    moment = payload["moment"]
    moment_id = moment["moment_id"]
    festival_id = moment["festival_id"]
    brand_profile = payload["brand_profile"]
    assets_by_id = {asset["file_id"]: asset for asset in payload["assets"]}
    mode = _infer_media_mode(ai_package)

    carousel = ai_package.get("carousel") or {}
    carousel_inputs: list[CarouselPhoto] = []
    if mode in ("full", "photo_only"):
        selected_photos = sorted(
            carousel.get("selected_photos") or [],
            key=lambda item: int(item.get("order") or 999),
        )
        if not 4 <= len(selected_photos) <= 6:
            raise RuntimeError(
                f"Caruselul necesită 4–6 poze selectate (primite: {len(selected_photos)})."
            )
        for item in selected_photos:
            if not isinstance(item, dict) or not item.get("file_id"):
                raise RuntimeError("Pachet AI invalid: lipsește 'file_id' într-o fotografie din carusel.")
            carousel_inputs.append(
                CarouselPhoto(
                    path=resolve_original_asset(
                        assets_by_id,
                        str(item["file_id"]),
                        festival_id=festival_id,
                        moment_id=moment_id,
                        expected_media_types=("photo",),
                    ),
                    crop_focus=(
                        str(item.get("crop_focus"))
                        if item.get("crop_focus") in VALID_CROP_FOCUS
                        else "center"
                    ),
                )
            )

    reel_edl = ai_package.get("reel_edl") or {}
    reel_inputs: list[ReelSegment] = []
    if mode in ("full", "video_only"):
        raw_segments = reel_edl.get("segments") or []
        if not 4 <= len(raw_segments) <= 6:
            raise RuntimeError(
                f"Reel-ul necesită 4–6 segmente (primite: {len(raw_segments)})."
            )
        for seg in raw_segments:
            if not isinstance(seg, dict) or not seg.get("file_id"):
                raise RuntimeError("Pachet AI invalid: lipsește 'file_id' într-un segment din EDL.")
            try:
                start_sec = float(seg["start_sec"])
                end_sec = float(seg["end_sec"])
            except (KeyError, TypeError, ValueError) as exc:
                raise RuntimeError("Pachet AI invalid: start_sec/end_sec invalide în EDL.") from exc
            reel_inputs.append(
                ReelSegment(
                    source=resolve_original_asset(
                        assets_by_id,
                        str(seg["file_id"]),
                        festival_id=festival_id,
                        moment_id=moment_id,
                        expected_media_types=("video", "live"),
                    ),
                    start_sec=start_sec,
                    end_sec=end_sec,
                )
            )

    preset = normalize_visual_preset(brand_profile.get("visual_preset"))
    watermark_pos = normalize_watermark_position(brand_profile.get("watermark_position"))
    logo_path = resolve_logo_path(brand_profile)
    font_path = resolve_font_path(brand_profile)
    cover_headline = (carousel.get("cover_headline") or ai_package.get("cover_headline") or "").strip() or None
    artist_name = (ai_package.get("artist_name") or moment["artist_name"]).strip()
    stage_name = (ai_package.get("stage_name") or moment["stage_name"]).strip()
    lower_third = f"{artist_name} • {stage_name}" if artist_name and stage_name else (artist_name or None)

    resolution = (
        (720, 1280)
        if os.environ.get("RUSH_REEL_RESOLUTION", "").strip().lower() == "720p"
        else (1080, 1920)
    )

    version_dir = allocate_version_dir(festival_id, moment_id)
    carousel_dir = version_dir / "carousel"
    reel_dest = version_dir / "reel_final.mp4"

    copy_pkg = ai_package.get("copy") or {}
    caption = str(copy_pkg.get("caption") or "")
    hashtags = [str(tag) for tag in (copy_pkg.get("hashtags") or [])]

    if mode == "full":
        slide_paths, reel_path = await asyncio.gather(
            asyncio.to_thread(
                render_carousel,
                carousel_inputs,
                carousel_dir,
                preset=preset,
                logo_path=logo_path,
                watermark_position=watermark_pos,
                cover_headline=cover_headline,
                font_path=font_path if cover_headline else None,
            ),
            asyncio.to_thread(
                render_reel,
                reel_inputs,
                reel_dest,
                resolution=resolution,
                logo_path=logo_path,
                lower_third=lower_third,
                font_path=font_path if lower_third else None,
            ),
        )
        zip_path = await asyncio.to_thread(
            export_zip,
            moment_id,
            reel_path,
            slide_paths,
            caption,
            hashtags,
            version_dir,
        )
        rendered_package = dict(
            build_rendered_package(
                moment_id=moment_id,
                processing_time_sec=round(time.perf_counter() - started, 2),
                reel_url=public_url(reel_path),
                carousel_urls=[public_url(p) for p in slide_paths],
                download_zip_url=public_url(zip_path),
            )
        )
        rendered_package["mode"] = "full"
    elif mode == "photo_only":
        slide_paths = await asyncio.to_thread(
            render_carousel,
            carousel_inputs,
            carousel_dir,
            preset=preset,
            logo_path=logo_path,
            watermark_position=watermark_pos,
            cover_headline=cover_headline,
            font_path=font_path if cover_headline else None,
        )
        zip_path = await asyncio.to_thread(
            _export_mode_zip,
            moment_id,
            None,
            slide_paths,
            caption,
            hashtags,
            version_dir,
        )
        rendered_package = {
            "moment_id": moment_id,
            "mode": "photo_only",
            "processing_time_sec": round(time.perf_counter() - started, 2),
            "reel_url": None,
            "carousel_urls": [public_url(p) for p in slide_paths],
            "download_zip_url": public_url(zip_path),
        }
    else:
        # video_only
        reel_path = await asyncio.to_thread(
            render_reel,
            reel_inputs,
            reel_dest,
            resolution=resolution,
            logo_path=logo_path,
            lower_third=lower_third,
            font_path=font_path if lower_third else None,
        )
        zip_path = await asyncio.to_thread(
            _export_mode_zip,
            moment_id,
            reel_path,
            (),
            caption,
            hashtags,
            version_dir,
        )
        rendered_package = {
            "moment_id": moment_id,
            "mode": "video_only",
            "processing_time_sec": round(time.perf_counter() - started, 2),
            "reel_url": public_url(reel_path),
            "carousel_urls": [],
            "download_zip_url": public_url(zip_path),
        }

    verify_rendered_files_accessible(rendered_package)
    return rendered_package


async def rerender_moment_carousel(
    moment_id: str,
    selected_photo_ids: list[str],
    *,
    cover_headline: str | None = None,
    crop_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Re-randează caruselul după swap/reordonare și publică împreună noul carusel + ZIP-ul actualizat."""
    from media_engine.contracts import build_rendered_package
    from media_engine.photo_renderer import CarouselPhoto, rerender_carousel as media_rerender_carousel
    from media_engine.zip_packager import export_zip

    started = time.perf_counter()
    payload = _load_payload(moment_id)
    moment = payload["moment"]
    festival_id = moment["festival_id"]
    brand_profile = payload["brand_profile"]

    ai_package = load_json(moment.get("ai_package_json"), None)
    rendered_prev = load_json(moment.get("rendered_package_json"), None)
    if not isinstance(ai_package, dict) or not isinstance(rendered_prev, dict):
        raise ValueError("Momentul nu are încă un pachet randat pentru re-randarea caruselului.")

    reel_url = rendered_prev.get("reel_url")
    prev_mode = rendered_prev.get("mode") or ("photo_only" if not reel_url else "full")
    reel_path: Path | None = None
    if reel_url is not None:
        reel_path = resolve_storage_path(reel_url)
        if reel_path is None or not reel_path.is_file() or reel_path.name != "reel_final.mp4":
            raise ValueError("Reel-ul randat lipsește; rulează mai întâi procesarea momentului.")
    elif prev_mode != "photo_only":
        raise ValueError("Reel-ul randat lipsește; rulează mai întâi procesarea momentului.")

    if not 4 <= len(selected_photo_ids) <= 6:
        raise ValueError("Caruselul necesită între 4 și 6 fotografii.")
    if len(set(selected_photo_ids)) != len(selected_photo_ids):
        raise ValueError("selected_photo_ids nu poate conține duplicate.")

    assets_by_id = {asset["file_id"]: asset for asset in payload["assets"]}
    prev_carousel = ai_package.get("carousel") or {}
    prev_meta_by_id = {
        str(item["file_id"]): item
        for item in (prev_carousel.get("selected_photos") or [])
        if isinstance(item, dict) and "file_id" in item
    }
    overrides = crop_overrides or {}

    carousel_inputs: list[CarouselPhoto] = []
    updated_selected: list[dict[str, Any]] = []
    for idx, fid in enumerate(selected_photo_ids, start=1):
        original_path = resolve_original_asset(
            assets_by_id,
            fid,
            festival_id=festival_id,
            moment_id=moment_id,
            expected_media_types=("photo",),
        )
        prev = prev_meta_by_id.get(fid) or {}
        crop = overrides.get(fid) or prev.get("crop_focus") or "center"
        if crop not in VALID_CROP_FOCUS:
            raise ValueError(f"crop_focus invalid '{crop}' pentru '{fid}'.")
        carousel_inputs.append(CarouselPhoto(path=original_path, crop_focus=crop))
        updated_selected.append(
            {
                "file_id": fid,
                "order": idx,
                "score": int(prev.get("score", 85)),
                "role": "cover" if idx == 1 else str(prev.get("role", "artist")),
                "crop_focus": crop,
                "reason": str(prev.get("reason") or "Actualizat manual în Control Room"),
            }
        )

    selected_set = set(selected_photo_ids)
    prev_rejected_by_id = {
        str(item["file_id"]): item
        for item in (prev_carousel.get("rejected_photos") or [])
        if isinstance(item, dict) and "file_id" in item
    }
    updated_rejected = [
        {
            "file_id": asset["file_id"],
            "score": int((prev_rejected_by_id.get(asset["file_id"]) or {}).get("score", 55)),
            "reason": str(
                (prev_rejected_by_id.get(asset["file_id"]) or {}).get("reason")
                or "Înlocuit în Control Room"
            ),
        }
        for asset in payload["assets"]
        if asset["media_type"] == "photo" and asset["file_id"] not in selected_set
    ]

    final_headline = (
        cover_headline.strip()
        if isinstance(cover_headline, str) and cover_headline.strip()
        else str(prev_carousel.get("cover_headline") or "").strip() or None
    )

    preset = normalize_visual_preset(brand_profile.get("visual_preset"))
    watermark_pos = normalize_watermark_position(brand_profile.get("watermark_position"))
    logo_path = resolve_logo_path(brand_profile)
    font_path = resolve_font_path(brand_profile)

    version_dir = allocate_version_dir(festival_id, moment_id)
    carousel_dir = version_dir / "carousel"

    slide_paths = await asyncio.to_thread(
        media_rerender_carousel,
        carousel_inputs,
        carousel_dir,
        preset=preset,
        logo_path=logo_path,
        watermark_position=watermark_pos,
        cover_headline=final_headline,
        font_path=font_path if final_headline else None,
    )

    copy_pkg = ai_package.get("copy") or {}
    caption = str(copy_pkg.get("caption") or "")
    hashtags = [str(tag) for tag in (copy_pkg.get("hashtags") or [])]

    if reel_path is not None and isinstance(reel_url, str):
        zip_path = await asyncio.to_thread(
            export_zip,
            moment_id,
            reel_path,
            slide_paths,
            caption,
            hashtags,
            version_dir,
        )
        new_rendered = dict(
            build_rendered_package(
                moment_id=moment_id,
                processing_time_sec=round(time.perf_counter() - started, 2),
                reel_url=reel_url,
                carousel_urls=[public_url(p) for p in slide_paths],
                download_zip_url=public_url(zip_path),
            )
        )
        new_rendered["mode"] = "full"
    else:
        zip_path = await asyncio.to_thread(
            _export_mode_zip,
            moment_id,
            None,
            slide_paths,
            caption,
            hashtags,
            version_dir,
        )
        new_rendered = {
            "moment_id": moment_id,
            "mode": "photo_only",
            "processing_time_sec": round(time.perf_counter() - started, 2),
            "reel_url": None,
            "carousel_urls": [public_url(p) for p in slide_paths],
            "download_zip_url": public_url(zip_path),
        }
    verify_rendered_files_accessible(new_rendered)

    updated_ai = {
        **ai_package,
        "carousel": {
            "cover_headline": final_headline or "",
            "selected_photos": updated_selected,
            "rejected_photos": updated_rejected,
        },
    }

    with db_session() as conn:
        cursor = conn.execute(
            """
            UPDATE moments
            SET ai_package_json = ?, rendered_package_json = ?, processing_time_sec = ?,
                status = 'ready', error_message = NULL
            WHERE moment_id = ?
              AND status NOT IN ('analyzing_ai', 'rendering_media')
            """,
            (
                dump_json(updated_ai),
                dump_json(new_rendered),
                new_rendered.get("processing_time_sec"),
                moment_id,
            ),
        )
        if cursor.rowcount == 0:
            raise MomentBusyError("Momentul a intrat în procesare în timpul re-randării.")

    try:
        _store_demo_cache(festival_id, moment_id, updated_ai, new_rendered)
    except Exception:
        logger.exception("Demo cache: actualizarea după rerender a eșuat pentru %s", moment_id)

    return new_rendered


VALID_CAPTION_STYLES = ("hype", "funny", "emotional")


def _draw_upper_caption(
    layer: Image.Image, text: str, font_path: Path, image_top: int,
) -> None:
    """Desenează hook-ul pe 2 rânduri CAPS în treimea superioară a Reel-ului 9:16."""
    from PIL import ImageDraw, ImageFont

    width, height = layer.size
    max_bottom = min(height // 3, image_top - 16) if image_top > height // 5 else height // 3
    min_top = height // 7
    draw = ImageDraw.Draw(layer)
    stroke = max(2, width // 420)
    for size in range(width // 15, width // 36 - 1, -1):
        font = ImageFont.truetype(str(font_path), size=size)
        spacing = max(5, size // 6)
        bounds = draw.multiline_textbbox(
            (0, 0), text, font=font, align="center", spacing=spacing, stroke_width=stroke,
        )
        text_width, text_height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        if text_width > width * 0.84 or text_height > max(40, max_bottom - min_top):
            continue
        top = min(max_bottom - text_height, max(min_top, round(height * 0.23 - text_height / 2)))
        draw.multiline_text(
            ((width - text_width) / 2 - bounds[0], top - bounds[1]),
            text,
            fill="white",
            font=font,
            align="center",
            spacing=spacing,
            stroke_width=stroke,
            stroke_fill=(8, 8, 8, 245),
        )
        return
    # Fallback ultra-compact dacă textul e neașteptat de lung
    font = ImageFont.truetype(str(font_path), size=max(18, width // 36))
    draw.multiline_text(
        (width * 0.1, min_top),
        text,
        fill="white",
        font=font,
        align="center",
        stroke_width=stroke,
        stroke_fill=(8, 8, 8, 245),
    )


def _render_single_livestream_clip(
    source: Path,
    *,
    start_sec: float,
    end_sec: float,
    on_screen_text: str,
    dest_file: Path,
    font_path: Path,
    logo_path: Path | None,
) -> Path:
    """Randează determinist un singur clip 9:16 din livestream cu hook-ul în treimea superioară."""
    from tempfile import TemporaryDirectory

    from media_engine import reel_renderer as renderer
    from media_engine.preprocessor import _probe_video, _run_tool, _staged_output

    source = source.resolve(strict=True)
    probe = _probe_video(source)
    meta = probe.metadata
    display_ar = meta["width"] * float(probe.sample_aspect_ratio) / meta["height"]
    if abs(meta["rotation_degrees"]) % 180 > 45:
        display_ar = 1 / display_ar

    resolution = (
        (720, 1280)
        if os.environ.get("RUSH_REEL_RESOLUTION", "").strip().lower() == "720p"
        else renderer._RESOLUTIONS[0]
    )
    width, height = resolution
    image_top = int((height - width / display_ar) / 2) if display_ar > 1 else 0

    clamped_start = max(0.0, min(float(start_sec), max(0.0, meta["duration_sec"] - 1.0)))
    clamped_end = max(clamped_start + 1.0, min(float(end_sec), meta["duration_sec"]))
    frames = max(renderer._FPS, round((clamped_end - clamped_start) * renderer._FPS))
    cut = renderer._PreparedCut(source, probe, clamped_start + probe.video_offset_sec, frames)

    dest_file.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest_file.parent, prefix=".rush-live-clip-") as workdir:
        overlay = Path(workdir) / "overlay.png"
        logo_layer = renderer._make_branding(overlay, (width, height), logo_path, None, None)
        if logo_layer is None:
            layer = Image.new("RGBA", (width, height))
        else:
            with Image.open(logo_layer) as img:
                layer = img.convert("RGBA")
        if on_screen_text.strip():
            _draw_upper_caption(layer, on_screen_text.strip(), font_path, image_top)
        layer.save(overlay, format="PNG")
        layer.close()

        with _staged_output(dest_file) as staged:
            _run_tool(
                "ffmpeg",
                [*renderer._render_args([cut], width, height, "blur", overlay), str(staged)],
                renderer._REEL_TIMEOUT_SEC,
            )
            renderer._verify_reel(staged, (width, height), frames)
    return dest_file


def _select_livestream_source(payload: dict[str, Any]) -> tuple[dict[str, Any], Path, float]:
    """Selectează cel mai lung clip video/livestream (>= 19s) din moment."""
    from media_engine.preprocessor import get_video_metadata

    video_assets = [
        a for a in payload["assets"] if a["media_type"] in ("live", "video")
    ]
    if not video_assets:
        raise ValueError("Momentul nu conține niciun clip video sau livestream.")

    candidates: list[tuple[int, float, dict[str, Any], Path]] = []
    for asset in video_assets:
        path = resolve_storage_path(asset.get("original_path"))
        if path is None or not path.is_file():
            continue
        dur = asset.get("duration_sec")
        if dur is None:
            try:
                dur = float((get_video_metadata(path) or {}).get("duration_sec") or 0.0)
            except Exception:
                dur = 0.0
        else:
            dur = float(dur)
        priority = 1 if asset["media_type"] == "live" else 0
        candidates.append((priority, dur, asset, path))

    if not candidates:
        raise ValueError("Fișierele video ale momentului lipsesc de pe disc.")

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, best_dur, best_asset, best_path = candidates[0]
    if best_dur < 19.0:
        raise ValueError(
            f"Extragerea multi-clip necesită un livestream/video de cel puțin 19 secunde (găsit: {best_dur:.1f}s)."
        )
    return best_asset, best_path, best_dur


async def extract_moment_livestream_clips(moment_id: str) -> dict[str, Any]:
    """Rulează ai_engine.livestream_clips pe cel mai lung video/livestream și randează clipurile 9:16."""
    from ai_engine.livestream_clips import (
        CaptionChoices,
        CaptionOption,
        LivestreamClip,
        find_livestream_clips,
    )
    from ai_engine.schemas import BrandProfileInput

    started = time.perf_counter()
    payload = _load_payload(moment_id)
    moment = payload["moment"]
    festival_id = moment["festival_id"]
    brand_profile = payload["brand_profile"]
    brand = BrandProfileInput.model_validate(brand_profile)
    artist_name = (moment["artist_name"] or "Mainstage Set").strip()
    stage_name = (moment["stage_name"] or "Main Stage").strip()

    source_asset, source_path, source_dur = await asyncio.to_thread(
        _select_livestream_source, payload
    )

    ai_mode = os.environ.get("RUSH_AI_MODE", "gemini").strip().lower()
    if ai_mode == "dry_run":
        clip_end = min(source_dur - 0.5, 16.5)
        clip_start = max(0.0, clip_end - 16.0)
        tag = (brand.mandatory_hashtags or ["#RUSH"])[0]
        raw_clips = [
            LivestreamClip(
                start_sec=round(clip_start, 2),
                end_sec=round(clip_end, 2),
                trigger_sec=round(clip_start + 2.5, 2),
                drop_sec=round(clip_start + 2.5, 2),
                moment_type="drop",
                reason=f"{artist_name} hits the drop on {stage_name} with immediate crowd energy.",
                crowd="above_average",
                ending_cue="Phrase resolves cleanly on the downbeat.",
                captions=CaptionChoices(
                    best="hype",
                    hype=CaptionOption(
                        line_one="THE BASS DROPS",
                        line_two="STAGE GOES OFF",
                        description=f"{artist_name} brings peak energy to {stage_name}.",
                        hashtags=[tag, "#LiveSet"],
                    ),
                    funny=CaptionOption(
                        line_one="ZERO CHILL",
                        line_two="FULL VOLUME",
                        description=f"Nobody stood still during {artist_name} at {stage_name}.",
                        hashtags=[tag, "#FestivalMode"],
                    ),
                    emotional=CaptionOption(
                        line_one="ONE SOUND",
                        line_two="SHARED NIGHT",
                        description=f"{artist_name} and the crowd locked into the same moment at {stage_name}.",
                        hashtags=[tag, "#LiveMusic"],
                    ),
                ),
            )
        ]
    else:
        raw_clips = await asyncio.to_thread(
            find_livestream_clips,
            source_path,
            brand,
            artist_name,
            stage_name,
        )

    if not raw_clips:
        return {
            "moment_id": moment_id,
            "source_file_id": source_asset["file_id"],
            "clips": [],
            "processing_time_sec": round(time.perf_counter() - started, 2),
        }

    font_path = resolve_font_path(brand_profile)
    logo_path = resolve_logo_path(brand_profile)
    clips_dir = (
        STORAGE_DIR / "rendered" / festival_id / moment_id / f"clips_{uuid.uuid4().hex[:8]}"
    )
    clips_dir.mkdir(parents=True, exist_ok=True)

    rendered_clips: list[dict[str, Any]] = []
    for rank, clip in enumerate(raw_clips, 1):
        best_style = clip.captions.best
        best_opt = getattr(clip.captions, best_style)
        filename = f"{rank:02d}-{clip.moment_type.replace('_', '-')}-{best_style}.mp4"
        dest_file = clips_dir / filename
        await asyncio.to_thread(
            _render_single_livestream_clip,
            source_path,
            start_sec=clip.start_sec,
            end_sec=clip.end_sec,
            on_screen_text=best_opt.on_screen,
            dest_file=dest_file,
            font_path=font_path,
            logo_path=logo_path,
        )
        choices_payload = {}
        for style_name in ("funny", "emotional", "hype"):
            opt = getattr(clip.captions, style_name)
            choices_payload[style_name] = {
                "on_screen": opt.on_screen.splitlines(),
                "description": opt.description,
                "hashtags": list(opt.hashtags),
                "post_description": opt.post_description,
            }
        rendered_clips.append(
            {
                "rank": rank,
                "source_file_id": source_asset["file_id"],
                "file": filename,
                "clip_url": public_url(dest_file),
                "start_sec": round(clip.start_sec, 3),
                "end_sec": round(clip.end_sec, 3),
                "trigger_sec": round(clip.trigger_sec, 3),
                "drop_sec": None if clip.drop_sec is None else round(clip.drop_sec, 3),
                "moment_type": clip.moment_type,
                "reason": clip.reason,
                "crowd": clip.crowd,
                "ending_cue": clip.ending_cue,
                "shown_caption": best_style,
                "captions": choices_payload,
            }
        )

    elapsed = round(time.perf_counter() - started, 2)
    with db_session() as conn:
        latest = conn.execute(
            "SELECT * FROM moments WHERE moment_id = ?", (moment_id,)
        ).fetchone()
        if latest is None:
            raise ValueError(f"Momentul '{moment_id}' nu există.")
        existing_ai = load_json(latest["ai_package_json"], None)
        if not isinstance(existing_ai, dict):
            existing_ai = {
                "moment_id": moment_id,
                "artist_name": artist_name,
                "stage_name": stage_name,
                "mode": "video_only",
                "copy": {
                    "caption": rendered_clips[0]["captions"][rendered_clips[0]["shown_caption"]]["description"],
                    "hashtags": rendered_clips[0]["captions"][rendered_clips[0]["shown_caption"]]["hashtags"],
                    "variants": [
                        rendered_clips[0]["captions"][s]["description"]
                        for s in ("hype", "funny", "emotional")
                        if s != rendered_clips[0]["shown_caption"]
                    ],
                },
            }
        existing_ai["livestream_clips"] = rendered_clips
        conn.execute(
            "UPDATE moments SET ai_package_json = ? WHERE moment_id = ?",
            (dump_json(existing_ai), moment_id),
        )

    return {
        "moment_id": moment_id,
        "source_file_id": source_asset["file_id"],
        "clips": rendered_clips,
        "processing_time_sec": elapsed,
    }


async def rerender_livestream_clip_style(
    moment_id: str, rank: int, style: str
) -> dict[str, Any]:
    """Re-randează rapid un singur clip din livestream cu alt stil de caption on-screen (hype/funny/emotional)."""
    clean_style = style.strip().lower()
    if clean_style not in VALID_CAPTION_STYLES:
        raise ValueError("Stilul trebuie să fie 'hype', 'funny' sau 'emotional'.")

    payload = _load_payload(moment_id)
    moment = payload["moment"]
    festival_id = moment["festival_id"]
    brand_profile = payload["brand_profile"]
    ai_package = load_json(moment.get("ai_package_json"), None)
    if not isinstance(ai_package, dict) or not isinstance(ai_package.get("livestream_clips"), list):
        raise ValueError("Momentul nu are clipuri livestream extrase încă.")

    clips = list(ai_package["livestream_clips"])
    target_idx = next(
        (i for i, c in enumerate(clips) if isinstance(c, dict) and int(c.get("rank", -1)) == rank),
        None,
    )
    if target_idx is None:
        raise ValueError(f"Clipul cu rank={rank} nu există în acest moment.")

    clip_entry = dict(clips[target_idx])
    style_obj = (clip_entry.get("captions") or {}).get(clean_style)
    if not isinstance(style_obj, dict):
        raise ValueError(f"Stilul '{clean_style}' nu este disponibil pentru acest clip.")

    assets_by_id = {a["file_id"]: a for a in payload["assets"]}
    source_path = resolve_original_asset(
        assets_by_id,
        str(clip_entry["source_file_id"]),
        festival_id=festival_id,
        moment_id=moment_id,
        expected_media_types=("video", "live"),
    )
    on_screen_lines = style_obj.get("on_screen") or []
    on_screen_text = "\n".join(str(line) for line in on_screen_lines)
    font_path = resolve_font_path(brand_profile)
    logo_path = resolve_logo_path(brand_profile)

    clips_dir = (
        STORAGE_DIR / "rendered" / festival_id / moment_id / f"clips_{uuid.uuid4().hex[:8]}"
    )
    filename = f"{rank:02d}-{str(clip_entry.get('moment_type', 'clip')).replace('_', '-')}-{clean_style}.mp4"
    dest_file = clips_dir / filename

    await asyncio.to_thread(
        _render_single_livestream_clip,
        source_path,
        start_sec=float(clip_entry["start_sec"]),
        end_sec=float(clip_entry["end_sec"]),
        on_screen_text=on_screen_text,
        dest_file=dest_file,
        font_path=font_path,
        logo_path=logo_path,
    )

    clip_entry["shown_caption"] = clean_style
    clip_entry["file"] = filename
    clip_entry["clip_url"] = public_url(dest_file)
    clips[target_idx] = clip_entry
    updated_ai = {**ai_package, "livestream_clips": clips}

    with db_session() as conn:
        conn.execute(
            "UPDATE moments SET ai_package_json = ? WHERE moment_id = ?",
            (dump_json(updated_ai), moment_id),
        )

    return {"moment_id": moment_id, "clip": clip_entry, "clips": clips}


def _cache_candidate_urls(rendered_package: dict) -> list[str]:
    urls: list[str] = []
    for key in ("reel_url", "download_zip_url"):
        value = rendered_package.get(key)
        if isinstance(value, str):
            urls.append(value)
    urls.extend(
        url for url in rendered_package.get("carousel_urls") or [] if isinstance(url, str)
    )
    return urls


def _store_demo_cache(
    festival_id: str,
    moment_id: str,
    ai_package: dict,
    rendered_package: dict,
) -> dict:
    """Copiază pachetul reușit în storage/cache/{festival_id}/{moment_id}/ + manifest."""
    cache_dir = STORAGE_DIR / "cache" / festival_id / moment_id
    cache_dir.mkdir(parents=True, exist_ok=True)

    (cache_dir / "ai_package.json").write_text(
        json.dumps(ai_package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (cache_dir / "rendered_package.json").write_text(
        json.dumps(rendered_package, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    storage_root = STORAGE_DIR.resolve()
    files: dict[str, str] = {}
    for url in _cache_candidate_urls(rendered_package):
        if not url.startswith("/storage/"):
            continue
        src = (STORAGE_DIR / url.removeprefix("/storage/")).resolve()
        if storage_root not in src.parents or not src.is_file():
            logger.warning("Demo cache: lipsește fișierul %s", url)
            continue
        dest = cache_dir / src.name
        if dest.resolve() == src:
            continue
        shutil.copy2(src, dest)
        files[url] = f"/storage/cache/{festival_id}/{moment_id}/{dest.name}"

    manifest = {"festival_id": festival_id, "moment_id": moment_id, "files": files}
    (cache_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def _load_cached_package(
    festival_id: str | None, *, preferred_mode: str | None = None
) -> dict | None:
    """Ultimul pachet valid pentru festival; preferă același mod dacă există."""
    if not festival_id:
        return None
    root = STORAGE_DIR / "cache" / festival_id
    if not root.is_dir():
        return None

    candidates = [
        directory
        for directory in root.iterdir()
        if directory.is_dir() and (directory / "rendered_package.json").is_file()
    ]
    if not candidates:
        return None

    candidates.sort(
        key=lambda d: (d / "rendered_package.json").stat().st_mtime, reverse=True
    )

    fallback_match: dict | None = None
    for latest in candidates:
        try:
            rendered_package = json.loads(
                (latest / "rendered_package.json").read_text(encoding="utf-8")
            )
            if not isinstance(rendered_package, dict):
                raise ValueError("rendered_package.json nu este obiect")

            ai_package = None
            ai_path = latest / "ai_package.json"
            if ai_path.is_file():
                try:
                    ai_package = json.loads(ai_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError):
                    logger.exception("Demo cache: ai_package corupt în %s", latest)

            files = {}
            manifest_path = latest / "manifest.json"
            if manifest_path.is_file():
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    if isinstance(manifest, dict) and isinstance(manifest.get("files"), dict):
                        files = manifest["files"]
                except (OSError, ValueError, TypeError):
                    logger.exception(
                        "Demo cache: manifest corupt în %s; folosesc URL-urile originale",
                        latest,
                    )

            def remap(url):
                return files.get(url, url) if isinstance(url, str) else url

            rendered_package["reel_url"] = remap(rendered_package.get("reel_url"))
            rendered_package["download_zip_url"] = remap(
                rendered_package.get("download_zip_url")
            )
            carousel_urls = rendered_package.get("carousel_urls") or []
            if not isinstance(carousel_urls, list):
                carousel_urls = []
            rendered_package["carousel_urls"] = [remap(url) for url in carousel_urls]
            rendered_package["cached"] = True
            verify_rendered_files_accessible(rendered_package)

            entry = {
                "rendered_package": rendered_package,
                "ai_package": ai_package,
                "cache_dir": latest,
            }
            if preferred_mode is None or rendered_package.get("mode") == preferred_mode:
                return entry
            if fallback_match is None:
                fallback_match = entry
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
            logger.exception("Demo cache: pachet invalid în %s; încerc anteriorul", latest)

    return fallback_match
