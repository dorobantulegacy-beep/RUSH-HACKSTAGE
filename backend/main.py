"""RUSH API — punctul de intrare FastAPI (Omul 3).

Rulare, din folderul backend/:
    uvicorn main:app --reload --port 8000
"""
import logging
import os
import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api import chat, feed, festivals, moments
from api.openapi import build_openapi
from db.connection import db_session, init_db, recover_stuck_moments
from paths import STORAGE_DIR, ensure_storage

logger = logging.getLogger("rush.main")

_OCTET = r"(?:25[0-5]|2[0-4]\d|1?\d?\d)"
LAN_ORIGIN_REGEX = (
    r"http://(?:localhost|127\.0\.0\.1"
    rf"|10\.{_OCTET}\.{_OCTET}\.{_OCTET}"
    rf"|192\.168\.{_OCTET}\.{_OCTET}"
    rf"|172\.(?:1[6-9]|2\d|3[01])\.{_OCTET}\.{_OCTET})"
    r"(?::\d{1,5})?"
)
MAX_JSON_BODY_BYTES = 2 * 1024 * 1024
_EXPLICIT_ORIGIN_RE = re.compile(r"^https?://[a-zA-Z0-9.-]+(?::\d{1,5})?$")


def _parse_extra_cors_origins(raw: str | None) -> list[str]:
    """Parsează origini CORS explicite din RUSH_CORS_ORIGINS (fără wildcard '*')."""
    if not raw:
        return []
    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if origin and _EXPLICIT_ORIGIN_RE.match(origin) and origin not in origins:
            origins.append(origin)
    return origins


CORS_ALLOW_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    *_parse_extra_cors_origins(os.environ.get("RUSH_CORS_ORIGINS")),
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_storage()
    init_db()
    recover_stuck_moments()
    yield


app = FastAPI(
    title="RUSH API",
    version="0.1.0",
    description=(
        "Backend RUSH (HACKSTAGE) — festivaluri, momente, pipeline AI/media, "
        "For You și chat. Izolare multi-tenant după festival_id."
    ),
    lifespan=lifespan,
)
app.openapi = lambda: build_openapi(app)  # type: ignore[method-assign]


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Format unitar pentru erorile de validare: { detail: str, errors: [...] }."""
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Date invalide.",
            "errors": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Previne expunerea traceback-urilor în răspunsurile HTTP 500."""
    logger.exception("Eroare internă neprinsă pe %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Eroare internă a serverului."},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOW_ORIGINS,
    allow_origin_regex=LAN_ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "Content-Range", "Accept-Ranges", "Retry-After"],
)


def _apply_security_headers(request: Request, response) -> None:
    response.headers.setdefault("X-Request-ID", uuid.uuid4().hex[:12])
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    if request.url.path.startswith("/storage/"):
        # Blochează scripturile în SVG/HTML servit direct din storage.
        response.headers.setdefault(
            "Content-Security-Policy", "default-src 'none'; sandbox"
        )
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # Protecție DoS: limitează body-urile JSON/non-multipart pe /api/ la MAX_JSON_BODY_BYTES.
    content_type = (request.headers.get("content-type") or "").lower()
    if (
        request.url.path.startswith("/api/")
        and request.method in ("POST", "PUT", "PATCH")
        and not content_type.startswith("multipart/")
    ):
        raw_cl = request.headers.get("content-length")
        if raw_cl is not None:
            try:
                if int(raw_cl) > MAX_JSON_BODY_BYTES:
                    resp = JSONResponse(
                        status_code=413,
                        content={"detail": "Corpul cererii depășește limita de 2 MB."},
                    )
                    _apply_security_headers(request, resp)
                    return resp
            except ValueError:
                resp = JSONResponse(
                    status_code=400,
                    content={"detail": "Header Content-Length invalid."},
                )
                _apply_security_headers(request, resp)
                return resp
        else:
            body = await request.body()
            if len(body) > MAX_JSON_BODY_BYTES:
                resp = JSONResponse(
                    status_code=413,
                    content={"detail": "Corpul cererii depășește limita de 2 MB."},
                )
                _apply_security_headers(request, resp)
                return resp

    response = await call_next(request)
    _apply_security_headers(request, response)
    return response

app.include_router(festivals.router)
app.include_router(moments.router)
app.include_router(feed.router)
app.include_router(chat.router)

ensure_storage()
# /storage cu Range (Starlette servește 206 Partial Content pentru seek video); follow_symlink=False.
app.mount(
    "/storage",
    StaticFiles(directory=str(STORAGE_DIR), follow_symlink=False),
    name="storage",
)


@app.get("/api/health", tags=["health"])
def health():
    try:
        with db_session() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception as exc:
        logger.exception("Health check: baza de date este indisponibilă")
        raise HTTPException(status_code=503, detail="Baza de date este indisponibilă.") from exc
    return {"status": "ok", "db": "ok"}


@app.get("/api/ai/status", tags=["health"])
def ai_status():
    """Expune configurația motorului AI calibrat (model, Vertex AI, scorer foto, playbook)."""
    import json
    from pathlib import Path

    ai_mode = os.environ.get("RUSH_AI_MODE", "gemini").strip().lower()
    info: dict = {
        "ai_mode": ai_mode,
        "model": os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
        "fallback_model": os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-flash-latest"),
        "vertex_ai": False,
        "project": os.environ.get("GOOGLE_CLOUD_PROJECT") or None,
        "calibrated_profiles": [],
        "photo_scorer": {"loaded": False},
        "playbook": {"loaded": False},
        "supported_raw_formats": [".arw", ".dng", ".tif", ".tiff", ".bmp"],
        "features": {
            "burst_prefilter": True,
            "photo_scorer": False,
            "hype_detector": True,
            "livestream_clips": True,
            "beach_please_playbook": False,
        },
    }
    try:
        from ai_engine.client import (
            get_fallback_model_name,
            get_model_name,
            use_vertex_ai,
        )
        from ai_engine.data_artifacts import load_photo_scorer, load_playbook

        info["model"] = get_model_name()
        info["fallback_model"] = get_fallback_model_name()
        info["vertex_ai"] = use_vertex_ai()

        scorer = load_photo_scorer()
        if scorer is not None:
            scorer_path = Path(__file__).resolve().parent / "ai_engine" / "data" / "photo_scorer.json"
            raw_scorer = json.loads(scorer_path.read_text(encoding="utf-8")) if scorer_path.is_file() else {}
            info["photo_scorer"] = {
                "loaded": True,
                "version": raw_scorer.get("version", 1),
                "algorithm": raw_scorer.get("algorithm", "regularized_logistic_numpy"),
                "fit_examples": raw_scorer.get("fit_examples") or {},
                "feature_count": len(raw_scorer.get("features") or []),
            }
            info["features"]["photo_scorer"] = True

        playbook = load_playbook()
        if isinstance(playbook, dict) and playbook:
            video_pb = playbook.get("video_playbook") if isinstance(playbook.get("video_playbook"), dict) else {}
            info["playbook"] = {
                "loaded": True,
                "festival": "BEACH, PLEASE!",
                "photo_caption_examples": len(playbook.get("photo_caption_examples") or []),
                "video_caption_examples": len(video_pb.get("caption_examples") or []),
                "mean_reel_duration_sec": video_pb.get("mean_reel_duration_sec"),
                "mean_shot_duration_sec": video_pb.get("mean_shot_duration_sec"),
                "mean_cuts_per_reel": video_pb.get("mean_cuts_per_reel"),
            }
            info["features"]["beach_please_playbook"] = True
            info["calibrated_profiles"].append("beach-please")
    except Exception as exc:
        logger.warning("Nu am putut inspecta complet ai_engine: %s", exc)
    return info
