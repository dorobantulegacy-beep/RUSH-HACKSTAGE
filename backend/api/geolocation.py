"""Extracție metadate EXIF/FFprobe GPS și geofencing pe zone reale de festival (RUSH).

Suportă:
- Fotografii (.jpg/.jpeg/.webp/.png/.heic): blocul EXIF GPS IFD (0x8825) + DateTimeOriginal.
- Video (.mp4/.mov/.m4v/.webm/.mkv): tag-ul QuickTime ISO 6709 / Android location prin ffprobe.
- Geofencing real cu poligoane + Haversine pe Costinești (BEACH, PLEASE! 2026 NIBIRU),
  Cluj Arena (UNTOLD) și De Schorre (TOMORROWLAND).
"""
from __future__ import annotations

import json
import logging
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

logger = logging.getLogger("rush.geolocation")

_ISO6709_RE = re.compile(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)")
_EXIF_DT_RE = re.compile(r"^(\d{4}):(\d{2}):(\d{2})[ T](\d{2}:\d{2}:\d{2})")


@dataclass(frozen=True)
class ZoneGeofence:
    zone_id: str
    label: str
    lat: float
    lng: float
    map_x: float
    map_y: float
    polygon: tuple[tuple[float, float], ...]
    keywords: tuple[str, ...]
    is_internal: bool = False


# Coordonate reale Costinești (perimetrul NIBIRU 2026, nord de Epava Evangelia 43.9607, 28.6507,
# între linia ferată la Vest și țărmul Mării Negre la Est; centru ~43.9679° N, 28.6449° E).
BEACH_PLEASE_ZONES: tuple[ZoneGeofence, ...] = (
    ZoneGeofence(
        zone_id="main-stage",
        label="Main Stage",
        lat=43.9665,
        lng=28.6435,
        map_x=43.0,
        map_y=70.0,
        polygon=(
            (43.9672, 28.6424),
            (43.9672, 28.6447),
            (43.9656, 28.6447),
            (43.9656, 28.6424),
        ),
        keywords=("main stage", "mainstage", "catwalk", "golden circle", "meadow"),
    ),
    ZoneGeofence(
        zone_id="nibiru-arena",
        label="NIBIRU Arena",
        lat=43.9657,
        lng=28.6454,
        map_x=57.0,
        map_y=78.0,
        polygon=(
            (43.9663, 28.6447),
            (43.9663, 28.6463),
            (43.9649, 28.6463),
            (43.9649, 28.6447),
        ),
        keywords=("nibiru", "arena", "south stage"),
    ),
    ZoneGeofence(
        zone_id="the-essence",
        label="The Essence",
        lat=43.9677,
        lng=28.6487,
        map_x=83.0,
        map_y=55.0,
        polygon=(
            (43.9685, 28.6476),
            (43.9685, 28.6498),
            (43.9668, 28.6498),
            (43.9668, 28.6476),
        ),
        keywords=("essence", "the essence", "beachside"),
    ),
    ZoneGeofence(
        zone_id="vip",
        label="VIP",
        lat=43.9678,
        lng=28.6430,
        map_x=39.0,
        map_y=54.0,
        polygon=(
            (43.9688, 28.6420),
            (43.9688, 28.6442),
            (43.9672, 28.6442),
            (43.9672, 28.6420),
        ),
        keywords=("vip", "terrace", "ultra vip", "lounge"),
    ),
    ZoneGeofence(
        zone_id="hype-play",
        label="Hype Play",
        lat=43.9655,
        lng=28.6468,
        map_x=66.0,
        map_y=80.0,
        polygon=(
            (43.9662, 28.6463),
            (43.9662, 28.6477),
            (43.9648, 28.6477),
            (43.9648, 28.6463),
        ),
        keywords=("hype", "hype play", "gaming", "activity"),
    ),
    ZoneGeofence(
        zone_id="food-court",
        label="Food Court",
        lat=43.9671,
        lng=28.6469,
        map_x=70.0,
        map_y=62.0,
        polygon=(
            (43.9680, 28.6456),
            (43.9680, 28.6476),
            (43.9662, 28.6476),
            (43.9662, 28.6456),
        ),
        keywords=("food", "food court", "dome", "zipline", "bar"),
    ),
    ZoneGeofence(
        zone_id="camping",
        label="Camping",
        lat=43.9706,
        lng=28.6456,
        map_x=57.0,
        map_y=24.0,
        polygon=(
            (43.9718, 28.6444),
            (43.9718, 28.6475),
            (43.9694, 28.6475),
            (43.9694, 28.6444),
        ),
        keywords=("camp", "camping", "glamping", "tent"),
    ),
    ZoneGeofence(
        zone_id="main-entrance",
        label="Main Entrance",
        lat=43.9702,
        lng=28.6438,
        map_x=45.0,
        map_y=30.0,
        polygon=(
            (43.9711, 28.6426),
            (43.9711, 28.6446),
            (43.9695, 28.6446),
            (43.9695, 28.6426),
        ),
        keywords=("main entrance", "fast lane", "parking", "shuttle", "entrance"),
    ),
    ZoneGeofence(
        zone_id="beach-entrance",
        label="Beach Entrance",
        lat=43.9646,
        lng=28.6476,
        map_x=74.0,
        map_y=89.0,
        polygon=(
            (43.9652, 28.6467),
            (43.9652, 28.6488),
            (43.9638, 28.6488),
            (43.9638, 28.6467),
        ),
        keywords=("beach entrance", "beach", "sea", "coast"),
    ),
    ZoneGeofence(
        zone_id="media-point",
        label="Media Point",
        lat=43.9690,
        lng=28.6443,
        map_x=48.0,
        map_y=37.0,
        polygon=(
            (43.9694, 28.6436),
            (43.9694, 28.6451),
            (43.9685, 28.6451),
            (43.9685, 28.6436),
        ),
        keywords=("media point", "press", "uplink", "regie"),
        is_internal=True,
    ),
)

UNTOLD_ZONES: tuple[ZoneGeofence, ...] = (
    ZoneGeofence(
        zone_id="mainstage",
        label="Cluj Arena Mainstage",
        lat=46.7685,
        lng=23.5724,
        map_x=33.0,
        map_y=47.0,
        polygon=(
            (46.7696, 23.5708),
            (46.7696, 23.5740),
            (46.7673, 23.5740),
            (46.7673, 23.5708),
        ),
        keywords=("main", "cluj arena", "arena", "mainstage"),
    ),
    ZoneGeofence(
        zone_id="galaxy",
        label="Galaxy Stage",
        lat=46.7669,
        lng=23.5709,
        map_x=71.0,
        map_y=31.0,
        polygon=(
            (46.7676, 23.5698),
            (46.7676, 23.5720),
            (46.7660, 23.5720),
            (46.7660, 23.5698),
        ),
        keywords=("galaxy", "bt arena", "techno"),
    ),
    ZoneGeofence(
        zone_id="alchemy",
        label="Alchemy Stage",
        lat=46.7697,
        lng=23.5776,
        map_x=73.0,
        map_y=71.0,
        polygon=(
            (46.7706, 23.5762),
            (46.7706, 23.5790),
            (46.7688, 23.5790),
            (46.7688, 23.5762),
        ),
        keywords=("alchemy", "central park", "parcul central"),
    ),
    ZoneGeofence(
        zone_id="daydreaming",
        label="Daydreaming",
        lat=46.7688,
        lng=23.5806,
        map_x=30.0,
        map_y=78.0,
        polygon=(
            (46.7696, 23.5794),
            (46.7696, 23.5819),
            (46.7678, 23.5819),
            (46.7678, 23.5794),
        ),
        keywords=("daydream", "lake", "lac"),
    ),
    ZoneGeofence(
        zone_id="media-point",
        label="Media Point",
        lat=46.7678,
        lng=23.5746,
        map_x=89.0,
        map_y=55.0,
        polygon=(
            (46.7684, 23.5738),
            (46.7684, 23.5754),
            (46.7671, 23.5754),
            (46.7671, 23.5738),
        ),
        keywords=("media", "press", "hq"),
        is_internal=True,
    ),
)

TOMORROWLAND_ZONES: tuple[ZoneGeofence, ...] = (
    ZoneGeofence(
        zone_id="mainstage",
        label="Mainstage Bowl",
        lat=51.0914,
        lng=4.3854,
        map_x=76.0,
        map_y=31.0,
        polygon=(
            (51.0926, 4.3836),
            (51.0926, 4.3872),
            (51.0902, 4.3872),
            (51.0902, 4.3836),
        ),
        keywords=("main", "mainstage", "bowl"),
    ),
    ZoneGeofence(
        zone_id="freedom",
        label="Freedom Stage",
        lat=51.0894,
        lng=4.3792,
        map_x=20.0,
        map_y=30.0,
        polygon=(
            (51.0904, 4.3776),
            (51.0904, 4.3808),
            (51.0884, 4.3808),
            (51.0884, 4.3776),
        ),
        keywords=("freedom", "led hall"),
    ),
    ZoneGeofence(
        zone_id="atmosphere",
        label="Atmosphere",
        lat=51.0883,
        lng=4.3822,
        map_x=20.0,
        map_y=71.0,
        polygon=(
            (51.0892, 4.3808),
            (51.0892, 4.3836),
            (51.0874, 4.3836),
            (51.0874, 4.3808),
        ),
        keywords=("atmosphere", "big top"),
    ),
    ZoneGeofence(
        zone_id="core",
        label="Core Stage",
        lat=51.0898,
        lng=4.3869,
        map_x=52.0,
        map_y=68.0,
        polygon=(
            (51.0906, 4.3856),
            (51.0906, 4.3882),
            (51.0889, 4.3882),
            (51.0889, 4.3856),
        ),
        keywords=("core", "woods", "forest"),
    ),
    ZoneGeofence(
        zone_id="crystal",
        label="Crystal Garden",
        lat=51.0906,
        lng=4.3828,
        map_x=86.0,
        map_y=76.0,
        polygon=(
            (51.0914, 4.3816),
            (51.0914, 4.3840),
            (51.0898, 4.3840),
            (51.0898, 4.3816),
        ),
        keywords=("crystal", "library", "waterfront"),
    ),
)


def get_zones_for_festival(festival_id: str) -> tuple[ZoneGeofence, ...]:
    fid = (festival_id or "").lower()
    if "untold" in fid:
        return UNTOLD_ZONES
    if "tomorrowland" in fid:
        return TOMORROWLAND_ZONES
    return BEACH_PLEASE_ZONES


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distanța în metri între două coordonate WGS84."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _point_in_polygon(
    lat: float, lng: float, polygon: tuple[tuple[float, float], ...]
) -> bool:
    """Ray-casting point-in-polygon pe (lat, lng)."""
    inside = False
    n = len(polygon)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        yi, xi = polygon[i]
        yj, xj = polygon[j]
        if ((yi > lat) != (yj > lat)) and (
            lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def resolve_zone_from_gps(
    festival_id: str, lat: float, lng: float
) -> dict[str, Any]:
    """Clasifică un punct (lat, lng) în zona corespunzătoare de pe harta festivalului."""
    zones = get_zones_for_festival(festival_id)
    # 1. Verificare exactă Point-in-Polygon (preferă zonele publice față de cele interne la suprapunere)
    ordered_zones = sorted(zones, key=lambda z: (z.is_internal, z.zone_id))
    for zone in ordered_zones:
        if _point_in_polygon(lat, lng, zone.polygon):
            return {
                "zone_id": zone.zone_id,
                "location_label": zone.label,
                "confidence": 0.98,
                "distance_m": round(haversine_meters(lat, lng, zone.lat, zone.lng), 1),
                "in_grounds": True,
            }

    # 2. Cea mai apropiată zonă (Haversine)
    nearest = min(zones, key=lambda z: haversine_meters(lat, lng, z.lat, z.lng))
    dist_m = haversine_meters(lat, lng, nearest.lat, nearest.lng)

    if dist_m <= 160.0:
        confidence = round(max(0.72, 0.95 - dist_m / 650.0), 2)
        return {
            "zone_id": nearest.zone_id,
            "location_label": nearest.label,
            "confidence": confidence,
            "distance_m": round(dist_m, 1),
            "in_grounds": True,
        }

    if dist_m <= 2500.0:
        return {
            "zone_id": nearest.zone_id,
            "location_label": nearest.label,
            "confidence": 0.58,
            "distance_m": round(dist_m, 1),
            "in_grounds": True,
        }

    return {
        "zone_id": "off-site",
        "location_label": "Off-site",
        "confidence": 0.40,
        "distance_m": round(dist_m, 1),
        "in_grounds": False,
    }


def resolve_zone_from_label(
    festival_id: str, label: str | None
) -> ZoneGeofence | None:
    """Potrivește un text manual (ex: 'Food Court', 'VIP Terrace') la o zonă definită."""
    if not label or not label.strip():
        return None
    low = label.strip().lower()
    zones = get_zones_for_festival(festival_id)
    for zone in zones:
        if low == zone.zone_id or low == zone.label.lower():
            return zone
    for zone in zones:
        if any(kw in low for kw in zone.keywords):
            return zone
    return None


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return f if math.isfinite(f) else None
    if isinstance(val, tuple) and len(val) == 2:
        num, den = val
        if not den:
            return None
        f = float(num) / float(den)
        return f if math.isfinite(f) else None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _dms_to_decimal(dms: Any, ref: Any) -> float | None:
    if not isinstance(dms, (tuple, list)) or len(dms) < 3:
        return None
    deg = _to_float(dms[0])
    minutes = _to_float(dms[1])
    seconds = _to_float(dms[2])
    if deg is None or minutes is None or seconds is None:
        return None
    dec = abs(deg) + minutes / 60.0 + seconds / 3600.0
    ref_str = (
        ref.decode("ascii", errors="ignore").strip().upper()
        if isinstance(ref, (bytes, bytearray))
        else str(ref or "").strip().upper()
    )
    if ref_str in ("S", "W"):
        dec = -dec
    return round(dec, 6) if math.isfinite(dec) else None


def _normalize_exif_datetime(raw: Any) -> str | None:
    if not raw:
        return None
    text = (
        raw.decode("utf-8", errors="ignore").strip()
        if isinstance(raw, (bytes, bytearray))
        else str(raw).strip()
    )
    if not text:
        return None
    m = _EXIF_DT_RE.match(text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}"
    return text[:32]


def _extract_photo_metadata(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "latitude": None,
        "longitude": None,
        "captured_at": None,
    }
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return result

            # Captured timestamp: Exif IFD DateTimeOriginal (36867) -> root DateTime (306)
            exif_ifd = {}
            try:
                exif_ifd = exif.get_ifd(0x8769) or {}
            except Exception:
                exif_ifd = {}
            raw_dt = exif_ifd.get(36867) or exif_ifd.get(36868) or exif.get(306)
            result["captured_at"] = _normalize_exif_datetime(raw_dt)

            # GPS IFD (0x8825)
            gps_ifd: Any = None
            try:
                gps_ifd = exif.get_ifd(0x8825)
            except Exception:
                gps_ifd = None
            if not gps_ifd and isinstance(exif.get(34853), dict):
                gps_ifd = exif.get(34853)

            if isinstance(gps_ifd, dict) and gps_ifd:
                lat = _dms_to_decimal(gps_ifd.get(2), gps_ifd.get(1))
                lng = _dms_to_decimal(gps_ifd.get(4), gps_ifd.get(3))
                if (
                    lat is not None
                    and lng is not None
                    and -90.0 <= lat <= 90.0
                    and -180.0 <= lng <= 180.0
                    and not (lat == 0.0 and lng == 0.0)
                ):
                    result["latitude"] = lat
                    result["longitude"] = lng
    except Exception:
        logger.debug("Nu am putut citi EXIF GPS pentru %s", path.name, exc_info=True)
    return result


def _extract_video_metadata(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "latitude": None,
        "longitude": None,
        "captured_at": None,
    }
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return result
    try:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout:
            return result
        data = json.loads(proc.stdout)
        raw_tags = (data.get("format") or {}).get("tags") or {}
        tags = {str(k).lower(): str(v) for k, v in raw_tags.items() if v is not None}

        loc_raw = (
            tags.get("com.apple.quicktime.location.iso6709")
            or tags.get("location")
            or tags.get("location-eng")
        )
        if loc_raw:
            match = _ISO6709_RE.search(loc_raw)
            if match:
                lat = _to_float(match.group(1))
                lng = _to_float(match.group(2))
                if (
                    lat is not None
                    and lng is not None
                    and -90.0 <= lat <= 90.0
                    and -180.0 <= lng <= 180.0
                    and not (lat == 0.0 and lng == 0.0)
                ):
                    result["latitude"] = round(lat, 6)
                    result["longitude"] = round(lng, 6)

        created = tags.get("creation_time")
        if created:
            result["captured_at"] = created.strip()[:32]
    except Exception:
        logger.debug("Nu am putut citi metadatele GPS video pentru %s", path.name, exc_info=True)
    return result


def extract_media_metadata(path: Path, media_type: str) -> dict[str, Any]:
    """Extrage automat coordonate GPS + captured_at din EXIF (poze) sau QuickTime/ISO6709 (video)."""
    if media_type == "photo":
        return _extract_photo_metadata(path)
    return _extract_video_metadata(path)


def resolve_asset_location(
    festival_id: str,
    *,
    exif_meta: dict[str, Any] | None = None,
    form_lat: float | None = None,
    form_lng: float | None = None,
    form_label: str | None = None,
) -> dict[str, Any]:
    """Cascada de localizare la upload: EXIF GPS -> Device GPS -> Manual Label -> Unlocated."""
    meta = exif_meta or {}
    exif_lat = meta.get("latitude")
    exif_lng = meta.get("longitude")
    captured_at = meta.get("captured_at")

    # 1. EXIF / QuickTime GPS din fișier (prioritate absolută)
    if isinstance(exif_lat, (int, float)) and isinstance(exif_lng, (int, float)):
        geo = resolve_zone_from_gps(festival_id, float(exif_lat), float(exif_lng))
        return {
            "latitude": float(exif_lat),
            "longitude": float(exif_lng),
            "zone_id": geo["zone_id"],
            "location_label": geo["location_label"],
            "location_source": "exif_gps",
            "location_confidence": geo["confidence"],
            "captured_at": captured_at,
        }

    # 2. GPS de pe telefon / client (navigator.geolocation sau pin trimis)
    if isinstance(form_lat, (int, float)) and isinstance(form_lng, (int, float)):
        geo = resolve_zone_from_gps(festival_id, float(form_lat), float(form_lng))
        # Dacă clientul a trimis un label explicit descriptiv (ex: "Mainstage · Media Pit"),
        # îl păstrăm când e specific; altfel folosim numele zonei detectate din GPS.
        final_label = (
            form_label.strip()
            if form_label and form_label.strip()
            else geo["location_label"]
        )
        return {
            "latitude": float(form_lat),
            "longitude": float(form_lng),
            "zone_id": geo["zone_id"],
            "location_label": final_label,
            "location_source": "device_gps",
            "location_confidence": geo["confidence"],
            "captured_at": captured_at,
        }

    # 3. Zonă introdusă manual (fără GPS real în fișier sau pe device)
    if form_label and form_label.strip():
        matched = resolve_zone_from_label(festival_id, form_label)
        return {
            "latitude": None,
            "longitude": None,
            "zone_id": matched.zone_id if matched else None,
            "location_label": form_label.strip(),
            "location_source": "manual",
            "location_confidence": 0.70 if matched else 0.50,
            "captured_at": captured_at,
        }

    # 4. Nicio informație de locație
    return {
        "latitude": None,
        "longitude": None,
        "zone_id": None,
        "location_label": None,
        "location_source": "unlocated",
        "location_confidence": None,
        "captured_at": captured_at,
    }
