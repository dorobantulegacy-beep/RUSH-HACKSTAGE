from paths import STORAGE_DIR


def test_upload_photo_and_status(client, make_moment, upload_asset):
    moment = make_moment()
    asset = upload_asset(moment["moment_id"])

    assert asset["media_type"] == "photo"
    assert asset["original_path"].startswith(
        f"/storage/raw/beach-please/{moment['moment_id']}/"
    )
    assert asset["size_bytes"] > 0

    response = client.get(f"/api/moments/{moment['moment_id']}/status")
    assert response.status_code == 200
    status = response.json()
    assert status["status"] == "uploading"
    assert len(status["assets"]) == 1
    assert status["ai_package"] is None
    assert status["rendered_package"] is None


def test_range_request_on_uploaded_file(client, make_moment, upload_asset):
    content = b"0123456789abcdef"
    moment = make_moment()
    asset = upload_asset(moment["moment_id"], content=content)

    response = client.get(asset["original_path"], headers={"Range": "bytes=0-3"})
    assert response.status_code == 206
    assert response.content == content[:4]
    assert response.headers["content-range"] == f"bytes 0-3/{len(content)}"


def test_classify_video_and_live(make_moment, upload_asset):
    moment = make_moment()

    video = upload_asset(
        moment["moment_id"],
        filename="clip.mp4",
        content=b"video-bytes",
        content_type="video/mp4",
    )
    assert video["media_type"] == "video"

    live = upload_asset(
        moment["moment_id"],
        filename="live_set.mp4",
        content=b"live-bytes",
        content_type="video/mp4",
    )
    assert live["media_type"] == "live"


def test_delete_asset_removes_file(client, make_moment, upload_asset):
    moment = make_moment()
    asset = upload_asset(moment["moment_id"])
    url = asset["original_path"]
    assert client.get(url).status_code == 200

    response = client.delete(
        f"/api/moments/{moment['moment_id']}/assets/{asset['file_id']}"
    )
    assert response.status_code == 200
    assert client.get(url).status_code == 404

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert status["assets"] == []


def test_upload_invalid_type(client, make_moment):
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files={"files": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_multi_upload_does_not_save_partial_batch(client, make_moment):
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files=[
            ("files", ("ok.jpg", b"poza", "image/jpeg")),
            ("files", ("bad.txt", b"text", "text/plain")),
        ],
    )
    assert response.status_code == 415

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert status["assets"] == []


def test_upload_too_large(client, make_moment, monkeypatch):
    import api.moments as moments_module

    monkeypatch.setattr(moments_module, "MAX_ASSET_BYTES", 10)
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files={"files": ("big.jpg", b"x" * 100, "image/jpeg")},
    )
    assert response.status_code == 413


def test_batch_size_failure_cleans_all_files(client, make_moment, monkeypatch):
    import api.moments as moments_module

    monkeypatch.setattr(moments_module, "MAX_ASSET_BYTES", 10)
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files=[
            ("files", ("ok.jpg", b"12345", "image/jpeg")),
            ("files", ("big.jpg", b"x" * 100, "image/jpeg")),
        ],
    )
    assert response.status_code == 413

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert status["assets"] == []

    raw_dir = STORAGE_DIR / "raw" / "beach-please" / moment["moment_id"]
    assert not raw_dir.exists() or not any(raw_dir.iterdir())


def test_asset_order_matches_upload_order(client, make_moment, upload_asset):
    moment = make_moment()
    uploaded_ids = []
    for index, filename in enumerate(("a.jpg", "b.jpg", "c.jpg")):
        asset = upload_asset(
            moment["moment_id"], filename=filename, content=f"file-{index}".encode()
        )
        uploaded_ids.append(asset["file_id"])

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert [asset["file_id"] for asset in status["assets"]] == uploaded_ids


def test_upload_to_unknown_moment(client):
    response = client.post(
        "/api/moments/does-not-exist/assets",
        files={"files": ("photo.jpg", b"x", "image/jpeg")},
    )
    assert response.status_code == 404


def test_delete_unknown_asset(client, make_moment):
    moment = make_moment()
    response = client.delete(
        f"/api/moments/{moment['moment_id']}/assets/does-not-exist"
    )
    assert response.status_code == 404
