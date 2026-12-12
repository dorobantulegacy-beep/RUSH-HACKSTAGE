"""Reset curat al DB-ului + storage, apoi seed.

Rulare, din folderul backend/:
    python -m db.reset
"""
import shutil
from pathlib import Path

from db.connection import DB_PATH, init_db
from db.seed import seed
from paths import STORAGE_DIR, STORAGE_SUBDIRS


def reset() -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{DB_PATH}{suffix}").unlink(missing_ok=True)

    for sub in STORAGE_SUBDIRS:
        directory = STORAGE_DIR / sub
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True, exist_ok=True)

    init_db()
    seed()


if __name__ == "__main__":
    reset()
    print("Reset complet: rush.db recreat, storage curatat, seed rulat.")
