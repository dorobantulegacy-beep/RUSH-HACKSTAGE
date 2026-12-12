"""Tests for YouTube Live & VOD stream ingest (SSRF protection, auth, persistence)."""
from pathlib import Path

import pytest

from api import moments as moments_api
from api.youtube_ingest import validate_youtube_url


@pytest.mark.parametrize(
    "good_url",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtube.com/live/abc123XYZ",
        "https://youtu.be/dQw4w9WgXcQ?t=42",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
    ],
)
def test_validate_youtube_url_accepts_youtube_hosts(good_url: str):
    assert validate_youtube_url(good_url) == good_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8000/api/health",
        "http://169.254.169.254/latest/meta-data/",
        "https://evil-youtube.com/watch?v=123",
        "file:///etc/passwd",
        "https://user:pass@www.youtube.com/watch?v=123",
        "https://www.youtube.com/",
    ],
)
def test_validate_youtube_url_rejects_ssrf_and_non_youtube(bad_url: str):
    with pytest.raises(ValueError):
        validate_youtube_url(bad_url)


def test_youtube_ingest_endpoint_persists_livestream_asset(client, monkeypatch):
    fest_id = "beach-please"
    unlock = client.post(
        f"/api/festivals/{fest_id}/unlock",
        json={"password": "BEACH26", "display_name": "YT Tester", "role": "member"},
    )
    assert unlock.status_code == 200, unlock.text
    headers = {"X-Festival-Token": unlock.json()["token"]}
    m_res = client.post(
        "/api/moments",
        json={"festival_id": fest_id, "artist_name": "Don Toliver", "stage_name": "Main Stage"},
        headers=headers,
    )
    assert m_res.status_code == 201
    moment_id = m_res.json()["moment_id"]

    # Reject non-YouTube URL (422)
    bad = client.post(
        f"/api/moments/{moment_id}/youtube-ingest",
        json={"url": "http://127.0.0.1:8000/secret", "clip_duration_sec": 60},
        headers=headers,
    )
    assert bad.status_code == 422

    # Mock download_youtube_stream & _preprocess so test stays deterministic & offline
    def _fake_download(url: str, dest: Path, *, clip_duration_sec: int = 90, start_sec=None):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 2048)
        return {
            "title": "BEACH, PLEASE! Mainstage Live — Don Toliver",
            "uploader": "Beach, Please!",
            "is_live": True,
            "source_duration": None,
            "size_bytes": dest.stat().st_size,
        }

    monkeypatch.setattr(moments_api, "download_youtube_stream", _fake_download)
    monkeypatch.setattr(
        moments_api,
        "_preprocess",
        lambda media_type, dest, file_id: (None, None, 60.0, 1280, 720),
    )

    ok = client.post(
        f"/api/moments/{moment_id}/youtube-ingest",
        json={
            "url": "https://www.youtube.com/live/BeachPlease2026Live",
            "clip_duration_sec": 60,
            "location_label": "Main Stage",
        },
        headers=headers,
    )
    assert ok.status_code == 201, ok.text
    payload = ok.json()
    assert payload["moment_id"] == moment_id
    assert payload["youtube"]["is_live"] is True
    asset = payload["asset"]
    assert asset["source"] == "livestream"
    assert asset["media_type"] == "video"
    assert asset["duration_sec"] == 60.0
    assert asset["zone_id"] == "main-stage"
    assert asset["creator_name"] == "Beach, Please!"

    # Confirm persisted in moment status
    st = client.get(f"/api/moments/{moment_id}/status", headers=headers)
    assert st.status_code == 200
    assert any(a["file_id"] == asset["file_id"] for a in st.json()["assets"])
