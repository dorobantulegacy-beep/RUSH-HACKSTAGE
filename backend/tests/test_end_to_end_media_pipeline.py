"""Proba comună end-to-end: upload -> preprocesare -> AI -> Reel + carusel + ZIP -> swap + ZIP actualizat."""
import io
import shutil
from pathlib import Path
from zipfile import ZipFile

import pytest

DEMO_PACK = Path(__file__).resolve().parents[2] / "demo_pack"
DEMO_LOGO = Path(__file__).resolve().parents[1] / "assets" / "demo_logo.png"


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="FFmpeg și FFprobe sunt necesare pentru proba media end-to-end",
)
@pytest.mark.skipif(
    not DEMO_PACK.is_dir(),
    reason="demo_pack nu există local",
)
def test_full_demo_moment_pipeline_and_swap(client, make_moment, monkeypatch):
    monkeypatch.setenv("RUSH_AI_MODE", "dry_run")
    monkeypatch.setenv("RUSH_REEL_RESOLUTION", "720p")

    # 1. Creează un festival dedicat (nu poluează demo cache-ul celorlalte teste) + logo PNG transparent
    fest_resp = client.post(
        "/api/festivals",
        json={
            "name": "Demo E2E Fest",
            "edition": "EDIȚIA '26",
            "location": "Costinești",
            "primary_color": "#E11D48",
            "visual_preset": "neon_high_contrast",
            "watermark_position": "top_right",
            "mandatory_hashtags": ["#BeachPlease", "#Mainstage"],
        },
    )
    assert fest_resp.status_code == 201, fest_resp.text
    festival_id = fest_resp.json()["festival"]["festival_id"]

    with DEMO_LOGO.open("rb") as fh:
        logo_resp = client.post(
            f"/api/festivals/{festival_id}/logo",
            files={"file": ("demo_logo.png", fh.read(), "image/png")},
        )
    assert logo_resp.status_code == 200, logo_resp.text

    # 2. Creează momentul demo
    moment = make_moment(
        festival_id=festival_id,
        artist_name="Headliner Mainstage",
        stage_name="Mainstage",
    )
    moment_id = moment["moment_id"]

    # 3. Upload poze + video (preprocesarea rulează la upload)
    photo_files = sorted(DEMO_PACK.glob("*.jpg"))
    video_files = sorted(DEMO_PACK.glob("*.mp4"))
    assert len(photo_files) >= 6
    assert len(video_files) >= 2

    multipart_files = []
    for p in photo_files:
        multipart_files.append(("files", (p.name, p.read_bytes(), "image/jpeg")))
    for v in video_files:
        multipart_files.append(("files", (v.name, v.read_bytes(), "video/mp4")))

    up_resp = client.post(
        f"/api/moments/{moment_id}/assets",
        files=multipart_files,
        data={"source": "desktop"},
    )
    assert up_resp.status_code == 201, up_resp.text
    uploaded = up_resp.json()["assets"]
    assert len(uploaded) == len(photo_files) + len(video_files)

    uploaded_photos = [a for a in uploaded if a["media_type"] == "photo"]
    uploaded_videos = [a for a in uploaded if a["media_type"] in ("video", "live")]
    for p in uploaded_photos:
        assert p["thumb_path"] and p["thumb_path"].startswith("/storage/thumbs/")
    for v in uploaded_videos:
        assert v["proxy_path"] and v["proxy_path"].startswith("/storage/proxies/")
        assert v["duration_sec"] and v["duration_sec"] > 0

    # 4. Pornește pipeline-ul (AI + Media Engine în worker + director de versiune)
    proc_resp = client.post(f"/api/moments/{moment_id}/process")
    assert proc_resp.status_code == 202, proc_resp.text

    status = client.get(f"/api/moments/{moment_id}/status").json()
    assert status["status"] == "ready", status
    assert status["error_message"] is None

    ai_pkg = status["ai_package"]
    assert ai_pkg["artist_name"] == "Headliner Mainstage"
    assert ai_pkg["stage_name"] == "Mainstage"
    assert ai_pkg["carousel"]["cover_headline"]
    assert 4 <= len(ai_pkg["carousel"]["selected_photos"]) <= 6
    assert 4 <= len(ai_pkg["reel_edl"]["segments"]) <= 6
    total_edl = sum(
        s["end_sec"] - s["start_sec"] for s in ai_pkg["reel_edl"]["segments"]
    )
    assert 15.0 <= total_edl <= 20.0
    assert ai_pkg["copy"]["caption"]
    assert ai_pkg["copy"]["hashtags"]

    # Expune atât rendered cât și rendered_package
    rendered_v1 = status["rendered"]
    assert rendered_v1 == status["rendered_package"]
    assert rendered_v1["reel_url"].startswith(f"/storage/rendered/{festival_id}/{moment_id}/v1_")
    assert 4 <= len(rendered_v1["carousel_urls"]) <= 6
    assert rendered_v1["download_zip_url"].endswith(f"rush_pack_{moment_id}.zip")

    # Toate fișierele pot fi accesate prin HTTP 200 (și Range 206 pe video)
    reel_get = client.get(rendered_v1["reel_url"])
    assert reel_get.status_code == 200
    assert len(reel_get.content) > 10_000
    reel_range = client.get(rendered_v1["reel_url"], headers={"Range": "bytes=0-1023"})
    assert reel_range.status_code == 206

    for slide_url in rendered_v1["carousel_urls"]:
        s_resp = client.get(slide_url)
        assert s_resp.status_code == 200
        assert len(s_resp.content) > 5_000

    zip_v1_resp = client.get(rendered_v1["download_zip_url"])
    assert zip_v1_resp.status_code == 200
    with ZipFile(io.BytesIO(zip_v1_resp.content)) as zf:
        names_v1 = zf.namelist()
        assert "reel_final.mp4" in names_v1
        assert "caption.txt" in names_v1
        assert len([n for n in names_v1 if n.startswith("slide_")]) == len(rendered_v1["carousel_urls"])

    # 5. Swap & reordonare -> nou carusel + ZIP actualizat publicate împreună într-un director v2_...
    selected_v1_ids = [p["file_id"] for p in ai_pkg["carousel"]["selected_photos"]]
    backup_id = ai_pkg["carousel"]["rejected_photos"][0]["file_id"]
    swapped_ids = [selected_v1_ids[1], selected_v1_ids[0], selected_v1_ids[2], selected_v1_ids[3], backup_id]

    swap_resp = client.post(
        f"/api/moments/{moment_id}/rerender-carousel",
        json={
            "selected_photo_ids": swapped_ids,
            "cover_headline": "CROWD EXPLOSION",
            "crop_overrides": {backup_id: "center"},
        },
    )
    assert swap_resp.status_code == 200, swap_resp.text
    rendered_v2 = swap_resp.json()

    assert rendered_v2["reel_url"] == rendered_v1["reel_url"]
    assert rendered_v2["download_zip_url"] != rendered_v1["download_zip_url"]
    assert f"/v2_" in rendered_v2["download_zip_url"]
    assert len(rendered_v2["carousel_urls"]) == 5
    assert all("/v2_" in u for u in rendered_v2["carousel_urls"])

    # Status reflectă noul carusel și noul ZIP împreună
    status_v2 = client.get(f"/api/moments/{moment_id}/status").json()
    assert status_v2["status"] == "ready"
    assert status_v2["rendered"]["carousel_urls"] == rendered_v2["carousel_urls"]
    assert status_v2["rendered"]["download_zip_url"] == rendered_v2["download_zip_url"]
    assert status_v2["processing_time_sec"] == rendered_v2["processing_time_sec"]
    assert status_v2["ai_package"]["carousel"]["cover_headline"] == "CROWD EXPLOSION"
    assert [p["file_id"] for p in status_v2["ai_package"]["carousel"]["selected_photos"]] == swapped_ids

    # ZIP-ul v2 este descărcabil și conține exact cele 5 slide-uri noi + reel + caption
    zip_v2_resp = client.get(rendered_v2["download_zip_url"])
    assert zip_v2_resp.status_code == 200
    with ZipFile(io.BytesIO(zip_v2_resp.content)) as zf:
        names_v2 = zf.namelist()
        assert names_v2 == [
            "reel_final.mp4",
            "slide_01.jpg",
            "slide_02.jpg",
            "slide_03.jpg",
            "slide_04.jpg",
            "slide_05.jpg",
            "caption.txt",
        ]

    # Versiunea v1 nu a fost suprascrisă în loc
    assert client.get(rendered_v1["download_zip_url"]).status_code == 200

    # 6. Izolare cross-moment: nu poți folosi file_id dintr-un alt moment
    other_moment = make_moment(festival_id="untold", artist_name="Other", stage_name="Stage B")
    other_asset = client.post(
        f"/api/moments/{other_moment['moment_id']}/assets",
        files={"files": (photo_files[0].name, photo_files[0].read_bytes(), "image/jpeg")},
    ).json()["assets"][0]
    bad_swap = client.post(
        f"/api/moments/{moment_id}/rerender-carousel",
        json={"selected_photo_ids": [swapped_ids[0], swapped_ids[1], swapped_ids[2], other_asset["file_id"]]},
    )
    assert bad_swap.status_code == 400


@pytest.mark.skipif(
    not DEMO_PACK.is_dir(),
    reason="demo_pack nu există local",
)
def test_photo_only_pipeline_and_rerender(client, make_moment, monkeypatch):
    monkeypatch.setenv("RUSH_AI_MODE", "dry_run")

    fest_resp = client.post(
        "/api/festivals",
        json={
            "name": "Photo Only E2E Fest",
            "edition": "2026",
            "location": "Costinești",
            "primary_color": "#F0521A",
            "visual_preset": "neon_high_contrast",
            "mandatory_hashtags": ["#BeachPlease"],
        },
    )
    assert fest_resp.status_code == 201, fest_resp.text
    festival_id = fest_resp.json()["festival"]["festival_id"]

    moment = make_moment(
        festival_id=festival_id,
        artist_name="Don Toliver",
        stage_name="Main Stage",
    )
    moment_id = moment["moment_id"]

    photo_files = sorted(DEMO_PACK.glob("*.jpg"))[:6]
    assert len(photo_files) >= 5
    multipart_files = [
        ("files", (p.name, p.read_bytes(), "image/jpeg")) for p in photo_files
    ]
    up_resp = client.post(
        f"/api/moments/{moment_id}/assets",
        files=multipart_files,
        data={"source": "desktop"},
    )
    assert up_resp.status_code == 201, up_resp.text

    proc_resp = client.post(f"/api/moments/{moment_id}/process")
    assert proc_resp.status_code == 202, proc_resp.text

    status = client.get(f"/api/moments/{moment_id}/status").json()
    assert status["status"] == "ready", status
    assert status["ai_package"]["mode"] == "photo_only"
    assert status["ai_package"]["reel_edl"] is None
    assert 4 <= len(status["ai_package"]["carousel"]["selected_photos"]) <= 6

    rendered = status["rendered_package"]
    assert rendered["mode"] == "photo_only"
    assert rendered["reel_url"] is None
    assert 4 <= len(rendered["carousel_urls"]) <= 6
    assert rendered["download_zip_url"].endswith(f"rush_pack_{moment_id}.zip")

    for slide_url in rendered["carousel_urls"]:
        assert client.get(slide_url).status_code == 200

    zip_resp = client.get(rendered["download_zip_url"])
    assert zip_resp.status_code == 200
    with ZipFile(io.BytesIO(zip_resp.content)) as zf:
        names = zf.namelist()
        assert "reel_final.mp4" not in names
        assert "caption.txt" in names
        assert len([n for n in names if n.startswith("slide_")]) == len(rendered["carousel_urls"])

    # Swap pe un moment photo_only trebuie să meargă și să păstreze reel_url=None
    selected_ids = [p["file_id"] for p in status["ai_package"]["carousel"]["selected_photos"][:4]]
    swap_resp = client.post(
        f"/api/moments/{moment_id}/rerender-carousel",
        json={"selected_photo_ids": list(reversed(selected_ids)), "cover_headline": "DON TOLIVER"},
    )
    assert swap_resp.status_code == 200, swap_resp.text
    swapped = swap_resp.json()
    assert swapped["mode"] == "photo_only"
    assert swapped["reel_url"] is None
    assert len(swapped["carousel_urls"]) == 4


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="FFmpeg și FFprobe sunt necesare pentru proba video_only",
)
@pytest.mark.skipif(
    not DEMO_PACK.is_dir(),
    reason="demo_pack nu există local",
)
def test_video_only_pipeline(client, make_moment, monkeypatch):
    monkeypatch.setenv("RUSH_AI_MODE", "dry_run")
    monkeypatch.setenv("RUSH_REEL_RESOLUTION", "720p")

    fest_resp = client.post(
        "/api/festivals",
        json={
            "name": "Video Only E2E Fest",
            "edition": "2026",
            "location": "Costinești",
            "primary_color": "#F0521A",
            "mandatory_hashtags": ["#BeachPlease"],
        },
    )
    assert fest_resp.status_code == 201, fest_resp.text
    festival_id = fest_resp.json()["festival"]["festival_id"]

    moment = make_moment(
        festival_id=festival_id,
        artist_name="Travis Scott",
        stage_name="Main Stage",
    )
    moment_id = moment["moment_id"]

    video_files = sorted(DEMO_PACK.glob("*.mp4"))
    assert len(video_files) >= 1
    # Upload doar video (plus opțional 1 poză < 4 pentru a valida că tot video_only se activează)
    multipart_files = [
        ("files", (v.name, v.read_bytes(), "video/mp4")) for v in video_files
    ]
    up_resp = client.post(
        f"/api/moments/{moment_id}/assets",
        files=multipart_files,
        data={"source": "desktop"},
    )
    assert up_resp.status_code == 201, up_resp.text

    proc_resp = client.post(f"/api/moments/{moment_id}/process")
    assert proc_resp.status_code == 202, proc_resp.text

    status = client.get(f"/api/moments/{moment_id}/status").json()
    assert status["status"] == "ready", status
    assert status["ai_package"]["mode"] == "video_only"
    assert status["ai_package"]["carousel"] is None
    assert 4 <= len(status["ai_package"]["reel_edl"]["segments"]) <= 6

    rendered = status["rendered_package"]
    assert rendered["mode"] == "video_only"
    assert rendered["carousel_urls"] == []
    assert rendered["reel_url"] and rendered["reel_url"].endswith("reel_final.mp4")
    assert rendered["download_zip_url"].endswith(f"rush_pack_{moment_id}.zip")
    assert client.get(rendered["reel_url"]).status_code == 200

    zip_resp = client.get(rendered["download_zip_url"])
    assert zip_resp.status_code == 200
    with ZipFile(io.BytesIO(zip_resp.content)) as zf:
        assert zf.namelist() == ["reel_final.mp4", "caption.txt"]


def test_max_files_per_upload_raised_to_300():
    from api import moments as moments_module

    assert moments_module.MAX_FILES_PER_UPLOAD == 300
