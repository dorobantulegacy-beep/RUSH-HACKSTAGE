"""Rute Chat (endpoint-urile 17–19 din plan §4)."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from api.auth import require_festival_access
from api.common import (
    has_control_chars as _has_control_chars,
    new_id,
    require_channel,
    row_to_dict,
)
from db.connection import get_db

logger = logging.getLogger("rush.chat")

router = APIRouter(prefix="/api/chat", tags=["chat"])

HEX_COLOR = r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"


class ChatMessageCreate(BaseModel):
    author: str = Field(min_length=1, max_length=120)
    role_or_festival: str | None = Field(default=None, max_length=120)
    accent_color: str | None = Field(default=None, pattern=HEX_COLOR)
    text: str = Field(min_length=1, max_length=2000)
    attachment_label: str | None = Field(default=None, max_length=200)

    @field_validator("accent_color", mode="before")
    @classmethod
    def _clean_color(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("author")
    @classmethod
    def _author(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("nu poate fi gol")
        if _has_control_chars(value, allow_newlines=False):
            raise ValueError("nu poate conține caractere de control sau linii noi")
        return value

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("nu poate fi gol")
        if _has_control_chars(value, allow_newlines=True):
            raise ValueError("conține caractere de control invalide")
        return value

    @field_validator("role_or_festival", "attachment_label")
    @classmethod
    def _optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if _has_control_chars(value, allow_newlines=False):
            raise ValueError("nu poate conține caractere de control sau linii noi")
        return value


@router.get("/channels", summary="Canale festival / inter (#17)")
def list_channels(
    request: Request,
    scope: str = "festival",
    festival_id: str | None = None,
    db=Depends(get_db),
):
    if scope not in ("festival", "inter"):
        raise HTTPException(status_code=422, detail=f"Scope invalid: '{scope}'.")

    if scope == "festival":
        clean_festival = festival_id.strip() if festival_id is not None else ""
        if not clean_festival:
            raise HTTPException(
                status_code=422,
                detail="festival_id este obligatoriu pentru scope=festival.",
            )
        exists = db.execute(
            "SELECT 1 FROM festivals WHERE festival_id = ?", (clean_festival,)
        ).fetchone()
        if exists is None:
            return {"channels": []}
        require_festival_access(db, clean_festival, request)
        rows = db.execute(
            """
            SELECT c.*,
                   COUNT(m.message_id) AS messages_count,
                   MAX(m.created_at) AS last_message_at
            FROM chat_channels c
            LEFT JOIN chat_messages m ON m.channel_id = c.channel_id
            WHERE c.scope = 'festival' AND c.festival_id = ?
            GROUP BY c.channel_id
            ORDER BY c.rowid
            """,
            (clean_festival,),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT c.*,
                   COUNT(m.message_id) AS messages_count,
                   MAX(m.created_at) AS last_message_at
            FROM chat_channels c
            LEFT JOIN chat_messages m ON m.channel_id = c.channel_id
            WHERE c.scope = 'inter'
            GROUP BY c.channel_id
            ORDER BY c.rowid
            """
        ).fetchall()
    return {"channels": [row_to_dict(row) for row in rows]}


@router.get("/channels/{channel_id}/messages", summary="Mesajele canalului, cronologic (#18)")
def list_messages(
    channel_id: str,
    request: Request,
    limit: int = Query(default=200, ge=1, le=1000),
    after_id: str | None = Query(
        default=None,
        description="Returnează doar mesajele mai noi decât message_id dat (polling incremental la 3s).",
    ),
    db=Depends(get_db),
):
    channel = require_channel(db, channel_id)
    if channel["scope"] == "festival":
        if not channel["festival_id"]:
            raise HTTPException(status_code=403, detail="Canal privat fără festival asociat.")
        require_festival_access(db, channel["festival_id"], request)

    clean_after = after_id.strip() if after_id is not None else None
    if clean_after:
        cursor = db.execute(
            "SELECT rowid FROM chat_messages WHERE channel_id = ? AND message_id = ?",
            (channel_id, clean_after),
        ).fetchone()
        if cursor is not None:
            rows = db.execute(
                """
                SELECT * FROM chat_messages
                WHERE channel_id = ? AND rowid > ?
                ORDER BY rowid ASC
                LIMIT ?
                """,
                (channel_id, cursor["rowid"], limit),
            ).fetchall()
            return {"channel_id": channel_id, "messages": [row_to_dict(row) for row in rows]}

    # Ultimele `limit` mesaje, returnate cronologic. rowid = ordinea reală de inserare
    # (created_at are rezoluție de 1s, message_id e aleator).
    rows = db.execute(
        """
        SELECT * FROM (
            SELECT rowid AS _seq, * FROM chat_messages WHERE channel_id = ?
            ORDER BY rowid DESC LIMIT ?
        ) ORDER BY _seq ASC
        """,
        (channel_id, limit),
    ).fetchall()
    messages = []
    for row in rows:
        item = row_to_dict(row)
        item.pop("_seq", None)
        messages.append(item)
    return {"channel_id": channel_id, "messages": messages}


@router.post("/channels/{channel_id}/messages", status_code=201, summary="Trimite mesaj (#19)")
def send_message(channel_id: str, body: ChatMessageCreate, request: Request, db=Depends(get_db)):
    channel = require_channel(db, channel_id)
    if channel["scope"] == "festival":
        if not channel["festival_id"]:
            raise HTTPException(status_code=403, detail="Canal privat fără festival asociat.")
        require_festival_access(db, channel["festival_id"], request)
    message_id = new_id("msg")
    db.execute(
        """
        INSERT INTO chat_messages (message_id, channel_id, author, role_or_festival,
                                   accent_color, text, attachment_label)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            message_id,
            channel_id,
            body.author,
            body.role_or_festival,
            body.accent_color,
            body.text,
            body.attachment_label,
        ),
    )
    message = db.execute("SELECT * FROM chat_messages WHERE message_id = ?", (message_id,)).fetchone()
    logger.info("Chat message sent: message_id=%s channel_id=%s", message_id, channel_id)
    return {"message": row_to_dict(message)}
