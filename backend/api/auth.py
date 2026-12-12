"""Autentificare opțională per festival (I1 — parolă per festival + roluri organizer/member).

- Festivalurile fără `password_hash` rămân accesibile direct (demo rapid).
- Festivalurile cu parolă cer token în:
  1. `Authorization: Bearer <token>`
  2. `X-Festival-Token: <token>`
  3. `?token=<token>` (opțional)
- Roluri permise: `organizer` (editare Brand DNA / logo / brand analyze) și `member` (momente, upload, chat privat, publish).
"""
import hashlib
import hmac
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import HTTPException, Request

from api.common import new_id, require_festival

VALID_ROLES = ("organizer", "member")
RoleType = Literal["organizer", "member"]

# Mapare roluri UI (ecran Login RUSH: Organizator / Social Media / Fotograf / Videograf)
# -> rol intern strict de autorizare ('organizer' | 'member') + etichetă curată pentru UI.
ROLE_ALIAS_MAP: dict[str, tuple[RoleType, str]] = {
    "organizer": ("organizer", "Organizator"),
    "organizator": ("organizer", "Organizator"),
    "member": ("member", "Membru"),
    "membru": ("member", "Membru"),
    "social media": ("member", "Social Media"),
    "social_media": ("member", "Social Media"),
    "social-media": ("member", "Social Media"),
    "fotograf": ("member", "Fotograf"),
    "photographer": ("member", "Fotograf"),
    "videograf": ("member", "Videograf"),
    "videographer": ("member", "Videograf"),
}

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1

AUTH_RATE_WINDOW_SEC = 60.0
MAX_FAILED_AUTH_ATTEMPTS = 10
MAX_JOIN_ATTEMPTS_PER_WINDOW = 60
_MAX_TRACKED_RATE_KEYS = 2048
_MAX_VERIFIED_PASS_CACHE = 512
_AUTH_RATE_LOCK = threading.Lock()
_FAILED_AUTH_ATTEMPTS: dict[tuple[str, str], list[float]] = {}
_JOIN_ATTEMPTS: dict[str, list[float]] = {}
_VERIFIED_PASS_CACHE: dict[tuple[str, str, str], float] = {}
_BEARER_HEADERS = {"WWW-Authenticate": "Bearer"}


def normalize_team_role(raw_role: str | None) -> tuple[RoleType, str]:
    """Validează și mapează rolul din UI către ('organizer'|'member', team_role_label)."""
    if raw_role is None:
        return "member", "Membru"
    key = " ".join(raw_role.strip().lower().split())
    mapped = ROLE_ALIAS_MAP.get(key)
    if mapped is None:
        raise ValueError(
            "Rol invalid. Permise: organizer/Organizator, member, Social Media, Fotograf, Videograf."
        )
    return mapped


def token_ttl_hours() -> int:
    raw = os.environ.get("RUSH_TOKEN_TTL_HOURS", "24").strip()
    try:
        return int(raw)
    except ValueError:
        return 24


def _is_token_expired(created_at: str | None) -> bool:
    ttl = token_ttl_hours()
    if ttl <= 0 or not created_at:
        return False
    try:
        issued = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return datetime.now(timezone.utc) - issued > timedelta(hours=ttl)


def client_ip_from_request(request: Request | None) -> str:
    if request is None or request.client is None or not request.client.host:
        return "unknown"
    return request.client.host


def _prune_rate_bucket(key: tuple[str, str], now: float) -> list[float]:
    cutoff = now - AUTH_RATE_WINDOW_SEC
    recent = [ts for ts in _FAILED_AUTH_ATTEMPTS.get(key, ()) if ts > cutoff]
    if recent:
        _FAILED_AUTH_ATTEMPTS[key] = recent
    else:
        _FAILED_AUTH_ATTEMPTS.pop(key, None)
    return recent


def check_auth_rate_limit(client_ip: str, festival_id: str) -> None:
    """Limitează încercările eșuate de parolă (anti brute-force & scrypt DoS)."""
    now = time.monotonic()
    key = (client_ip, festival_id)
    with _AUTH_RATE_LOCK:
        recent = _prune_rate_bucket(key, now)
        if len(recent) >= MAX_FAILED_AUTH_ATTEMPTS:
            retry_after = max(1, int(AUTH_RATE_WINDOW_SEC - (now - recent[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail="Prea multe încercări eșuate de autentificare. Reîncearcă mai târziu.",
                headers={"Retry-After": str(retry_after)},
            )


def record_auth_failure(client_ip: str, festival_id: str) -> None:
    now = time.monotonic()
    key = (client_ip, festival_id)
    with _AUTH_RATE_LOCK:
        if len(_FAILED_AUTH_ATTEMPTS) >= _MAX_TRACKED_RATE_KEYS and key not in _FAILED_AUTH_ATTEMPTS:
            cutoff = now - AUTH_RATE_WINDOW_SEC
            stale = [k for k, v in _FAILED_AUTH_ATTEMPTS.items() if not v or v[-1] <= cutoff]
            for k in stale:
                _FAILED_AUTH_ATTEMPTS.pop(k, None)
            if len(_FAILED_AUTH_ATTEMPTS) >= _MAX_TRACKED_RATE_KEYS:
                oldest_key = min(_FAILED_AUTH_ATTEMPTS, key=lambda k: _FAILED_AUTH_ATTEMPTS[k][-1])
                _FAILED_AUTH_ATTEMPTS.pop(oldest_key, None)
        recent = _prune_rate_bucket(key, now)
        recent.append(now)
        _FAILED_AUTH_ATTEMPTS[key] = recent


def check_join_flood_limit(client_ip: str) -> None:
    """Limitează flood-ul general de cereri pe /join & /unlock (protejează tabela festival_members)."""
    now = time.monotonic()
    cutoff = now - AUTH_RATE_WINDOW_SEC
    with _AUTH_RATE_LOCK:
        if len(_JOIN_ATTEMPTS) >= _MAX_TRACKED_RATE_KEYS and client_ip not in _JOIN_ATTEMPTS:
            stale = [k for k, v in _JOIN_ATTEMPTS.items() if not v or v[-1] <= cutoff]
            for k in stale:
                _JOIN_ATTEMPTS.pop(k, None)
            if len(_JOIN_ATTEMPTS) >= _MAX_TRACKED_RATE_KEYS:
                oldest_key = min(_JOIN_ATTEMPTS, key=lambda k: _JOIN_ATTEMPTS[k][-1])
                _JOIN_ATTEMPTS.pop(oldest_key, None)
        recent = [ts for ts in _JOIN_ATTEMPTS.get(client_ip, ()) if ts > cutoff]
        if len(recent) >= MAX_JOIN_ATTEMPTS_PER_WINDOW:
            retry_after = max(1, int(AUTH_RATE_WINDOW_SEC - (now - recent[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail="Prea multe cereri de autentificare. Reîncearcă într-un minut.",
                headers={"Retry-After": str(retry_after)},
            )
        recent.append(now)
        _JOIN_ATTEMPTS[client_ip] = recent


def clear_auth_failures(client_ip: str, festival_id: str) -> None:
    with _AUTH_RATE_LOCK:
        _FAILED_AUTH_ATTEMPTS.pop((client_ip, festival_id), None)


def reset_auth_rate_limits() -> None:
    with _AUTH_RATE_LOCK:
        _FAILED_AUTH_ATTEMPTS.clear()
        _JOIN_ATTEMPTS.clear()
        _VERIFIED_PASS_CACHE.clear()


def _verify_password_cached(festival_id: str, password_hash: str, candidate: str) -> bool:
    """Verifică parola festivalului cu cache sigur cheiat pe password_hash (invalidat instant la rotire)."""
    cache_key = (festival_id, password_hash, hash_token(candidate))
    now = time.monotonic()
    with _AUTH_RATE_LOCK:
        if cache_key in _VERIFIED_PASS_CACHE:
            _VERIFIED_PASS_CACHE[cache_key] = now
            return True
    if not verify_password(candidate, password_hash):
        return False
    with _AUTH_RATE_LOCK:
        if len(_VERIFIED_PASS_CACHE) >= _MAX_VERIFIED_PASS_CACHE:
            oldest_key = min(_VERIFIED_PASS_CACHE, key=lambda k: _VERIFIED_PASS_CACHE[k])
            _VERIFIED_PASS_CACHE.pop(oldest_key, None)
        _VERIFIED_PASS_CACHE[cache_key] = now
    return True


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
    )
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, dk_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except ValueError:
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def extract_token(request: Request | None) -> str | None:
    """Extrage tokenul din Authorization: Bearer, X-Festival-Token sau ?token=..."""
    if request is None:
        return None
    auth_header = request.headers.get("authorization")
    if auth_header:
        parts = auth_header.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
    festival_header = request.headers.get("x-festival-token")
    if festival_header and festival_header.strip():
        return festival_header.strip()
    query_token = request.query_params.get("token")
    if query_token and query_token.strip():
        return query_token.strip()
    return None


def sanitize_festival(festival_dict: dict) -> dict:
    """Elimină password_hash din răspunsuri și expune has_password (boolean)."""
    result = dict(festival_dict)
    raw_hash = result.pop("password_hash", None)
    result["has_password"] = bool(raw_hash)
    return result


def issue_member_token(
    conn,
    festival_id: str,
    display_name: str,
    role: str = "member",
) -> dict:
    if role not in VALID_ROLES:
        raise ValueError(f"Rol invalid: '{role}'.")
    member_id = new_id("member")
    token = secrets.token_urlsafe(32)
    conn.execute(
        """
        INSERT INTO festival_members (member_id, festival_id, display_name, role, token_hash)
        VALUES (?, ?, ?, ?, ?)
        """,
        (member_id, festival_id, display_name, role, hash_token(token)),
    )
    return {
        "member_id": member_id,
        "festival_id": festival_id,
        "display_name": display_name,
        "role": role,
        "token": token,
    }


def get_token_member(conn, request: Request | None) -> dict | None:
    token = extract_token(request)
    if not token:
        return None
    row = conn.execute(
        """
        SELECT member_id, festival_id, display_name, role, created_at
        FROM festival_members
        WHERE token_hash = ?
        """,
        (hash_token(token),),
    ).fetchone()
    if row is None:
        return None
    if _is_token_expired(row["created_at"]):
        return None
    return dict(row)


def require_festival_access(
    conn,
    festival_id: str,
    request: Request | None,
    *,
    required_role: RoleType | None = None,
) -> dict | None:
    """Verifică accesul pe server pentru un festival.

    - Dacă festivalul NU are parolă -> acces liber (returnează membrul dacă există token valid, altfel None).
    - Dacă festivalul ARE parolă -> cere token valid pentru același festival_id (401/403)
      și verifică `required_role` dacă este specificat.
    """
    festival = require_festival(conn, festival_id)
    raw_token = extract_token(request)
    member = get_token_member(conn, request) if raw_token else None

    if not festival["password_hash"]:
        if member is not None and member["festival_id"] == festival_id:
            return member
        return None

    if not raw_token:
        raise HTTPException(
            status_code=401,
            detail="Acest festival necesită autentificare (Authorization: Bearer sau X-Festival-Token).",
            headers=_BEARER_HEADERS,
        )
    if member is None:
        # Compatibilitate frontend O1: dacă token-ul NU este un token emis (ex. expirat) din
        # festival_members, verificăm rate-limited dacă reprezintă parola festivalului (ex. page.tsx L358).
        token_row = conn.execute(
            "SELECT 1 FROM festival_members WHERE token_hash = ?",
            (hash_token(raw_token),),
        ).fetchone()
        if token_row is None and len(raw_token) <= 128:
            client_ip = client_ip_from_request(request)
            check_auth_rate_limit(client_ip, festival_id)
            if _verify_password_cached(festival_id, festival["password_hash"], raw_token):
                clear_auth_failures(client_ip, festival_id)
                return {
                    "member_id": None,
                    "festival_id": festival_id,
                    "display_name": "Organizator",
                    "role": "organizer",
                    "auth_via": "password",
                }
            record_auth_failure(client_ip, festival_id)
        raise HTTPException(
            status_code=401,
            detail="Token invalid sau expirat.",
            headers=_BEARER_HEADERS,
        )
    if member["festival_id"] != festival_id:
        raise HTTPException(
            status_code=403,
            detail="Tokenul nu aparține acestui festival.",
        )
    if required_role == "organizer" and member["role"] != "organizer":
        raise HTTPException(
            status_code=403,
            detail="Acțiunea necesită rolul 'organizer'.",
        )
    return member
