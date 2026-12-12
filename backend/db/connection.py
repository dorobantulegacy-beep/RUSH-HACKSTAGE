"""Conexiune SQLite + inițializarea schemei."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("RUSH_DB_PATH") or (BASE_DIR / "rush.db"))
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection() -> sqlite3.Connection:
    # check_same_thread=False: conexiunea per-request poate fi creată în threadpool-ul
    # FastAPI și folosită în event loop-ul endpoint-ului async (accesul rămâne serial).
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def db_session():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db():
    """Dependency FastAPI: o conexiune per request."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with db_session() as conn:
        # WAL e persistent pe fișierul DB; se setează o singură dată, nu la fiecare request.
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(schema)
        # Migrări ușoare non-distructive pentru DB-uri existente (I1 + metadate frontend O1).
        fest_cols = {row["name"] for row in conn.execute("PRAGMA table_info(festivals)").fetchall()}
        if "password_hash" not in fest_cols:
            conn.execute("ALTER TABLE festivals ADD COLUMN password_hash TEXT")
        if "secondary_color" not in fest_cols:
            conn.execute("ALTER TABLE festivals ADD COLUMN secondary_color TEXT NOT NULL DEFAULT '#F4F4F6'")

        asset_cols = {row["name"] for row in conn.execute("PRAGMA table_info(assets)").fetchall()}
        for col_name, col_def in (
            ("original_name", "TEXT"),
            ("contributor_tag", "TEXT"),
            ("creator_name", "TEXT"),
            ("creator_role", "TEXT"),
            ("location_label", "TEXT"),
            ("latitude", "REAL"),
            ("longitude", "REAL"),
            ("zone_id", "TEXT"),
            ("location_source", "TEXT"),
            ("location_confidence", "REAL"),
            ("captured_at", "TEXT"),
        ):
            if col_name not in asset_cols:
                conn.execute(f"ALTER TABLE assets ADD COLUMN {col_name} {col_def}")


def recover_stuck_moments() -> int:
    """Momentele rămase pe analyzing_ai/rendering_media după un restart trec pe error."""
    with db_session() as conn:
        cursor = conn.execute(
            """
            UPDATE moments
            SET status = 'error',
                error_message = 'Procesarea a fost întreruptă de un restart al serverului.'
            WHERE status IN ('analyzing_ai', 'rendering_media')
            """
        )
        return cursor.rowcount
