import sqlite3

import pytest

from api.moments import _delete_public_file
from db.connection import db_session
from db.seed import seed
from paths import STORAGE_DIR


def _counts():
    with db_session() as conn:
        festivals = conn.execute("SELECT COUNT(*) FROM festivals").fetchone()[0]
        channels = conn.execute("SELECT COUNT(*) FROM chat_channels").fetchone()[0]
    return festivals, channels


def test_seed_is_idempotent(client):
    before = _counts()
    seed()
    assert _counts() == before
    assert before[0] >= 3
    assert before[1] >= 12


def test_status_check_constraint(client, make_moment):
    moment = make_moment()
    with pytest.raises(sqlite3.IntegrityError):
        with db_session() as conn:
            conn.execute(
                "UPDATE moments SET status = 'invalid' WHERE moment_id = ?",
                (moment["moment_id"],),
            )


def test_foreign_key_cascade_on_moment_delete(client, make_moment, upload_asset):
    moment = make_moment()
    upload_asset(moment["moment_id"])

    with db_session() as conn:
        conn.execute("DELETE FROM moments WHERE moment_id = ?", (moment["moment_id"],))
        remaining = conn.execute(
            "SELECT COUNT(*) FROM assets WHERE moment_id = ?", (moment["moment_id"],)
        ).fetchone()[0]

    assert remaining == 0


def test_delete_public_file_does_not_escape_storage(tmp_path):
    outside = STORAGE_DIR.parent / "outside-test.txt"
    outside.write_text("nu sterge", encoding="utf-8")
    try:
        _delete_public_file(str(outside))
        _delete_public_file("/storage/../outside-test.txt")
        assert outside.exists()
    finally:
        outside.unlink(missing_ok=True)
