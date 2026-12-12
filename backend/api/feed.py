"""Rute For You (endpoint-urile 13–16 din plan §4)."""
from collections import defaultdict
import logging
from typing import Literal
from urllib.parse import unquote, urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from api.auth import require_festival_access
from api.common import (
    dump_json,
    has_control_chars as _has_control_chars,
    load_json,
    new_id,
    require_moment,
    row_to_dict,
)
from db.connection import get_db

logger = logging.getLogger("rush.feed")

router = APIRouter(prefix="/api/feed", tags=["feed"])

VALID_FORMATS = {"reel", "carousel"}
VALID_SORTS = {"recent", "fastest", "liked"}
SAFE_URL_PREFIXES = ("/", "http://", "https://")

# rowid = ordinea reală de inserare (created_at are rezoluție de 1 secundă).
ORDER_BY = {
    "recent": "p.created_at DESC, p.rowid DESC",
    # NULL-urile (fără timp măsurat) la final, nu primele.
    "fastest": "p.turnaround_sec IS NULL, p.turnaround_sec ASC, p.rowid DESC",
    "liked": "p.likes DESC, p.rowid DESC",
}


def _strip_required(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("nu poate fi gol")
    if _has_control_chars(value, allow_newlines=True):
        raise ValueError("conține caractere de control invalide")
    return value


def _strip_single_line(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("nu poate fi gol")
    if _has_control_chars(value, allow_newlines=False):
        raise ValueError("nu poate conține caractere de control sau linii noi")
    return value


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if _has_control_chars(value, allow_newlines=True):
        raise ValueError("conține caractere de control invalide")
    return value


def _strip_optional_single_line(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if _has_control_chars(value, allow_newlines=False):
        raise ValueError("nu poate conține caractere de control sau linii noi")
    return value


def _validate_safe_url(value: str | None) -> str | None:
    if value is None:
        return None
    if _has_control_chars(value, allow_newlines=False) or "\\" in value:
        raise ValueError("URL conține caractere invalide")
    lower = value.lower()
    if not lower.startswith(SAFE_URL_PREFIXES) or lower.startswith("//"):
        raise ValueError("URL invalid; accept doar căi relative ('/...') sau http(s)://")
    if lower.startswith(("http://", "https://")):
        parsed = urlparse(value)
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("URL http(s) invalid (port invalid)") from exc
        if not parsed.hostname:
            raise ValueError("URL http(s) invalid (lipsește host-ul)")
    else:
        # Cale relativă: decodare iterativă (prinde și dublu-encoding '%252e%252e' / '%255c' / '%2500')
        raw_path = value.split("?")[0].split("#")[0]
        if raw_path == "/":
            raise ValueError("URL relativ invalid (cale goală)")
        decoded_path = raw_path
        for _ in range(3):
            next_decoded = unquote(decoded_path)
            if next_decoded == decoded_path:
                break
            decoded_path = next_decoded
        if (
            decoded_path == "/"
            or _has_control_chars(decoded_path, allow_newlines=False)
            or "\\" in decoded_path
            or ".." in decoded_path.split("/")
        ):
            raise ValueError("URL relativ invalid (path traversal sau caractere de control)")
    return value


class FeedPostCreate(BaseModel):
    moment_id: str = Field(min_length=1, max_length=64)
    format: Literal["reel", "carousel"] = "reel"
    media_url: str = Field(min_length=1, max_length=1000)
    cover_url: str | None = Field(default=None, max_length=1000)
    headline: str | None = Field(default=None, max_length=300)
    caption: str | None = Field(default=None, max_length=5000)
    hashtags: list[str] = Field(default_factory=list, max_length=30)
    turnaround_sec: float | None = Field(default=None, ge=0, le=86400, allow_inf_nan=False)

    _req = field_validator("moment_id", "media_url")(_strip_single_line)
    _opt_single = field_validator("cover_url", "headline")(_strip_optional_single_line)
    _opt_multi = field_validator("caption")(_strip_optional)

    @field_validator("media_url", "cover_url")
    @classmethod
    def _safe_url(cls, value: str | None) -> str | None:
        return _validate_safe_url(value)

    @field_validator("hashtags", mode="before")
    @classmethod
    def _none_hashtags_to_list(cls, value):
        return [] if value is None else value

    @field_validator("hashtags")
    @classmethod
    def _clean_hashtags(cls, tags: list[str]) -> list[str]:
        clean: list[str] = []
        seen: set[str] = set()
        for tag in tags:
            tag = tag.strip()
            if not tag:
                continue
            if _has_control_chars(tag, allow_newlines=False):
                raise ValueError("hashtag conține caractere de control invalide")
            if len(tag) > 100:
                raise ValueError("hashtag prea lung (max 100)")
            key = tag.lower()
            if key not in seen:
                seen.add(key)
                clean.append(tag)
        return clean


class CommentCreate(BaseModel):
    author: str = Field(min_length=1, max_length=120)
    festival_tag: str | None = Field(default=None, max_length=120)
    text: str = Field(min_length=1, max_length=2000)

    _author = field_validator("author")(_strip_single_line)
    _text = field_validator("text")(_strip_required)
    _tag = field_validator("festival_tag")(_strip_optional_single_line)


def _post_dict(row, comments: list[dict] | None = None) -> dict:
    result = row_to_dict(row)
    result["hashtags"] = load_json(result.get("hashtags_json"), [])
    if comments is not None:
        result["comments"] = comments
        result["comments_count"] = len(comments)
    return result


def _load_comments_by_post(db, post_ids: list[str]) -> dict[str, list[dict]]:
    """Încarcă comentariile pentru toate postările într-un singur query (fără N+1)."""
    if not post_ids:
        return {}
    placeholders = ",".join("?" for _ in post_ids)
    rows = db.execute(
        f"""
        SELECT * FROM feed_comments
        WHERE post_id IN ({placeholders})
        ORDER BY rowid ASC
        """,
        post_ids,
    ).fetchall()
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        item = row_to_dict(row)
        grouped[item["post_id"]].append(item)
    return grouped


@router.get("", summary="Postările For You + clasament pe festivaluri (#13)")
def list_feed(
    festival_id: str | None = None,
    fmt: str | None = Query(default=None, alias="format"),
    sort: str = "recent",
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db=Depends(get_db),
):
    conditions: list[str] = []
    params: list = []
    clean_festival = festival_id.strip() if festival_id is not None else None
    if clean_festival:
        conditions.append("p.festival_id = ?")
        params.append(clean_festival)
    if fmt:
        if fmt not in VALID_FORMATS:
            raise HTTPException(status_code=422, detail=f"Format invalid: '{fmt}'.")
        conditions.append("p.format = ?")
        params.append(fmt)
    order = ORDER_BY.get(sort)
    if order is None:
        raise HTTPException(status_code=422, detail=f"sort invalid: '{sort}'.")

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = db.execute(
        f"""
        SELECT p.*,
               f.name AS festival_name,
               f.primary_color AS festival_color,
               f.logo_path AS festival_logo,
               m.artist_name,
               m.stage_name
        FROM feed_posts p
        JOIN festivals f ON f.festival_id = p.festival_id
        LEFT JOIN moments m ON m.moment_id = p.moment_id
        {where}
        ORDER BY {order}
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    comments_map = _load_comments_by_post(db, [row["post_id"] for row in rows])

    # Clasament pe festivaluri (plan §1 #4 + §4 #13):
    # - sort=fastest -> clasament viteză (cel mai rapid timp primul)
    # - sort=recent/liked -> clasament aprecieri (cele mai multe like-uri primele)
    board_order = (
        "best_turnaround_sec IS NULL, best_turnaround_sec ASC, total_likes DESC, p.festival_id ASC"
        if sort == "fastest"
        else "total_likes DESC, best_turnaround_sec IS NULL, best_turnaround_sec ASC, p.festival_id ASC"
    )
    board = db.execute(
        f"""
        SELECT p.festival_id, f.name AS festival_name,
               f.primary_color AS festival_color,
               f.logo_path AS festival_logo,
               COUNT(*) AS posts_count,
               COALESCE(SUM(p.likes), 0) AS total_likes,
               MIN(p.turnaround_sec) AS best_turnaround_sec,
               ROUND(AVG(p.turnaround_sec), 2) AS avg_turnaround_sec
        FROM feed_posts p
        JOIN festivals f ON f.festival_id = p.festival_id
        {where}
        GROUP BY p.festival_id
        ORDER BY {board_order}
        """,
        params,
    ).fetchall()

    return {
        "posts": [_post_dict(row, comments_map.get(row["post_id"], [])) for row in rows],
        "leaderboard": [row_to_dict(row) for row in board],
    }


@router.post("", status_code=201, summary="Publică un moment aprobat în For You (#14)")
def publish_post(body: FeedPostCreate, request: Request, db=Depends(get_db)):
    moment = require_moment(db, body.moment_id)
    require_festival_access(db, moment["festival_id"], request)
    if moment["status"] != "ready":
        raise HTTPException(
            status_code=409,
            detail=(
                "Doar momentele aprobate (status='ready') pot fi publicate în For You "
                f"(status curent: '{moment['status']}')."
            ),
        )
    turnaround = body.turnaround_sec
    if turnaround is None:
        turnaround = moment["processing_time_sec"]

    post_id = new_id("post")
    # festival_id derivat din moment, niciodată din body (multi-tenant).
    db.execute(
        """
        INSERT INTO feed_posts (post_id, festival_id, moment_id, format, media_url, cover_url,
                                headline, caption, hashtags_json, turnaround_sec)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            post_id,
            moment["festival_id"],
            body.moment_id,
            body.format,
            body.media_url,
            body.cover_url,
            body.headline,
            body.caption,
            dump_json(body.hashtags),
            turnaround,
        ),
    )
    post = db.execute(
        """
        SELECT p.*,
               f.name AS festival_name,
               f.primary_color AS festival_color,
               f.logo_path AS festival_logo,
               m.artist_name,
               m.stage_name
        FROM feed_posts p
        JOIN festivals f ON f.festival_id = p.festival_id
        LEFT JOIN moments m ON m.moment_id = p.moment_id
        WHERE p.post_id = ?
        """,
        (post_id,),
    ).fetchone()
    logger.info(
        "Feed post published: post_id=%s festival_id=%s moment_id=%s format=%s",
        post_id,
        moment["festival_id"],
        body.moment_id,
        body.format,
    )
    return {"post": _post_dict(post, [])}


@router.post("/{post_id}/like", summary="Like persistent (#15)")
def like_post(post_id: str, db=Depends(get_db)):
    # Increment atomic într-un singur statement (fără read-then-write race).
    row = db.execute(
        "UPDATE feed_posts SET likes = likes + 1 WHERE post_id = ? RETURNING likes",
        (post_id,),
    ).fetchone()
    if row is None:
        logger.warning("Like pe postare inexistentă: post_id=%s", post_id)
        raise HTTPException(status_code=404, detail=f"Postarea '{post_id}' nu există.")
    return {"post_id": post_id, "likes": row["likes"]}


@router.post("/{post_id}/comments", status_code=201, summary="Adaugă comentariu (#16)")
def add_comment(post_id: str, body: CommentCreate, db=Depends(get_db)):
    post = db.execute("SELECT 1 FROM feed_posts WHERE post_id = ?", (post_id,)).fetchone()
    if post is None:
        logger.warning("Comentariu pe postare inexistentă: post_id=%s", post_id)
        raise HTTPException(status_code=404, detail=f"Postarea '{post_id}' nu există.")

    comment_id = new_id("comment")
    db.execute(
        "INSERT INTO feed_comments (comment_id, post_id, author, festival_tag, text) VALUES (?, ?, ?, ?, ?)",
        (comment_id, post_id, body.author, body.festival_tag, body.text),
    )
    comment = db.execute("SELECT * FROM feed_comments WHERE comment_id = ?", (comment_id,)).fetchone()
    logger.info("Feed comment added: comment_id=%s post_id=%s", comment_id, post_id)
    return {"comment": row_to_dict(comment)}
