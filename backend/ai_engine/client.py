"""Google Gemini API client wrapper using the official google-genai SDK.

Supports Vertex AI with ADC and Google AI Studio.
Uses Flash models (default: gemini-3.8-flash),
strict Pydantic structured outputs (response_schema), and inline bytes via
types.Part.from_bytes to avoid Files API polling latency.
"""

from __future__ import annotations

import io
import logging
import mimetypes
import os
import time
from pathlib import Path
from typing import Any, TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from .photo_features import load_photo

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "gemini-3.8-flash"
FALLBACK_MODEL = "gemini-flash-latest"
RETIRED_MODELS = {"gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"}

# Load backend/.env and repo root .env if present
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env")
load_dotenv(_BACKEND_DIR.parent / ".env")


def get_model_name() -> str:
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if model in RETIRED_MODELS:
        logger.warning(
            "GEMINI_MODEL=%s is retired/redirected; switching to %s",
            model,
            DEFAULT_MODEL,
        )
        return DEFAULT_MODEL
    return model


def get_fallback_model_name() -> str:
    return (
        os.getenv("GEMINI_FALLBACK_MODEL", FALLBACK_MODEL).strip()
        or FALLBACK_MODEL
    )


def use_vertex_ai() -> bool:
    return os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def get_gemini_client(api_key: str | None = None) -> genai.Client:
    if use_vertex_ai():
        project = (os.getenv("GOOGLE_CLOUD_PROJECT") or "").strip()
        location = (os.getenv("GOOGLE_CLOUD_LOCATION") or "global").strip()
        if not project:
            raise RuntimeError(
                "GOOGLE_CLOUD_PROJECT lipsește din backend/.env pentru modul Vertex AI (ADC)."
            )
        return genai.Client(
            vertexai=True,
            project=project,
            location=location,
        )

    key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or key == "your_aistudio_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY lipsește din .env. Revendică creditele Google AI Ultra în "
            "https://aistudio.google.com și setează GEMINI_API_KEY în backend/.env."
        )
    return genai.Client(api_key=key)


def make_image_part(path: str | Path, max_dim: int = 1024) -> types.Part:
    """Loads an image and ensures it is at most max_dim px JPEG for fast multimodal upload."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Imaginea nu există: {p}")

    with load_photo(p, max_dim) as image:
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=85, optimize=True)
    return types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")


def make_video_part(
    path: str | Path,
    max_mb: float = 19.5,
) -> types.Part:
    """Loads a 480p proxy video (<20MB) as inline Part.from_bytes with zero Files API wait."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Videoclipul nu există: {p}")

    size_bytes = p.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    if size_mb > max_mb:
        raise ValueError(
            f"Proxy video prea mare ({size_mb:.1f} MB > {max_mb} MB) pentru inline Part.from_bytes: {p.name}. "
            "Generează întâi proxy 480p (-b:v 500k, audio 96k)."
        )

    mime_type, _ = mimetypes.guess_type(str(p))
    if not mime_type or not mime_type.startswith("video/"):
        mime_type = "video/mp4"

    return types.Part.from_bytes(data=p.read_bytes(), mime_type=mime_type)


def _vertex_response_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Use inclusive bounds in the Vertex request and validate locally with the model."""
    schema = model.model_json_schema()

    def normalize(node: Any) -> None:
        if isinstance(node, dict):
            lower = node.get("exclusiveMinimum")
            if isinstance(lower, (int, float)):
                node["minimum"] = max(lower, node.get("minimum", lower))
                del node["exclusiveMinimum"]
            for value in node.values():
                normalize(value)
        elif isinstance(node, list):
            for value in node:
                normalize(value)

    normalize(schema)
    return schema


def generate_structured(
    *,
    contents: list[Any],
    response_schema: type[T],
    system_instruction: str,
    temperature: float = 0.25,
    thinking_level: str | None = "LOW",
    client: genai.Client | None = None,
    model: str | None = None,
    max_retries: int = 2,
) -> T:
    """Calls Gemini with strict Pydantic response_schema and resilient retry/model fallback."""
    active_client = client or get_gemini_client()
    primary_model = model or get_model_name()
    fallback_model = get_fallback_model_name()
    models_to_try = [primary_model]
    if fallback_model and fallback_model != primary_model:
        models_to_try.append(fallback_model)

    thinking_cfg = (
        types.ThinkingConfig(thinking_level=thinking_level)
        if thinking_level
        else None
    )

    wire_schema = (
        _vertex_response_schema(response_schema)
        if getattr(active_client, "vertexai", False)
        else response_schema
    )
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
        response_mime_type="application/json",
        response_schema=wire_schema,
        thinking_config=thinking_cfg,
    )

    last_error: Exception | None = None

    for candidate_model in models_to_try:
        for attempt in range(max_retries + 1):
            try:
                response = active_client.models.generate_content(
                    model=candidate_model,
                    contents=contents,
                    config=config,
                )

                # Prefer SDK parsed Pydantic instance when available
                parsed = getattr(response, "parsed", None)
                if isinstance(parsed, response_schema):
                    return parsed
                if isinstance(parsed, dict):
                    return response_schema.model_validate(parsed)

                raw_text = (response.text or "").strip()
                if not raw_text:
                    raise ValueError("Gemini a returnat un răspuns JSON gol.")
                return response_schema.model_validate_json(raw_text)

            except genai_errors.APIError as exc:
                last_error = exc
                status = getattr(exc, "code", None)
                if status == 404:
                    logger.warning(
                        "Model %s indisponibil (404), trecem la fallback.",
                        candidate_model,
                    )
                    break
                if status in (429, 500, 502, 503, 504) and attempt < max_retries:
                    delay = 1.2 * (attempt + 1)
                    logger.warning(
                        "Eroare tranzitorie Gemini (%s), reîncercare în %.1fs...",
                        status,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                raise
            except Exception as exc:
                last_error = exc
                if attempt < max_retries:
                    time.sleep(0.8 * (attempt + 1))
                    continue
                raise

    raise RuntimeError(
        f"Apelul Gemini a eșuat pe toate modelele ({models_to_try}): {last_error}"
    )
