import io
import sys
import types
from pathlib import Path

import pytest

from paths import STORAGE_DIR


def _fake_media_engine(monkeypatch, calls):
    module = types.ModuleType("media_engine.preprocessor")

    def make_photo_thumb(src, dst, max_dim=1024):
        calls["thumb"] = (str(src), str(dst), max_dim)
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"thumb")

    def make_video_proxy(src, dst):
        calls["proxy"] = (str(src), str(dst))
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"proxy")

    def get_video_metadata(src):
        calls["metadata"] = str(src)
        return {"duration_sec": 12.5, "width": 1080, "height": 1920}

    module.make_photo_thumb = make_photo_thumb
    module.make_video_proxy = make_video_proxy
    module.get_video_metadata = get_video_metadata

    package = types.ModuleType("media_engine")
    package.__path__ = []
    package.preprocessor = module

    monkeypatch.setitem(sys.modules, "media_engine", package)
    monkeypatch.setitem(sys.modules, "media_engine.preprocessor", module)


def test_photo_upload_calls_thumb_hook(client, make_moment, upload_asset, monkeypatch):
    calls = {}
    _fake_media_engine(monkeypatch, calls)

    moment = make_moment()
    asset = upload_asset(moment["moment_id"], filename="photo.jpg", content=b"poza")

    assert asset["thumb_path"].startswith("/storage/thumbs/")
    assert Path(STORAGE_DIR / asset["thumb_path"].removeprefix("/storage/")).is_file()
    assert calls["thumb"][2] == 1024


def test_video_upload_calls_proxy_and_metadata_hooks(
    client, make_moment, upload_asset, monkeypatch
):
    calls = {}
    _fake_media_engine(monkeypatch, calls)

    moment = make_moment()
    asset = upload_asset(
        moment["moment_id"],
        filename="clip.mp4",
        content=b"video",
        content_type="video/mp4",
    )

    assert asset["proxy_path"].startswith("/storage/proxies/")
    assert Path(STORAGE_DIR / asset["proxy_path"].removeprefix("/storage/")).is_file()
    assert asset["duration_sec"] == 12.5
    assert asset["width"] == 1080
    assert asset["height"] == 1920


def test_upload_without_media_engine_keeps_original_only(
    client, make_moment, upload_asset
):
    moment = make_moment()
    asset = upload_asset(moment["moment_id"])

    assert asset["thumb_path"] is None
    assert asset["proxy_path"] is None
    assert asset["duration_sec"] is None


def test_batch_failure_cleans_generated_thumbs(client, make_moment, monkeypatch):
    import api.moments as moments_module

    calls = {}
    _fake_media_engine(monkeypatch, calls)
    monkeypatch.setattr(moments_module, "MAX_ASSET_BYTES", 10)

    moment = make_moment()
    thumbs_dir = STORAGE_DIR / "thumbs"
    before = set(thumbs_dir.glob("*")) if thumbs_dir.exists() else set()

    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files=[
            ("files", ("ok.jpg", b"12345", "image/jpeg")),
            ("files", ("big.jpg", b"x" * 100, "image/jpeg")),
        ],
    )
    assert response.status_code == 413

    after = set(thumbs_dir.glob("*")) if thumbs_dir.exists() else set()
    assert after == before
    assert client.get(f"/api/moments/{moment['moment_id']}/status").json()["assets"] == []


def test_thumbnail_failure_cleans_partial_file(
    client, make_moment, upload_asset, monkeypatch
):
    module = types.ModuleType("media_engine.preprocessor")
    def make_photo_thumb(src, dst, max_dim=1024):
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"partial")
        raise RuntimeError("thumbnail failed")

    def make_video_proxy(src, dst):
        raise AssertionError("nu ar trebui apelat pentru poză")

    def get_video_metadata(src):
        return {}

    module.make_photo_thumb = make_photo_thumb
    module.make_video_proxy = make_video_proxy
    module.get_video_metadata = get_video_metadata
    package = types.ModuleType("media_engine")
    package.__path__ = []
    package.preprocessor = module
    monkeypatch.setitem(sys.modules, "media_engine", package)
    monkeypatch.setitem(sys.modules, "media_engine.preprocessor", module)

    thumbs_dir = STORAGE_DIR / "thumbs"
    before = set(thumbs_dir.glob("*")) if thumbs_dir.exists() else set()

    moment = make_moment()
    asset = upload_asset(moment["moment_id"])

    assert asset["thumb_path"] is None
    after = set(thumbs_dir.glob("*")) if thumbs_dir.exists() else set()
    assert after == before


def test_real_media_engine_photo_thumb(client, make_moment, upload_asset):
    pytest.importorskip("media_engine.preprocessor")
    image_module = pytest.importorskip("PIL.Image")

    buffer = io.BytesIO()
    image_module.new("RGB", (640, 480), (220, 40, 90)).save(buffer, format="PNG")

    moment = make_moment()
    asset = upload_asset(
        moment["moment_id"],
        filename="real-photo.png",
        content=buffer.getvalue(),
        content_type="image/png",
    )

    assert asset["thumb_path"] is not None
    thumb = Path(STORAGE_DIR / asset["thumb_path"].removeprefix("/storage/"))
    assert thumb.is_file()
    with image_module.open(thumb) as rendered:
        assert max(rendered.size) <= 1024
