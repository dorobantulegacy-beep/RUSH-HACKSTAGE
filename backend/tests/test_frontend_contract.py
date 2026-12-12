"""Teste de contract end-to-end între frontend-ul O1 (api.ts / page.tsx / MobileUploadClient / BrandDnaStudio) și backend-ul O3."""
import io
import uuid

from PIL import Image


def _make_png_bytes(color: tuple[int, int, int] = (255, 90, 31)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


def test_create_festival_supports_custom_id_secondary_color_and_top_level_token(client):
    slug = f"electric-{uuid.uuid4().hex[:6]}"
    resp = client.post(
        "/api/festivals",
        json={
            "festival_id": slug,
            "name": "ELECTRIC DEMO",
            "edition": "2026",
            "location": "Bonțida",
            "primary_color": "#FF5A1F",
            "secondary_color": "#F2F1EC",
            "font_family": "Bricolage Grotesque",
            "visual_preset": "neon_high_contrast",
            "watermark_position": "bottom_right",
            "password": "EC-PASS-26",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["festival"]["festival_id"] == slug
    assert data["festival"]["secondary_color"] == "#F2F1EC"
    assert data["brand_profile"]["secondary_color"] == "#F2F1EC"
    assert data["festival"]["has_password"] is True
    assert "password_hash" not in data["festival"]
    # Compatibilitate api.ts L441: token disponibil și la top-level, și în auth.token
    assert data["token"] == data["auth"]["token"]

    # Compatibilitate page.tsx L358: X-Festival-Token cu parola imediat după creare
    upd = client.put(
        f"/api/festivals/{slug}/brand",
        json={"secondary_color": "#112233", "visual_preset": "clean_editorial"},
        headers={"X-Festival-Token": "EC-PASS-26"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["festival"]["secondary_color"] == "#112233"

    # Logo returnează atât logo_path, cât și logo_url
    logo = client.post(
        f"/api/festivals/{slug}/logo",
        files={"file": ("logo.png", _make_png_bytes(), "image/png")},
        headers={"X-Festival-Token": "EC-PASS-26"},
    )
    assert logo.status_code == 200, logo.text
    assert logo.json()["logo_url"] == logo.json()["logo_path"]

    # Unlock returnează unlocked=True + token valid
    un = client.post(
        f"/api/festivals/{slug}/unlock",
        json={"password": "EC-PASS-26"},
    )
    assert un.status_code == 200, un.text
    assert un.json()["unlocked"] is True
    assert un.json()["token"]

    # Rotirea parolei invalidează instant vechea parolă în X-Festival-Token
    rot = client.put(
        f"/api/festivals/{slug}/brand",
        json={"password": "EC-NEW-PASS-26"},
        headers={"X-Festival-Token": "EC-PASS-26"},
    )
    assert rot.status_code == 200
    assert rot.json()["token"]
    assert (
        client.put(
            f"/api/festivals/{slug}/brand",
            json={"primary_color": "#ABCDEF"},
            headers={"X-Festival-Token": "EC-PASS-26"},
        ).status_code
        == 401
    )


def test_password_fallback_header_is_rate_limited(client, monkeypatch):
    import api.auth as auth_module

    monkeypatch.setattr(auth_module, "MAX_FAILED_AUTH_ATTEMPTS", 3)
    created = client.post(
        "/api/festivals",
        json={"name": f"HdrLimit {uuid.uuid4().hex[:6]}", "password": "real-pass-99"},
    ).json()
    fid = created["festival"]["festival_id"]

    for _ in range(3):
        r = client.put(
            f"/api/festivals/{fid}/brand",
            json={"visual_preset": "Noir Backstage"},
            headers={"X-Festival-Token": "wrong-guess"},
        )
        assert r.status_code == 401

    throttled = client.put(
        f"/api/festivals/{fid}/brand",
        json={"visual_preset": "Noir Backstage"},
        headers={"X-Festival-Token": "real-pass-99"},
    )
    assert throttled.status_code == 429


def test_brandbook_and_socials_extraction_endpoints(client):
    created = client.post(
        "/api/festivals",
        json={"name": f"BrandLab {uuid.uuid4().hex[:6]}", "password": "brand-pass"},
    ).json()
    fid = created["festival"]["festival_id"]
    org_token = created["token"]
    mem_token = client.post(
        f"/api/festivals/{fid}/unlock",
        json={"password": "brand-pass", "role": "Fotograf"},
    ).json()["token"]

    # RBAC: fără token -> 401; member -> 403
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-brandbook",
            files={"file": ("guide.png", _make_png_bytes(), "image/png")},
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-brandbook",
            files={"file": ("guide.png", _make_png_bytes(), "image/png")},
            headers={"X-Festival-Token": mem_token},
        ).status_code
        == 403
    )

    # Imagine PNG reală -> extrage paletă reală cu Pillow și persistă în DB
    img_res = client.post(
        f"/api/festivals/{fid}/brand/extract-brandbook",
        files={"file": ("brand_ref.png", _make_png_bytes((255, 90, 31)), "image/png")},
        headers={"X-Festival-Token": org_token},
    )
    assert img_res.status_code == 200, img_res.text
    body = img_res.json()
    assert body["primary_color"].startswith("#")
    assert len(body["color_palette"]) == 4
    assert body["detected_sources"] == ["Brandbook (brand_ref.png)"]
    assert body["brand_profile"]["festival_id"] == fid

    # PDF cu culori hex, font și hashtag -> extrase fără execuție externă
    fake_pdf = b"%PDF-1.4\nBrand colors #7C3AED #F2F1EC Font Montserrat #BrandLab26\n%%EOF"
    pdf_res = client.post(
        f"/api/festivals/{fid}/brand/extract-brandbook",
        files={"file": ("manual.pdf", fake_pdf, "application/pdf")},
        headers={"X-Festival-Token": org_token},
    )
    assert pdf_res.status_code == 200, pdf_res.text
    pbody = pdf_res.json()
    assert "#7C3AED" in pbody["color_palette"]
    assert pbody["font_family"] == "Montserrat"
    assert "#BrandLab26" in pbody["mandatory_hashtags"]

    # Tip neacceptat -> 415; fișier gol -> 422; imagine/PDF corupt -> 422 (nu 500)
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-brandbook",
            files={"file": ("evil.html", b"<script>x</script>", "text/html")},
            headers={"X-Festival-Token": org_token},
        ).status_code
        == 415
    )
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-brandbook",
            files={"file": ("empty.pdf", b"", "application/pdf")},
            headers={"X-Festival-Token": org_token},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-brandbook",
            files={"file": ("corrupt.png", b"not-a-real-png", "image/png")},
            headers={"X-Festival-Token": org_token},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-brandbook",
            files={"file": ("fake.pdf", b"<html>not pdf</html>", "application/pdf")},
            headers={"X-Festival-Token": org_token},
        ).status_code
        == 422
    )

    # Extract socials: RBAC + validare + SSRF-free extraction
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-socials",
            json={"instagram": "https://instagram.com/brandlab"},
            headers={"X-Festival-Token": mem_token},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-socials",
            json={"instagram": "javascript:alert(1)"},
            headers={"X-Festival-Token": org_token},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/festivals/{fid}/brand/extract-socials",
            json={},
            headers={"X-Festival-Token": org_token},
        ).status_code
        == 422
    )

    soc = client.post(
        f"/api/festivals/{fid}/brand/extract-socials",
        json={
            "instagram": "https://instagram.com/brandlabfest",
            "tiktok": "https://tiktok.com/@brandlabfest",
            "website": "https://brandlab.ro",
        },
        headers={"X-Festival-Token": org_token},
    )
    assert soc.status_code == 200, soc.text
    sbody = soc.json()
    assert "Instagram (@brandlabfest)" in sbody["detected_sources"]
    assert "TikTok (@brandlabfest)" in sbody["detected_sources"]
    assert "Website (brandlab.ro)" in sbody["detected_sources"]
    assert "#brandlabfest" in [t.lower() for t in sbody["mandatory_hashtags"]]


def test_upload_assets_persists_live_map_gps_and_creator_metadata(client, make_moment):
    moment = make_moment()
    mid = moment["moment_id"]

    up = client.post(
        f"/api/moments/{mid}/assets",
        files=[
            ("files", ("pit_shot.jpg", _make_png_bytes(), "image/jpeg")),
            ("files", ("pgm_mainstage.mp4", b"fake-video-bytes", "video/mp4")),
        ],
        data={
            "source": "mobile_qr",
            "contributor_tag": "Vlad (Pit)",
            "creator_name": "Vlad",
            "creator_role": "photographer",
            "location_label": "Mainstage Pit",
            "latitude": "43.9491",
            "longitude": "28.6365",
        },
    )
    assert up.status_code == 201, up.text
    assets = up.json()["assets"]
    assert len(assets) == 2
    assert assets[0]["name"] == "pit_shot.jpg"
    assert assets[0]["contributor_tag"] == "Vlad (Pit)"
    assert assets[0]["creator_name"] == "Vlad"
    assert assets[0]["creator_role"] == "photographer"
    assert assets[0]["location_label"] == "Mainstage Pit"
    assert assets[0]["latitude"] == 43.9491
    assert assets[0]["longitude"] == 28.6365
    assert "thumb_url" in assets[0]
    assert assets[1]["media_type"] == "live"  # hint "pgm" din MobileUploadClient

    # Persistență verificată în GET /status
    st = client.get(f"/api/moments/{mid}/status").json()
    assert len(st["assets"]) == 2
    assert st["assets"][0]["location_label"] == "Mainstage Pit"
    assert st["assets"][0]["latitude"] == 43.9491

    # Validări GPS și creator_role invalide -> 422
    assert (
        client.post(
            f"/api/moments/{mid}/assets",
            files={"files": ("bad.jpg", b"123", "image/jpeg")},
            data={"latitude": "120.5"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/moments/{mid}/assets",
            files={"files": ("bad.jpg", b"123", "image/jpeg")},
            data={"creator_role": "hacker"},
        ).status_code
        == 422
    )
