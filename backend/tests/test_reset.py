import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_reset_recreates_seed(tmp_path):
    db_path = tmp_path / "reset.db"
    storage_dir = tmp_path / "storage"

    env = os.environ.copy()
    env["RUSH_DB_PATH"] = str(db_path)
    env["RUSH_STORAGE_DIR"] = str(storage_dir)
    env["PYTHONUTF8"] = "1"

    result = subprocess.run(
        [sys.executable, "-m", "db.reset"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    assert "Seed complet" in result.stdout

    connection = sqlite3.connect(db_path)
    try:
        festivals = connection.execute("SELECT COUNT(*) FROM festivals").fetchone()[0]
        channels = connection.execute("SELECT COUNT(*) FROM chat_channels").fetchone()[0]
        moments = connection.execute("SELECT COUNT(*) FROM moments").fetchone()[0]
    finally:
        connection.close()

    assert (festivals, channels, moments) == (3, 12, 0)
    for sub in ("raw", "thumbs", "proxies", "rendered", "exports", "cache"):
        assert (storage_dir / sub).is_dir()
