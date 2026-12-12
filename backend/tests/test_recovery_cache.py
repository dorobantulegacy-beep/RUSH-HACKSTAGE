import asyncio
import os
import time

from api import orchestrator
from db.connection import db_session, recover_stuck_moments
from paths import STORAGE_DIR


def _set_status(moment_id, status):
    with db_session() as conn:
        conn.execute(
            "UPDATE moments SET status = ? WHERE moment_id = ?", (status, moment_id)
        )


def test_recover_stuck_moments(client, make_moment):
    moment = make_moment()
    _set_status(moment["moment_id"], "analyzing_ai")

    recovered = recover_stuck_moments()
    assert recovered >= 1

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert status["status"] == "error"
    assert "restart" in status["error_message"].lower()


def test_demo_cache_roundtrip_and_offline_fallback(client, make_moment):
    source_dir = STORAGE_DIR / "rendered" / "cache-source"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "reel_final.mp4").write_bytes(b"reel-bytes")
    (source_dir / "slide_01.jpg").write_bytes(b"slide-bytes")

    export_dir = STORAGE_DIR / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    (export_dir / "rush_pack_cache-test.zip").write_bytes(b"zip-bytes")

    rendered_package = {
        "moment_id": "cache-test",
        "processing_time_sec": 12.3,
        "reel_url": "/storage/rendered/cache-source/reel_final.mp4",
        "carousel_urls": ["/storage/rendered/cache-source/slide_01.jpg"],
        "download_zip_url": "/storage/exports/rush_pack_cache-test.zip",
    }
    ai_package = {"moment_id": "cache-test", "copy": {"caption": "cache"}}

    manifest = orchestrator._store_demo_cache(
        "untold", "cache-test", ai_package, rendered_package
    )
    assert len(manifest["files"]) == 3

    cache_dir = STORAGE_DIR / "cache" / "untold" / "cache-test"
    assert (cache_dir / "ai_package.json").is_file()
    assert (cache_dir / "rendered_package.json").is_file()
    assert (cache_dir / "manifest.json").is_file()
    assert (cache_dir / "reel_final.mp4").is_file()

    cached = orchestrator._load_cached_package("untold")
    assert cached is not None
    assert "/storage/cache/untold/cache-test/" in cached["rendered_package"]["reel_url"]
    assert "/storage/cache/untold/cache-test/" in cached["rendered_package"]["download_zip_url"]
    assert cached["rendered_package"]["cached"] is True

    # Cel mai nou cache e corupt: fallback-ul trebuie să folosească pachetul anterior valid.
    broken_dir = STORAGE_DIR / "cache" / "untold" / "zzz-broken"
    broken_dir.mkdir(parents=True, exist_ok=True)
    broken_file = broken_dir / "rendered_package.json"
    broken_file.write_text("{invalid-json", encoding="utf-8")
    future = time.time() + 10
    os.utime(broken_file, (future, future))

    cached = orchestrator._load_cached_package("untold")
    assert cached is not None
    assert cached["cache_dir"].name == "cache-test"
    assert "/storage/cache/untold/cache-test/" in cached["rendered_package"]["reel_url"]

    # Fallback: pipeline-ul AI e blocat, iar fișierele originale sunt șterse.
    (source_dir / "reel_final.mp4").unlink()
    (source_dir / "slide_01.jpg").unlink()
    (export_dir / "rush_pack_cache-test.zip").unlink()

    moment = make_moment(festival_id="untold")
    asyncio.run(orchestrator.run_moment(moment["moment_id"]))

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert status["status"] == "ready"
    assert status["rendered_package"]["cached"] is True
    assert status["processing_time_sec"] is not None
    assert client.get(status["rendered_package"]["reel_url"]).status_code == 200


def test_allocate_version_dir_handles_gaps():
    import uuid

    from api.orchestrator import allocate_version_dir

    moment_id = f"version-test-{uuid.uuid4().hex[:8]}"
    base = STORAGE_DIR / "rendered" / "beach-please" / moment_id
    base.mkdir(parents=True, exist_ok=True)
    (base / "v1_aaaaaa").mkdir()
    (base / "v3_bbbbbb").mkdir()
    try:
        version_dir = allocate_version_dir("beach-please", moment_id)
        assert version_dir.name.startswith("v4_")
        assert version_dir.is_dir()
    finally:
        import shutil

        shutil.rmtree(base, ignore_errors=True)
