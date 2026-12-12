"""Flux complet H6 cap-coadă (TASKS G2): upload demo_pack -> AI -> Media -> ZIP -> rerender -> For You.

Rulează contra unui server backend pornit (pentru test instant offline fără cheie Gemini,
pornește serverul cu `RUSH_AI_MODE=dry_run`):
    python backend/scripts/demo_h6_e2e.py
    python backend/scripts/demo_h6_e2e.py --base http://127.0.0.1:8000 --festival beach-please
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DEMO_PACK = REPO_ROOT / "demo_pack"


def _req(base: str, method: str, path: str, body: dict | None = None, timeout: int = 30) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"} if data is not None else {}
    request = urllib.request.Request(f"{base.rstrip('/')}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc


def _upload_files(base: str, moment_id: str, files: list[Path]) -> list[dict]:
    boundary = f"----rush-h6-{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for path in files:
        ext = path.suffix.lower()
        mime = "video/mp4" if ext in (".mp4", ".mov", ".m4v") else ("image/png" if ext == ".png" else "image/jpeg")
        chunks.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="files"; filename="{path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n".encode("utf-8")
        )
        chunks.append(path.read_bytes())
        chunks.append(b"\r\n")
    chunks.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="source"\r\n\r\ndesktop\r\n'
        f"--{boundary}--\r\n".encode("utf-8")
    )
    request = urllib.request.Request(
        f"{base.rstrip('/')}/api/moments/{moment_id}/assets",
        data=b"".join(chunks),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8"))["assets"]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"UPLOAD -> HTTP {exc.code}: {detail}") from exc


def _fetch(base: str, url: str, *, headers: dict | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(f"{base.rstrip('/')}{url}", headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, resp.read()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verificare completă H6: upload -> process -> ZIP -> rerender -> For You.")
    parser.add_argument("--base", default="http://127.0.0.1:8000", help="URL-ul backend-ului FastAPI")
    parser.add_argument("--festival", default="beach-please", help="festival_id țintă")
    parser.add_argument("--demo-pack", default=str(DEFAULT_DEMO_PACK), help="Folderul cu poze/clipuri demo")
    parser.add_argument("--timeout", type=int, default=90, help="Timeout polling /status (secunde)")
    args = parser.parse_args()

    pack_dir = Path(args.demo_pack)
    files = sorted(
        p for p in pack_dir.iterdir()
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov")
    ) if pack_dir.is_dir() else []
    photo_files = [p for p in files if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    video_files = [p for p in files if p.suffix.lower() in (".mp4", ".mov")]
    if len(photo_files) < 4 or len(video_files) < 1:
        print(
            f"Eroare: {pack_dir} trebuie să conțină minim 4 poze și 1 clip video "
            f"(găsite: {len(photo_files)} poze, {len(video_files)} clipuri).",
            file=sys.stderr,
        )
        return 1

    t_start = time.perf_counter()
    health = _req(args.base, "GET", "/api/health")
    assert health.get("db") == "ok", f"Health invalid: {health}"
    print(f"[1/7] Health OK ({args.base})")

    moment = _req(
        args.base,
        "POST",
        "/api/moments",
        {"festival_id": args.festival, "artist_name": "H6 Headliner", "stage_name": "Mainstage"},
    )
    mid = moment["moment_id"]
    print(f"[2/7] Moment creat: {mid}")

    t_up = time.perf_counter()
    assets = _upload_files(args.base, mid, files)
    photos = [a for a in assets if a["media_type"] == "photo"]
    videos = [a for a in assets if a["media_type"] in ("video", "live")]
    print(f"[3/7] Upload + preprocesare: {len(photos)} poze, {len(videos)} clipuri ({time.perf_counter() - t_up:.2f}s)")

    t_proc = time.perf_counter()
    proc = _req(args.base, "POST", f"/api/moments/{mid}/process")
    assert proc["status"] == "analyzing_ai"

    seen_statuses: list[str] = []
    status_data: dict = {}
    deadline = time.perf_counter() + args.timeout
    while time.perf_counter() < deadline:
        status_data = _req(args.base, "GET", f"/api/moments/{mid}/status")
        st = status_data["status"]
        if not seen_statuses or seen_statuses[-1] != st:
            seen_statuses.append(st)
            print(f"      status -> {st} ({time.perf_counter() - t_proc:.1f}s)")
        if st == "ready":
            break
        if st == "error":
            raise RuntimeError(f"Procesarea a eșuat: {status_data.get('error_message')}")
        time.sleep(0.5)
    else:
        raise RuntimeError(f"Timeout {args.timeout}s așteptând ready (ultimul status: {seen_statuses})")

    rendered = status_data["rendered_package"]
    ai_pkg = status_data["ai_package"]
    print(
        f"[4/7] Pipeline READY în {status_data['processing_time_sec']}s "
        f"(wall={time.perf_counter() - t_proc:.2f}s, cached={bool(rendered.get('cached'))})"
    )

    # 5. Verifică accesibilitatea artefactelor (Range 206 pe Reel + 200 pe slide-uri + ZIP valid)
    code_range, _ = _fetch(args.base, rendered["reel_url"], headers={"Range": "bytes=0-1023"})
    assert code_range == 206, f"Reel Range a întors {code_range}"
    for slide_url in rendered["carousel_urls"]:
        code_s, slide_bytes = _fetch(args.base, slide_url)
        assert code_s == 200 and len(slide_bytes) > 1000
    code_z, zip_bytes = _fetch(args.base, rendered["download_zip_url"])
    assert code_z == 200
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        assert "reel_final.mp4" in names and "caption.txt" in names
        assert zf.testzip() is None
    print(f"[5/7] Artefacte OK: Reel (206), {len(rendered['carousel_urls'])} slide-uri (200), ZIP ({len(zip_bytes) // 1024} KB, {len(names)} fișiere)")

    # 6. Rerender carousel (4 poze reordonate + headline editat)
    swap_ids = [p["file_id"] for p in photos[:4]][::-1]
    rerendered = _req(
        args.base,
        "POST",
        f"/api/moments/{mid}/rerender-carousel",
        {"selected_photo_ids": swap_ids, "cover_headline": "H6 LIVE SWAP"},
        timeout=60,
    )
    assert len(rerendered["carousel_urls"]) == 4
    assert rerendered["download_zip_url"] != rendered["download_zip_url"]
    code_z2, zip_bytes2 = _fetch(args.base, rerendered["download_zip_url"])
    assert code_z2 == 200 and len(zip_bytes2) > 1000
    # Verifică persistența noului carusel + cover_headline în GET /status
    status_after = _req(args.base, "GET", f"/api/moments/{mid}/status")
    assert status_after["rendered_package"]["download_zip_url"] == rerendered["download_zip_url"]
    ai_after = status_after["ai_package"] or {}
    assert (ai_after.get("carousel") or {}).get("cover_headline") == "H6 LIVE SWAP"
    print(f"[6/7] Rerender carousel + ZIP versiune nouă + /status persistat OK ({rerendered['processing_time_sec']}s)")

    # 7. Publică în For You + like + comentariu + verifică GET /api/feed
    copy_pkg = ai_after.get("copy") or {}
    post = _req(
        args.base,
        "POST",
        "/api/feed",
        {
            "moment_id": mid,
            "format": "reel",
            "media_url": rerendered["reel_url"],
            "cover_url": rerendered["carousel_urls"][0],
            "headline": (ai_after.get("carousel") or {}).get("cover_headline") or "H6 LIVE",
            "caption": copy_pkg.get("caption") or "Publicat din fluxul complet H6.",
            "hashtags": copy_pkg.get("hashtags") or ["#RUSH", "#HACKSTAGE"],
            "turnaround_sec": status_data["processing_time_sec"],
        },
    )["post"]
    _req(args.base, "POST", f"/api/feed/{post['post_id']}/like")
    _req(
        args.base,
        "POST",
        f"/api/feed/{post['post_id']}/comments",
        {"author": "H6 Bot", "festival_tag": args.festival, "text": "Flux cap-coadă verde!"},
    )
    feed = _req(args.base, "GET", f"/api/feed?festival_id={args.festival}&sort=fastest&limit=10")
    stored = next(item for item in feed["posts"] if item["post_id"] == post["post_id"])
    assert stored["likes"] == 1 and stored["comments_count"] == 1
    print(f"[7/7] For You OK: post={post['post_id']} turnaround={stored['turnaround_sec']}s (total script {time.perf_counter() - t_start:.2f}s)")
    print("\nFLUXUL COMPLET H6 A TRECUT CAP-COADĂ.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
