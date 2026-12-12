"""Căi comune ale backend-ului RUSH (Omul 3)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = Path(os.environ.get("RUSH_STORAGE_DIR") or (BASE_DIR / "storage")).resolve()
STORAGE_SUBDIRS = ("raw", "thumbs", "proxies", "rendered", "exports", "cache")


def ensure_storage() -> None:
    for sub in STORAGE_SUBDIRS:
        (STORAGE_DIR / sub).mkdir(parents=True, exist_ok=True)


def public_url(path: Path) -> str:
    """Transformă o cale fizică din storage într-un URL servit la /storage/..."""
    return "/storage/" + path.resolve().relative_to(STORAGE_DIR.resolve()).as_posix()
