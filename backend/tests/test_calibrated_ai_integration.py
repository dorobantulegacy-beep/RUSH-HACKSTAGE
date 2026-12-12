"""Teste de integrare pentru motorul AI calibrat (photo_scorer, playbook, RAW .arw, livestream_clips)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from api.moments import _classify_and_suffix


def test_ai_status_reports_calibrated_beach_please_artifacts(client):
    res = client.get("/api/ai/status")
    assert res.status_code == 200
    body = res.json()
    assert body["photo_scorer"]["loaded"] is True
    assert body["photo_scorer"]["feature_count"] == 12
    assert body["playbook"]["loaded"] is True
    assert "beach-please" in body["calibrated_profiles"]
    assert ".arw" in body["supported_raw_formats"]
    assert body["features"]["livestream_clips"] is True
    assert body["features"]["burst_prefilter"] is True


def test_raw_arw_and_pro_formats_accepted_by_classifier():
    for name in ("DSC00123.ARW", "shot.dng", "frame.tiff", "scan.bmp"):
        media_type, suffix = _classify_and_suffix(name, None)
        assert media_type == "photo"
        assert suffix == Path(name).suffix.lower()


def _make_20s_test_video(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=640x360:r=24:d=20",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=20",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
    )


def test_livestream_clips_extract_and_style_rerender_dry_run(client, tmp_path, monkeypatch):
    monkeypatch.setenv("RUSH_AI_MODE", "dry_run")
    monkeypatch.setenv("RUSH_REEL_RESOLUTION", "720p")

    fest = client.post(
        "/api/festivals",
        json={
            "festival_id": "beach-please-test",
            "name": "BEACH, PLEASE!",
            "edition": "2026",
            "location": "Costinești",
            "primary_color": "#F4A4C0",
            "mandatory_hashtags": ["#BeachPlease"],
        },
    )
    assert fest.status_code == 201

    created = client.post(
        "/api/moments",
        json={
            "festival_id": "beach-please-test",
            "artist_name": "Sheck Wes",
            "stage_name": "Mainstage",
        },
    )
    assert created.status_code == 201
    moment_id = created.json()["moment_id"]

    video_path = tmp_path / "PGM_Mainstage_Live.mp4"
    _make_20s_test_video(video_path)

    with video_path.open("rb") as fh:
        up = client.post(
            f"/api/moments/{moment_id}/assets",
            files=[("files", ("PGM_Mainstage_Live.mp4", fh, "video/mp4"))],
            data={"source": "desktop"},
        )
    assert up.status_code == 201
    uploaded_asset = up.json()["assets"][0]
    assert uploaded_asset["media_type"] == "live"
    assert uploaded_asset["duration_sec"] >= 19.0

    ext = client.post(f"/api/moments/{moment_id}/livestream-clips")
    assert ext.status_code == 200, ext.text
    data = ext.json()
    assert len(data["clips"]) == 1
    clip = data["clips"][0]
    assert clip["shown_caption"] == "hype"
    assert set(clip["captions"].keys()) == {"hype", "funny", "emotional"}
    assert clip["clip_url"].startswith("/storage/rendered/")

    # Verificăm accesibilitatea reală a clipului randat prin /storage
    media_resp = client.get(clip["clip_url"])
    assert media_resp.status_code == 200
    assert len(media_resp.content) > 1000

    # Comutăm stilul pe "funny" și verificăm re-randarea rapidă
    sw = client.post(
        f"/api/moments/{moment_id}/livestream-clips/1/style",
        json={"style": "funny"},
    )
    assert sw.status_code == 200, sw.text
    updated_clip = sw.json()["clip"]
    assert updated_clip["shown_caption"] == "funny"
    assert updated_clip["clip_url"] != clip["clip_url"]
    assert client.get(updated_clip["clip_url"]).status_code == 200

    # Verificăm persistența în GET /api/moments/{id}/status
    st = client.get(f"/api/moments/{moment_id}/status").json()
    assert len(st["ai_package"]["livestream_clips"]) == 1
    assert st["ai_package"]["livestream_clips"][0]["shown_caption"] == "funny"
