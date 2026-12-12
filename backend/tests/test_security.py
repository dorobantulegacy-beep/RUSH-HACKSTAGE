from paths import STORAGE_DIR


def test_api_security_headers(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"


def test_storage_has_sandbox_csp(client):
    sample = STORAGE_DIR / "security-check.txt"
    sample.write_text("ok", encoding="utf-8")
    try:
        response = client.get("/storage/security-check.txt")
        assert response.status_code == 200
        assert response.headers["content-security-policy"] == "default-src 'none'; sandbox"
        assert response.headers["x-content-type-options"] == "nosniff"
    finally:
        sample.unlink(missing_ok=True)


def test_storage_path_traversal_is_blocked(client):
    for path in (
        "/storage/../main.py",
        "/storage/%2e%2e/main.py",
        "/storage/..%2fmain.py",
    ):
        response = client.get(path)
        assert response.status_code in (400, 404)
        assert b"FastAPI" not in response.content


def test_upload_file_count_limit(client, make_moment, monkeypatch):
    import api.moments as moments_module

    monkeypatch.setattr(moments_module, "MAX_FILES_PER_UPLOAD", 1)
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files=[
            ("files", ("a.jpg", b"123", "image/jpeg")),
            ("files", ("b.jpg", b"456", "image/jpeg")),
        ],
    )
    assert response.status_code == 422
    assert client.get(f"/api/moments/{moment['moment_id']}/status").json()["assets"] == []


def test_upload_total_size_limit_cleans_batch(client, make_moment, monkeypatch):
    import api.moments as moments_module

    monkeypatch.setattr(moments_module, "MAX_TOTAL_ASSET_BYTES", 10)
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/assets",
        files=[
            ("files", ("a.jpg", b"12345678", "image/jpeg")),
            ("files", ("b.jpg", b"12345678", "image/jpeg")),
        ],
    )
    assert response.status_code == 413
    assert client.get(f"/api/moments/{moment['moment_id']}/status").json()["assets"] == []


def test_cors_does_not_allow_credentials(client):
    response = client.options(
        "/api/festivals",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers.get("access-control-allow-credentials") in (None, "false")


def test_sql_injection_inputs_are_rejected(client):
    response = client.get("/api/feed", params={"format": "' OR 1=1--"})
    assert response.status_code == 422
    response = client.get("/api/feed", params={"sort": "liked; DROP TABLE feed_posts--"})
    assert response.status_code == 422


def test_upload_blocks_content_type_spoofing_extensions(client, make_moment):
    moment = make_moment()
    mid = moment["moment_id"]

    # Fișiere cu extensii periculoase dar Content-Type image/png falsificat -> 415!
    for filename, mime in (
        ("evil.html", "image/png"),
        ("xss.svg", "image/png"),
        ("payload.js", "image/jpeg"),
        ("dropper.exe", "video/mp4"),
        ("blob", "image/svg+xml"),
    ):
        resp = client.post(
            f"/api/moments/{mid}/assets",
            files={"files": (filename, b"fake-bytes", mime)},
        )
        assert resp.status_code == 415, f"{filename} ({mime}) trebuia respins cu 415"

    # Blob fără extensie dar cu MIME legitim (ex. upload cameră mobilă) -> acceptat cu extensie sigură
    ok = client.post(
        f"/api/moments/{mid}/assets",
        files={"files": ("blob", b"\xff\xd8\xff\xe0jpg", "image/jpeg")},
    )
    assert ok.status_code == 201
    assert ok.json()["assets"][0]["original_path"].endswith(".jpg")


def test_logo_rejects_empty_and_active_svg_xss(client):
    fid = client.post("/api/festivals", json={"name": "SVG Guard Fest"}).json()["festival"]["festival_id"]

    # Logo gol -> 422
    empty = client.post(
        f"/api/festivals/{fid}/logo",
        files={"file": ("logo.png", b"", "image/png")},
    )
    assert empty.status_code == 422

    # SVG cu script / handler inline / javascript: -> 422
    for payload in (
        b"<svg><script>alert(1)</script></svg>",
        b'<svg onload="alert(1)"></svg>',
        b'<svg><a href="javascript:alert(1)">x</a></svg>',
        b"<svg><foreignObject><body>x</body></foreignObject></svg>",
    ):
        bad = client.post(
            f"/api/festivals/{fid}/logo",
            files={"file": ("logo.svg", payload, "image/svg+xml")},
        )
        assert bad.status_code == 422


def test_health_503_does_not_leak_internal_exception(client, monkeypatch):
    import main as main_module
    from contextlib import contextmanager

    @contextmanager
    def _broken_db():
        raise RuntimeError(r"unable to open C:\secret\internal\rush.db")
        yield  # pragma: no cover

    monkeypatch.setattr(main_module, "db_session", _broken_db)
    resp = client.get("/api/health")
    assert resp.status_code == 503
    assert "secret" not in resp.text
    assert "rush.db" not in resp.text


def test_sanitize_error_detail_redacts_api_keys():
    from api.common import sanitize_error_detail

    fake_vertex = "AQ." + "FakeVertexTest000000000000"
    fake_ai = "AIza" + "FakeStudioTest000000000000"
    fake_bearer = "Bearer " + "tok_fake_unit_test_123456"
    clean = sanitize_error_detail(f"Failed with {fake_vertex} and {fake_ai} and {fake_bearer}")
    assert fake_vertex not in clean
    assert fake_ai not in clean
    assert "tok_fake_unit_test_123456" not in clean
    assert clean.count("[REDACTED]") == 3


def test_festival_and_brand_validation_bounds_and_control_chars(client):
    # Control chars și limite depășite -> 422
    assert client.post("/api/festivals", json={"name": "Bad\x00Name"}).status_code == 422
    assert client.post("/api/festivals", json={"name": "TooManyTags", "mandatory_hashtags": [f"#t{i}" for i in range(35)]}).status_code == 422
    assert client.put("/api/festivals/beach-please/brand", json={"ai_style_notes": "x" * 2500}).status_code == 422
    assert client.put("/api/festivals/beach-please/brand", json={"tone_of_voice": "ok\x00bad"}).status_code == 422


def test_upload_and_delete_blocked_while_moment_processing(client, make_moment, upload_asset):
    from db.connection import db_session

    moment = make_moment()
    mid = moment["moment_id"]
    asset = upload_asset(mid)

    with db_session() as conn:
        conn.execute("UPDATE moments SET status = 'rendering_media' WHERE moment_id = ?", (mid,))

    up = client.post(
        f"/api/moments/{mid}/assets",
        files={"files": ("new.jpg", b"123", "image/jpeg")},
    )
    assert up.status_code == 409

    dl = client.delete(f"/api/moments/{mid}/assets/{asset['file_id']}")
    assert dl.status_code == 409


def test_cors_rejects_invalid_ipv4_octets(client):
    resp = client.options(
        "/api/festivals",
        headers={
            "Origin": "http://192.168.999.1:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in resp.headers


def test_oversized_json_body_rejected_with_413(client, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "MAX_JSON_BODY_BYTES", 128)
    resp = client.post(
        "/api/festivals",
        json={"name": "Big", "tone_of_voice": "x" * 200},
    )
    assert resp.status_code == 413
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"] == "no-store"


def test_empty_asset_upload_rejected_with_422(client, make_moment):
    mid = make_moment()["moment_id"]
    resp = client.post(
        f"/api/moments/{mid}/assets",
        files={"files": ("empty.jpg", b"", "image/jpeg")},
    )
    assert resp.status_code == 422
    assert client.get(f"/api/moments/{mid}/status").json()["assets"] == []


def test_parse_extra_cors_origins_rejects_wildcards_and_bad_schemes():
    from main import _parse_extra_cors_origins

    parsed = _parse_extra_cors_origins(
        "https://demo-rush.trycloudflare.com/, *, http://evil.com/path, javascript:alert(1), https://rush.live:8443"
    )
    assert parsed == [
        "https://demo-rush.trycloudflare.com",
        "https://rush.live:8443",
    ]
