"""Teste pentru extracția automată EXIF GPS + geofencing pe zonele reale Beach, Please! 2026 (Costinești)."""
import io
import uuid

from PIL import Image

from api.geolocation import BEACH_PLEASE_ZONES, resolve_zone_from_gps


def _decimal_to_dms(value: float) -> tuple[float, float, float]:
    abs_val = abs(value)
    deg = int(abs_val)
    rem = (abs_val - deg) * 60.0
    minutes = int(rem)
    seconds = (rem - minutes) * 60.0
    return (float(deg), float(minutes), round(seconds, 4))


def _make_jpeg_with_exif_gps(
    lat: float, lng: float, captured_at: str = "2026:07:10 22:14:12"
) -> bytes:
    img = Image.new("RGB", (120, 120), (240, 82, 26))
    exif = Image.Exif()
    exif[306] = captured_at
    gps_ifd = {
        1: "N" if lat >= 0 else "S",
        2: _decimal_to_dms(lat),
        3: "E" if lng >= 0 else "W",
        4: _decimal_to_dms(lng),
    }
    exif[34853] = gps_ifd
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_all_beach_please_2026_zones_geofence_accurately():
    for zone in BEACH_PLEASE_ZONES:
        res = resolve_zone_from_gps("beach-please", zone.lat, zone.lng)
        assert res["in_grounds"] is True
        assert res["zone_id"] == zone.zone_id, f"Expected {zone.zone_id}, got {res}"
        assert res["location_label"] == zone.label
        assert res["confidence"] >= 0.95

    # Off-site (București)
    offsite = resolve_zone_from_gps("beach-please", 44.4268, 26.1025)
    assert offsite["in_grounds"] is False
    assert offsite["zone_id"] == "off-site"


def test_upload_auto_extracts_exif_gps_and_assigns_festival_zone(client, make_moment):
    moment = make_moment(festival_id="beach-please", artist_name="Don Toliver", stage_name="Main Stage")
    mid = moment["moment_id"]

    # Poze reale cu EXIF GPS în Main Stage, The Essence, Food Court și VIP
    files = [
        ("files", ("main_shot.jpg", _make_jpeg_with_exif_gps(43.9665, 28.6435), "image/jpeg")),
        ("files", ("essence_shot.jpg", _make_jpeg_with_exif_gps(43.9677, 28.6487), "image/jpeg")),
        ("files", ("food_shot.jpg", _make_jpeg_with_exif_gps(43.9671, 28.6469), "image/jpeg")),
        ("files", ("vip_shot.jpg", _make_jpeg_with_exif_gps(43.9678, 28.6430), "image/jpeg")),
    ]
    up = client.post(f"/api/moments/{mid}/assets", files=files, data={"source": "desktop"})
    assert up.status_code == 201, up.text
    assets = up.json()["assets"]
    assert len(assets) == 4

    expected = [
        ("main-stage", "Main Stage"),
        ("the-essence", "The Essence"),
        ("food-court", "Food Court"),
        ("vip", "VIP"),
    ]
    for asset, (exp_zone, exp_label) in zip(assets, expected):
        assert asset["zone_id"] == exp_zone, asset
        assert asset["location_label"] == exp_label
        assert asset["location_source"] == "exif_gps"
        assert asset["location_confidence"] >= 0.95
        assert asset["captured_at"] == "2026-07-10T22:14:12"
        assert asset["latitude"] is not None and asset["longitude"] is not None


def test_upload_device_gps_manual_unlocated_and_patch_location(client, make_moment):
    created = client.post(
        "/api/festivals",
        json={"name": f"GeoAuth {uuid.uuid4().hex[:6]}", "password": "geo-pass"},
    ).json()
    fid = created["festival"]["festival_id"]
    headers = {"X-Festival-Token": created["token"]}

    moment = make_moment(festival_id=fid, artist_name="Travis", stage_name="NIBIRU Arena", headers=headers)
    mid = moment["moment_id"]

    # 1. Fără EXIF dar cu device GPS (Food Court) -> device_gps
    plain_img = io.BytesIO()
    Image.new("RGB", (64, 64), (10, 20, 30)).save(plain_img, format="JPEG")
    plain_bytes = plain_img.getvalue()

    up_dev = client.post(
        f"/api/moments/{mid}/assets",
        files={"files": ("phone_no_exif.jpg", plain_bytes, "image/jpeg")},
        data={"latitude": "43.9671", "longitude": "28.6469"},
        headers=headers,
    )
    assert up_dev.status_code == 201, up_dev.text
    a_dev = up_dev.json()["assets"][0]
    assert a_dev["zone_id"] == "food-court"
    assert a_dev["location_label"] == "Food Court"
    assert a_dev["location_source"] == "device_gps"

    # 2. Fără GPS și fără label -> unlocated
    up_none = client.post(
        f"/api/moments/{mid}/assets",
        files={"files": ("dslr_no_gps.jpg", plain_bytes, "image/jpeg")},
        headers=headers,
    )
    assert up_none.status_code == 201, up_none.text
    a_none = up_none.json()["assets"][0]
    assert a_none["zone_id"] is None
    assert a_none["location_source"] == "unlocated"

    # 3. PATCH /location fără token -> 401
    unauth = client.patch(
        f"/api/moments/{mid}/assets/{a_none['file_id']}/location",
        json={"latitude": 43.9657, "longitude": 28.6454},
    )
    assert unauth.status_code == 401

    # 4. PATCH /location cu coordonate NIBIRU Arena -> 200 și persistă în status
    patched = client.patch(
        f"/api/moments/{mid}/assets/{a_none['file_id']}/location",
        json={"latitude": 43.9657, "longitude": 28.6454},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    a_upd = patched.json()["asset"]
    assert a_upd["zone_id"] == "nibiru-arena"
    assert a_upd["location_label"] == "NIBIRU Arena"
    assert a_upd["location_source"] == "manual"
