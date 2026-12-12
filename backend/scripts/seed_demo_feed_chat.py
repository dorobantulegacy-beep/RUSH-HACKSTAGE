"""Populează conținut demo realist în For You + Chat prin API-ul HTTP (fără a atinge db/seed.py).

Generează cover-uri 4:5 reale (Pillow) și clipuri verticale 9:16 H.264/AAC redabile (ffmpeg),
apoi le încarcă prin POST /api/moments/{id}/assets ca media_engine.preprocessor să ruleze
curat (thumb + proxy + metadate, 0 erori în loguri) și UI-ul For You să aibă media reală.

Rulează când serverul backend este pornit:
    python backend/scripts/seed_demo_feed_chat.py
    python backend/scripts/seed_demo_feed_chat.py --base http://127.0.0.1:8000
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DEMO_PACK_DIR = REPO_ROOT / "demo_pack"


def _mark_moment_ready_local(moment_id: str, turnaround_sec: float) -> None:
    """Marchează momentul demo 'ready' în SQLite local (respectă I8: POST /api/feed cere ready)."""
    db_path = Path(os.environ["RUSH_DB_PATH"]) if os.environ.get("RUSH_DB_PATH") else BACKEND_DIR / "rush.db"
    if not db_path.is_file():
        return
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            "UPDATE moments SET status = 'ready', processing_time_sec = ? WHERE moment_id = ?",
            (turnaround_sec, moment_id),
        )
        conn.commit()
    finally:
        conn.close()

# Fallback minimal 1x1 PNG valid (67 bytes) dacă Pillow lipsește
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

DEMO_POSTS = [
    {
        "festival_id": "beach-please",
        "artist_name": "Travis-style Headliner",
        "stage_name": "Mainstage",
        "format": "reel",
        "color": (0, 229, 255),
        "pack_cover": "foto_01_hero.jpg",
        "pack_video": "live_01_mainstage.mp4",
        "headline": "COSTINEȘTI ÎN AER — DROP-UL SERII",
        "caption": "Din cameră direct în feed în 24.2 secunde. 80.000 de oameni, o singură voce.",
        "hashtags": ["#BeachPlease", "#Costinesti", "#RUSH"],
        "turnaround_sec": 24.2,
        "likes": 18,
        "comments": [
            ("Andrei (Foto)", "BEACH, PLEASE!", "Cadrul cu flăcările de la secunda 0:08 a ieșit genial 🔥"),
            ("Mara (Social)", "UNTOLD", "24 secunde?! Respect pentru viteză ⚡"),
        ],
    },
    {
        "festival_id": "untold",
        "artist_name": "Mainstage Symphony",
        "stage_name": "Cluj Arena",
        "format": "carousel",
        "color": (124, 58, 237),
        "pack_cover": "foto_02_crowd.jpg",
        "headline": "CLUJ ARENA SUB LASERE",
        "caption": "6 cadre alese de AI, încadrate 4:5 cu Brand DNA UNTOLD, gata de Instagram.",
        "hashtags": ["#UNTOLD", "#ClujArena", "#RUSH"],
        "turnaround_sec": 27.9,
        "likes": 25,
        "comments": [
            ("Vlad (Video)", "UNTOLD", "Color grading-ul pe violet se potrivește perfect cu identitatea."),
        ],
    },
    {
        "festival_id": "robotika",
        "artist_name": "Synthwave Live",
        "stage_name": "Cyber Dome",
        "format": "reel",
        "color": (34, 197, 94),
        "pack_cover": "foto_04_pyro_wide.jpg",
        "pack_video": "vert_01_pit.mp4",
        "headline": "NEON PULSE · CYBER DOME",
        "caption": "Highlight-uri din live stream + 3 camere de pe scenă, randate automat.",
        "hashtags": ["#RobotikaFest", "#CyberDome", "#RUSH"],
        "turnaround_sec": 21.6,
        "likes": 14,
        "comments": [
            ("Elena (Coord)", "ROBOTIKA FEST", "Cel mai rapid turnaround al serii! 21.6s 🚀"),
        ],
    },
]

DEMO_MESSAGES = [
    ("ch_beach-please_general", "Ioana", "Social Media", "#00E5FF", "Mainstage intră în 5 minute, pregătiți upload-ul mobil!"),
    ("ch_beach-please_foto-video", "Andrei", "Fotograf Pit", "#FF5A1F", "Am urcat 18 cadre RAW-to-JPG din primele 2 piese.", "18 poze · Mainstage"),
    ("ch_beach-please_aprobare-live", "Mara", "Social Media", "#00E5FF", "Pachetul e aprobat, public acum în For You și IG Reels ✅"),
    ("ch_untold_general", "Vlad", "Videograf", "#7C3AED", "Cluj Arena e full, trimit clipurile 4K prin Wi-Fi 6."),
    ("ch_robotika_general", "Elena", "Organizator", "#22C55E", "Avem record de 21.6s pe Cyber Dome, verificați clasamentul!"),
    ("ch_inter_toate-festivalurile", "Mara", "BEACH, PLEASE!", "#00E5FF", "Salutare tuturor echipelor! Care e cel mai rapid timp al vostru azi?"),
    ("ch_inter_provocari-for-you", "Elena", "ROBOTIKA FEST", "#22C55E", "Provocare: cine scade sub 20s pe un set complet foto + reel?"),
    ("ch_inter_echipamente-c2c", "Andrei", "BEACH, PLEASE!", "#FF5A1F", "Are cineva un adaptor CFexpress Type B de rezervă în zona media?"),
]


def _make_cover_image(rgb: tuple[int, int, int]) -> tuple[str, bytes, str]:
    """Generează un cover JPEG 4:5 (540x675) real cu gradient de brand; fallback 1x1 PNG."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return ".png", TINY_PNG, "image/png"

    w, h = 540, 675
    img = Image.new("RGB", (w, h), (14, 16, 26))
    draw = ImageDraw.Draw(img)
    r, g, b = rgb
    for y in range(h):
        ratio = y / h
        c = (int(14 + r * 0.55 * ratio), int(16 + g * 0.55 * ratio), int(26 + b * 0.55 * ratio))
        draw.line([(0, y), (w, y)], fill=c)
    draw.ellipse((w // 4, h // 5, 3 * w // 4, h // 5 + w // 2), outline=rgb, width=6)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return ".jpg", buf.getvalue(), "image/jpeg"


def _make_playable_reel_mp4(rgb: tuple[int, int, int]) -> bytes | None:
    """Generează un clip vertical 9:16 H.264/AAC real de 2s cu ffmpeg (trece preprocessor + ffprobe)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    hex_color = f"0x{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
    with tempfile.TemporaryDirectory(prefix="rush-demo-clip-") as tmpdir:
        out = Path(tmpdir) / "clip.mp4"
        cmd = [
            ffmpeg,
            "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", f"color=c={hex_color}:s=540x960:r=30:d=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
            str(out),
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=30)
        if res.returncode != 0 or not out.is_file():
            return None
        return out.read_bytes()


def _req(base: str, method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"} if data is not None else {}
    request = urllib.request.Request(f"{base.rstrip('/')}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc


def _upload_asset(base: str, moment_id: str, filename: str, content: bytes, content_type: str) -> dict:
    boundary = f"----rush-{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
        content,
        b"\r\n",
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="source"\r\n\r\ndesktop\r\n'
        f"--{boundary}--\r\n".encode("utf-8"),
    ]
    payload = b"".join(parts)
    request = urllib.request.Request(
        f"{base.rstrip('/')}/api/moments/{moment_id}/assets",
        data=payload,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["assets"][0]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"UPLOAD {filename} -> HTTP {exc.code}: {detail}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Populează date demo For You + Chat prin API.")
    parser.add_argument("--base", default="http://127.0.0.1:8000", help="URL-ul backend-ului FastAPI")
    parser.add_argument("--force", action="store_true", help="Inserează chiar dacă există deja postări în feed")
    args = parser.parse_args()

    health = _req(args.base, "GET", "/api/health")
    if health.get("db") != "ok":
        print("Backend-ul nu are DB ok.", file=sys.stderr)
        return 1

    existing = _req(args.base, "GET", "/api/feed?limit=5")["posts"]
    if existing and not args.force:
        print(f"Există deja {len(existing)} postări în feed. Rulează cu --force dacă vrei dublarea lor.")
        return 0

    for item in DEMO_POSTS:
        moment = _req(
            args.base,
            "POST",
            "/api/moments",
            {
                "festival_id": item["festival_id"],
                "artist_name": item["artist_name"],
                "stage_name": item["stage_name"],
            },
        )
        mid = moment["moment_id"]
        pack_cover = DEMO_PACK_DIR / item["pack_cover"] if item.get("pack_cover") else None
        if pack_cover and pack_cover.is_file():
            cover_asset = _upload_asset(args.base, mid, pack_cover.name, pack_cover.read_bytes(), "image/jpeg")
        else:
            ext, cover_bytes, cover_mime = _make_cover_image(item["color"])
            cover_asset = _upload_asset(args.base, mid, f"{item['festival_id']}_cover{ext}", cover_bytes, cover_mime)
        cover_url = cover_asset["original_path"]

        if item["format"] == "reel":
            pack_video = DEMO_PACK_DIR / item["pack_video"] if item.get("pack_video") else None
            if pack_video and pack_video.is_file():
                reel_asset = _upload_asset(args.base, mid, pack_video.name, pack_video.read_bytes(), "video/mp4")
                media_url = reel_asset["original_path"]
            else:
                mp4_bytes = _make_playable_reel_mp4(item["color"])
                if mp4_bytes is not None:
                    reel_asset = _upload_asset(args.base, mid, f"{item['festival_id']}_reel.mp4", mp4_bytes, "video/mp4")
                    media_url = reel_asset["original_path"]
                else:
                    media_url = cover_url
        else:
            media_url = cover_url

        _mark_moment_ready_local(mid, item["turnaround_sec"])

        post = _req(
            args.base,
            "POST",
            "/api/feed",
            {
                "moment_id": mid,
                "format": item["format"],
                "media_url": media_url,
                "cover_url": cover_url,
                "headline": item["headline"],
                "caption": item["caption"],
                "hashtags": item["hashtags"],
                "turnaround_sec": item["turnaround_sec"],
            },
        )["post"]
        for _ in range(item["likes"]):
            _req(args.base, "POST", f"/api/feed/{post['post_id']}/like")
        for author, tag, text in item["comments"]:
            _req(
                args.base,
                "POST",
                f"/api/feed/{post['post_id']}/comments",
                {"author": author, "festival_tag": tag, "text": text},
            )
        print(f"OK post: {item['festival_id']} ({item['turnaround_sec']}s, {item['likes']} likes, media={media_url})")

    channels_cache: dict[str, set[str]] = {}
    for entry in DEMO_MESSAGES:
        channel_id, author, role, color, text = entry[:5]
        attachment = entry[5] if len(entry) > 5 else None
        if channel_id not in channels_cache:
            try:
                msgs = _req(args.base, "GET", f"/api/chat/channels/{channel_id}/messages?limit=50")["messages"]
                channels_cache[channel_id] = {m["text"] for m in msgs}
            except RuntimeError:
                print(f"SKIP canal inexistent: {channel_id}")
                continue
        if text in channels_cache[channel_id] and not args.force:
            continue
        _req(
            args.base,
            "POST",
            f"/api/chat/channels/{channel_id}/messages",
            {
                "author": author,
                "role_or_festival": role,
                "accent_color": color,
                "text": text,
                "attachment_label": attachment,
            },
        )
        print(f"OK chat: {channel_id} <- {author}")

    print("\nDemo seed For You + Chat complet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
