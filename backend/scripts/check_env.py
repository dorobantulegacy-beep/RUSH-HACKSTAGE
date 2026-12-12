"""Preflight mediu & LAN pentru ziua de demo RUSH (TASKS G5, G6, G7).

Rulează din rădăcina repo-ului sau din backend/:
    python backend/scripts/check_env.py
"""
from __future__ import annotations

import argparse
import importlib.metadata
import os
import shutil
import socket
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _pkg_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def _find_tool(tool: str) -> tuple[str | None, bool]:
    """Caută binarul în PATH-ul curent, iar pe Windows verifică și PATH-ul din Registry."""
    direct = shutil.which(tool)
    if direct:
        return direct, True
    if sys.platform == "win32":
        try:
            import winreg

            extra: list[str] = []
            for hive, subkey in (
                (winreg.HKEY_CURRENT_USER, r"Environment"),
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        val, _ = winreg.QueryValueEx(key, "Path")
                        if val:
                            extra.append(os.path.expandvars(val))
                except OSError:
                    pass
            if extra:
                found = shutil.which(tool, path=os.pathsep.join(extra))
                if found:
                    return found, False
        except Exception:
            pass
    return None, False


def _env_file_has_key(env_path: Path, key_name: str) -> bool:
    if not env_path.is_file():
        return False
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key_name and v.strip().strip('"').strip("'"):
            return True
    return False


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Preflight mediu & LAN pentru demo RUSH.")
    parser.add_argument("--port", type=int, default=8000, help="Portul backend-ului FastAPI (implicit 8000)")
    args = parser.parse_args()

    print("=== RUSH Backend — Verificare mediu (Omul 3) ===\n")

    py_ok = sys.version_info >= (3, 11)
    print(f"[{'OK' if py_ok else 'FAIL'}] Python: {sys.version.split()[0]} (cerut >= 3.11)")
    print(f"[OK]   SQLite: {sqlite3.sqlite_version}")

    print("\n--- Pachete Python ---")
    missing_core = []
    for pkg, required in (
        ("fastapi", True),
        ("uvicorn", True),
        ("starlette", True),
        ("python-multipart", True),
        ("Pillow", True),
        ("google-genai", False),
        ("pytest", False),
        ("httpx", False),
    ):
        ver = _pkg_version(pkg)
        if ver:
            print(f"[OK]   {pkg}: {ver}")
        else:
            tag = "FAIL" if required else "WARN"
            note = " (OBLIGATORIU)" if required else " (opțional / necesar pentru O4 sau teste)"
            print(f"[{tag}] {pkg}: lipsă{note}")
            if required:
                missing_core.append(pkg)

    print("\n--- Binare media (necesare pentru Omul 4) ---")
    for tool in ("ffmpeg", "ffprobe"):
        path, in_proc_path = _find_tool(tool)
        if path and in_proc_path:
            print(f"[OK]   {tool}: {path}")
        elif path:
            print(f"[OK]   {tool}: {path} (în User PATH — deschide terminal nou sau folosește start_demo.ps1)")
        else:
            print(f"[WARN] {tool}: lipsă din PATH (blochează media_engine O4)")

    print("\n--- Module echipă (O2 / O4) & fonturi ---")
    for mod in ("ai_engine", "media_engine"):
        exists = (BACKEND_DIR / mod).is_dir()
        print(f"[{'OK' if exists else 'WAIT'}] backend/{mod}: {'prezent' if exists else 'încă lipsă'}")

    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    if (BACKEND_DIR / "ai_engine").is_dir():
        try:
            import ai_engine.brand_analyzer  # noqa: F401
            import ai_engine.cli  # noqa: F401
            import ai_engine.copywriter  # noqa: F401
            import ai_engine.photo_culler  # noqa: F401
            import ai_engine.pipeline  # noqa: F401
            import ai_engine.schemas  # noqa: F401
            import ai_engine.validators  # noqa: F401
            import ai_engine.video_highlighter  # noqa: F401
            print("[OK]   ai_engine: toate submodulele O2 importate curat")
        except Exception as exc:
            print(f"[FAIL] ai_engine import a eșuat: {exc}")
        ai_mode = os.environ.get("RUSH_AI_MODE", "gemini").strip() or "gemini"
        has_key = bool(os.environ.get("GEMINI_API_KEY", "").strip()) or any(
            _env_file_has_key(p / ".env", "GEMINI_API_KEY")
            for p in (BACKEND_DIR, BACKEND_DIR.parent)
        )
        print(f"[INFO] RUSH_AI_MODE={ai_mode} | GEMINI_API_KEY={'configurat' if has_key else 'neconfigurat (folosește RUSH_AI_MODE=dry_run offline)'}")

    if (BACKEND_DIR / "media_engine").is_dir():
        try:
            import media_engine.contracts  # noqa: F401
            import media_engine.photo_renderer  # noqa: F401
            import media_engine.preprocessor  # noqa: F401
            import media_engine.reel_renderer  # noqa: F401
            import media_engine.zip_packager  # noqa: F401
            print("[OK]   media_engine: toate cele 5 submodule importate curat")
        except Exception as exc:
            print(f"[FAIL] media_engine import a eșuat: {exc}")

    assets_dir = BACKEND_DIR / "assets"
    fonts = [p for p in assets_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".ttf", ".otf")] if assets_dir.exists() else []
    if fonts:
        names = ", ".join(p.name for p in fonts[:3])
        print(f"[OK]   backend/assets: {len(fonts)} fonturi locale ({names})")
    else:
        print("[WARN] backend/assets: lipsesc fonturile TTF/OTF (necesare pentru cover_headline / lower_third O4)")

    demo_pack = BACKEND_DIR.parent / "demo_pack"
    if demo_pack.is_dir():
        demo_files = [p for p in demo_pack.iterdir() if p.is_file()]
        print(f"[OK]   demo_pack: {len(demo_files)} fișiere demo prezente")

    print("\n--- Bază de date & storage ---")
    db_path = Path(os.environ["RUSH_DB_PATH"]) if os.environ.get("RUSH_DB_PATH") else BACKEND_DIR / "rush.db"
    storage_dir = (
        Path(os.environ["RUSH_STORAGE_DIR"]) if os.environ.get("RUSH_STORAGE_DIR") else BACKEND_DIR / "storage"
    )
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
            print(f"[OK]   {db_path.name}: {len(tables)} tabele (integrity={integrity}, journal={journal}) -> {counts}")
        finally:
            conn.close()
    else:
        print(f"[WARN] {db_path} lipsește — rulează: python -m db.reset")

    cache_dir = storage_dir / "cache"
    cached_items = list(cache_dir.rglob("rendered_package.json")) if cache_dir.exists() else []
    print(f"[INFO] Demo cache: {len(cached_items)} pachete în {cache_dir}")

    print("\n--- Rețea & QR demo ---")
    lan = _lan_ip()
    api_up = _port_open("127.0.0.1", args.port)
    fe_up = _port_open("127.0.0.1", 3000)
    print(f"[INFO] LAN IP detectat: {lan}")
    print(f"[INFO] Port {args.port} (API):      {'ACTIV' if api_up else 'oprit'} -> http://{lan}:{args.port}/docs")
    print(f"[INFO] Port 3000 (Frontend): {'ACTIV' if fe_up else 'oprit'} -> http://{lan}:3000")
    print(f"[INFO] QR mobile upload:     http://{lan}:3000/mobile-upload/beach-please")

    return 1 if (not py_ok or missing_core) else 0


if __name__ == "__main__":
    raise SystemExit(main())
