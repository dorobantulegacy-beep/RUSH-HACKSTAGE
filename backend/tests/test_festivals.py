import uuid


def _unique_name(prefix: str) -> str:
    return f"{prefix} {uuid.uuid4().hex[:6]}"


def test_seeded_festivals_have_counts(client):
    response = client.get("/api/festivals")
    assert response.status_code == 200
    festivals = {item["festival_id"]: item for item in response.json()["festivals"]}

    assert {"beach-please", "untold", "robotika"} <= set(festivals)
    beach = festivals["beach-please"]
    assert beach["name"] == "BEACH, PLEASE!"
    assert "posts_count" in beach
    assert "assets_count" in beach


def test_create_festival_brand_and_logo(client):
    name = _unique_name("Test Festival")
    response = client.post(
        "/api/festivals",
        json={
            "name": name,
            "edition": "2026",
            "location": "Test City",
            "primary_color": "#112233",
            "mandatory_hashtags": ["#TestFest"],
        },
    )
    assert response.status_code == 201, response.text
    festival = response.json()["festival"]
    festival_id = festival["festival_id"]

    channels = client.get(
        f"/api/chat/channels?scope=festival&festival_id={festival_id}"
    ).json()["channels"]
    assert len(channels) == 3
    assert {channel["name"] for channel in channels} == {
        "#general",
        "#foto-video",
        "#aprobare-live",
    }

    response = client.put(
        f"/api/festivals/{festival_id}/brand",
        json={"primary_color": "#ABCDEF", "mandatory_hashtags": ["#Updated"]},
    )
    assert response.status_code == 200
    brand = response.json()["brand_profile"]
    assert brand["primary_color"] == "#ABCDEF"
    assert brand["mandatory_hashtags"] == ["#Updated"]

    response = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert response.status_code == 200, response.text
    logo_path = response.json()["logo_path"]
    assert logo_path.endswith(".svg")
    assert client.get(logo_path).status_code == 200

    response = client.post(f"/api/festivals/{festival_id}/brand/analyze")
    assert response.status_code == 422


def test_create_festival_requires_name(client):
    response = client.post("/api/festivals", json={"name": ""})
    assert response.status_code == 422


def test_festival_name_is_trimmed(client):
    blank = client.post("/api/festivals", json={"name": "   "})
    assert blank.status_code == 422

    response = client.post(
        "/api/festivals", json={"name": "  Trimmed Festival  "}
    )
    assert response.status_code == 201
    assert response.json()["festival"]["name"] == "Trimmed Festival"


def test_logo_replacement_removes_old_file(client):
    name = _unique_name("Logo Festival")
    created = client.post("/api/festivals", json={"name": name}).json()
    festival_id = created["festival"]["festival_id"]

    first = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.png", b"png-bytes", "image/png")},
    )
    assert first.status_code == 200
    old_path = first.json()["logo_path"]
    assert client.get(old_path).status_code == 200

    second = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.svg", b"<svg/>", "image/svg+xml")},
    )
    assert second.status_code == 200
    new_path = second.json()["logo_path"]

    assert new_path != old_path
    assert client.get(old_path).status_code == 404
    assert client.get(new_path).status_code == 200


def test_logo_invalid_extension(client):
    created = client.post(
        "/api/festivals", json={"name": _unique_name("Logo Invalid")}
    ).json()
    festival_id = created["festival"]["festival_id"]

    response = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.txt", b"not-a-logo", "text/plain")},
    )
    assert response.status_code == 415


def test_logo_too_large(client, monkeypatch):
    import api.festivals as festivals_module

    monkeypatch.setattr(festivals_module, "MAX_LOGO_BYTES", 5)
    created = client.post(
        "/api/festivals", json={"name": _unique_name("Logo Big")}
    ).json()
    festival_id = created["festival"]["festival_id"]

    response = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.png", b"x" * 20, "image/png")},
    )
    assert response.status_code == 413


def test_logo_upload_failure_keeps_old_logo(client, monkeypatch):
    import api.festivals as festivals_module

    created = client.post(
        "/api/festivals", json={"name": _unique_name("Logo Keep")}
    ).json()
    festival_id = created["festival"]["festival_id"]

    first = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.png", b"old-logo", "image/png")},
    )
    assert first.status_code == 200
    old_path = first.json()["logo_path"]
    old_bytes = client.get(old_path).content

    monkeypatch.setattr(festivals_module, "MAX_LOGO_BYTES", 5)
    failed = client.post(
        f"/api/festivals/{festival_id}/logo",
        files={"file": ("logo.png", b"x" * 20, "image/png")},
    )
    assert failed.status_code == 413

    assert client.get(old_path).status_code == 200
    assert client.get(old_path).content == old_bytes


def test_primary_color_validation(client):
    invalid = client.post(
        "/api/festivals",
        json={"name": _unique_name("Color Invalid"), "primary_color": "red"},
    )
    assert invalid.status_code == 422

    created = client.post(
        "/api/festivals",
        json={"name": _unique_name("Color Valid"), "primary_color": "#abc"},
    )
    assert created.status_code == 201
    festival_id = created.json()["festival"]["festival_id"]

    invalid_brand = client.put(
        f"/api/festivals/{festival_id}/brand", json={"primary_color": "#12"}
    )
    assert invalid_brand.status_code == 422


def test_brand_analyze_uses_ai_engine(client, monkeypatch):
    import ai_engine.brand_analyzer as analyzer
    from ai_engine.schemas import BrandStyleAnalysis

    def fake_analyze(paths, brand, **kwargs):
        assert len(paths) == 2
        return BrandStyleAnalysis(
            ai_style_notes="Note AI despre lumini și compoziție.",
            recommended_visual_preset="clean_editorial",
            tone_rules=["Regula 1", "Regula 2"],
            suggested_cover_style="COVER CAPS",
            color_mood="cald, contrast puternic",
        )

    monkeypatch.setattr(analyzer, "analyze_brand_references", fake_analyze)

    created = client.post(
        "/api/festivals", json={"name": _unique_name("Brand Analyze")}
    ).json()
    festival_id = created["festival"]["festival_id"]

    too_few = client.post(
        f"/api/festivals/{festival_id}/brand/analyze",
        files=[("files", ("ref.png", b"one", "image/png"))],
    )
    assert too_few.status_code == 422

    response = client.post(
        f"/api/festivals/{festival_id}/brand/analyze",
        files=[
            ("files", ("ref1.png", b"one", "image/png")),
            ("files", ("ref2.png", b"two", "image/png")),
        ],
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["visual_preset"] == "Clean Editorial"
    assert body["ai_style_notes"].startswith("Note AI")

    festivals = {
        item["festival_id"]: item for item in client.get("/api/festivals").json()["festivals"]
    }
    assert festivals[festival_id]["ai_style_notes"].startswith("Note AI")
    assert festivals[festival_id]["visual_preset"] == "Clean Editorial"


def test_list_festival_moments_auth_order_and_batch_assets(client, make_moment):
    # Festival protejat cu parolă -> GET /moments cere token valid
    created = client.post(
        "/api/festivals",
        json={"name": _unique_name("Inbox Fest"), "password": "secret-pass"},
    )
    assert created.status_code == 201, created.text
    festival_id = created.json()["festival"]["festival_id"]
    token = created.json()["token"]
    headers = {"X-Festival-Token": token}

    unauth = client.get(f"/api/festivals/{festival_id}/moments")
    assert unauth.status_code == 401

    assert client.get("/api/festivals/does-not-exist/moments").status_code == 404

    m1 = make_moment(
        festival_id=festival_id,
        artist_name="First Artist",
        stage_name="Main Stage",
        headers=headers,
    )
    m2 = make_moment(
        festival_id=festival_id,
        artist_name="Don Toliver",
        stage_name="NIBIRU Arena",
        headers=headers,
    )

    up = client.post(
        f"/api/moments/{m2['moment_id']}/assets",
        files={"files": ("shot_01.jpg", b"\xff\xd8\xff\xe0rush-inbox", "image/jpeg")},
        data={
            "source": "mobile_qr",
            "contributor_tag": "iPhone 16 Pro · Pit",
            "creator_name": "Andrei",
            "creator_role": "photographer",
            "location_label": "NIBIRU Arena · Pit",
            "latitude": "43.9661",
            "longitude": "28.6458",
        },
        headers=headers,
    )
    assert up.status_code == 201, up.text

    resp = client.get(f"/api/festivals/{festival_id}/moments", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["festival_id"] == festival_id
    moments = body["moments"]
    assert len(moments) == 2
    # Ordine descrescătoare (cel mai recent primul)
    assert moments[0]["moment_id"] == m2["moment_id"]
    assert moments[1]["moment_id"] == m1["moment_id"]

    newest = moments[0]
    assert newest["artist_name"] == "Don Toliver"
    assert newest["stage_name"] == "NIBIRU Arena"
    assert newest["assets_count"] == 1
    assert len(newest["assets"]) == 1
    asset = newest["assets"][0]
    assert asset["name"] == "shot_01.jpg"
    assert asset["contributor_tag"] == "iPhone 16 Pro · Pit"
    assert asset["creator_name"] == "Andrei"
    assert asset["creator_role"] == "photographer"
    assert asset["location_label"] == "NIBIRU Arena · Pit"
    assert abs(asset["latitude"] - 43.9661) < 1e-4
    assert abs(asset["longitude"] - 28.6458) < 1e-4
    assert "ai_package" in newest
    assert "rendered_package" in newest
    assert "error_message" in newest
    assert "error" in newest

    # Limit parameter works
    limited = client.get(
        f"/api/festivals/{festival_id}/moments?limit=1", headers=headers
    ).json()
    assert len(limited["moments"]) == 1
    assert limited["moments"][0]["moment_id"] == m2["moment_id"]
