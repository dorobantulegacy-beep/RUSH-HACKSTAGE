"""Utilitare comune rutelor API."""
import json
import re
import unicodedata
import uuid
from pathlib import Path

from fastapi import HTTPException

_SECRET_RE = re.compile(
    r"(?:AQ\.[A-Za-z0-9._-]{12,}|AIza[A-Za-z0-9_-]{16,}|Bearer\s+[A-Za-z0-9._-]{12,})"
)


def has_control_chars(value: str, *, allow_newlines: bool = False) -> bool:
    for ch in value:
        code = ord(ch)
        if code == 0 or code == 127:
            return True
        if code < 32 and not (allow_newlines and ch in ("\n", "\r", "\t")):
            return True
    return False


def sanitize_error_detail(exc: Exception | str, *, max_len: int = 400) -> str:
    """Curăță posibile chei/token-uri și limitează lungimea mesajelor de eroare."""
    text = _SECRET_RE.sub("[REDACTED]", str(exc)).strip()
    if not text:
        return "Eroare internă la procesare."
    if len(text) > max_len:
        return text[: max_len - 1].rstrip() + "…"
    return text


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value or "item"


def row_to_dict(row) -> dict | None:
    return dict(row) if row is not None else None


def load_json(raw, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def dump_json(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def require_festival(conn, festival_id: str):
    row = conn.execute(
        "SELECT * FROM festivals WHERE festival_id = ?", (festival_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Festivalul '{festival_id}' nu există.")
    return row


def require_moment(conn, moment_id: str):
    row = conn.execute(
        "SELECT * FROM moments WHERE moment_id = ?", (moment_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Momentul '{moment_id}' nu există.")
    return row


def require_channel(conn, channel_id: str):
    row = conn.execute(
        "SELECT * FROM chat_channels WHERE channel_id = ?", (channel_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Canalul '{channel_id}' nu există.")
    return row


def brand_profile(conn, festival_id: str) -> dict:
    f = require_festival(conn, festival_id)
    return {
        "festival_id": f["festival_id"],
        "name": f["name"],
        "edition": f["edition"],
        "location": f["location"],
        "primary_color": f["primary_color"],
        "secondary_color": f["secondary_color"] if "secondary_color" in f.keys() else "#F4F4F6",
        "font_family": f["font_family"],
        "logo_path": f["logo_path"],
        "visual_preset": f["visual_preset"],
        "tone_of_voice": f["tone_of_voice"],
        "mandatory_hashtags": load_json(f["mandatory_hashtags_json"], []),
        "watermark_position": f["watermark_position"],
        "ai_style_notes": f["ai_style_notes"],
    }


async def save_upload(
    file,
    dest: Path,
    max_bytes: int,
    *,
    limit_detail: str | None = None,
) -> int:
    """Scrie un UploadFile pe disc în bucăți și impune limita de mărime."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with dest.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    if limit_detail is not None:
                        detail = limit_detail
                    elif max_bytes >= 1024 * 1024:
                        detail = f"Fișierul depășește limita de {max_bytes // (1024 * 1024)} MB."
                    else:
                        detail = f"Fișierul depășește limita de {max_bytes} bytes."
                    raise HTTPException(status_code=413, detail=detail)
                out.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return size
