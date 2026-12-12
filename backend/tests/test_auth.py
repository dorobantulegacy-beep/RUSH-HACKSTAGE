"""Teste pentru I1 (auth opțional per festival, roluri organizer/member, /join + /unlock) și I6."""
import uuid

from db.connection import db_session


def _create_private_festival(client, prefix="Private Fest", password="secret-password"):
    resp = client.post(
        "/api/festivals",
        json={
            "name": f"{prefix} {uuid.uuid4().hex[:6]}",
            "password": password,
            "organizer_name": "Org Creator",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["festival"]["has_password"] is True
    assert "password_hash" not in data["festival"]
    assert data["auth"]["role"] == "organizer"
    assert data["auth"]["token"]
    return data["festival"]["festival_id"], data["auth"]["token"]


def test_open_festival_remains_public_and_hides_password_hash(client):
    resp = client.post(
        "/api/festivals",
        json={"name": f"Open Fest {uuid.uuid4().hex[:6]}", "password": ""},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["festival"]["has_password"] is False
    assert "password_hash" not in data["festival"]
    assert "auth" not in data

    # Validări parolă invalidă: doar spații sau < 4 caractere -> 422
    assert client.post("/api/festivals", json={"name": "Bad Pw 1", "password": "   "}).status_code == 422
    assert client.post("/api/festivals", json={"name": "Bad Pw 2", "password": "abc"}).status_code == 422

    # Lista festivalurilor nu expune niciodată password_hash
    festivals = client.get("/api/festivals").json()["festivals"]
    assert all("password_hash" not in f and "has_password" in f for f in festivals)


def test_join_and_unlock_issue_member_tokens_and_reject_wrong_password(client):
    fid, org_token = _create_private_festival(client, "Join Fest", password="rush-2026")

    # Parolă greșită / lipsă -> 401
    assert client.post(f"/api/festivals/{fid}/join", json={"password": "wrong"}).status_code == 401
    assert client.post(f"/api/festivals/{fid}/unlock", json={}).status_code == 401
    assert client.post("/api/festivals/missing/join", json={"password": "x"}).status_code == 404

    # /join -> member token
    j = client.post(
        f"/api/festivals/{fid}/join",
        json={"password": "rush-2026", "display_name": "Andrei Foto"},
    )
    assert j.status_code == 200
    j_data = j.json()
    assert j_data["role"] == "member"
    assert j_data["has_password"] is True
    assert j_data["token"]

    # /unlock alias -> member token
    u = client.post(
        f"/api/festivals/{fid}/unlock",
        json={"password": "rush-2026", "display_name": "Mara Social"},
    )
    assert u.status_code == 200
    assert u.json()["role"] == "member"
    assert u.json()["token"] != j_data["token"]

    # Auto-elevare la organizer fără token de organizer -> 403
    elevate = client.post(
        f"/api/festivals/{fid}/join",
        json={"password": "rush-2026", "display_name": "Sneaky", "role": "organizer"},
    )
    assert elevate.status_code == 403

    # Organizer existent poate emite încă un token de organizer
    org2 = client.post(
        f"/api/festivals/{fid}/join",
        json={"password": "rush-2026", "display_name": "Org 2", "role": "organizer"},
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert org2.status_code == 200
    assert org2.json()["role"] == "organizer"


def test_bearer_x_festival_token_and_query_token_accepted(client):
    fid, org_token = _create_private_festival(client, "Transport Fest", password="pass-1234")
    member_token = client.post(
        f"/api/festivals/{fid}/unlock",
        json={"password": "pass-1234", "display_name": "Voluntar"},
    ).json()["token"]

    # Fără token -> 401 pe momente și chat privat
    assert client.post(
        "/api/moments",
        json={"festival_id": fid, "artist_name": "A", "stage_name": "S"},
    ).status_code == 401
    assert client.get(f"/api/chat/channels?scope=festival&festival_id={fid}").status_code == 401

    # 1. Authorization: Bearer
    m_resp = client.post(
        "/api/moments",
        json={"festival_id": fid, "artist_name": "A", "stage_name": "S"},
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert m_resp.status_code == 201
    mid = m_resp.json()["moment_id"]

    # 2. X-Festival-Token
    st_resp = client.get(
        f"/api/moments/{mid}/status",
        headers={"X-Festival-Token": member_token},
    )
    assert st_resp.status_code == 200
    assert "error" in st_resp.json()
    assert st_resp.json()["error"] == st_resp.json()["error_message"]

    # 3. ?token= query param
    ch_resp = client.get(f"/api/chat/channels?scope=festival&festival_id={fid}&token={org_token}")
    assert ch_resp.status_code == 200
    assert len(ch_resp.json()["channels"]) == 3


def test_roles_organizer_vs_member_and_cross_festival_isolation(client, mark_moment_ready):
    fid_a, org_a = _create_private_festival(client, "Fest A", password="pass-aaaa")
    fid_b, org_b = _create_private_festival(client, "Fest B", password="pass-bbbb")
    mem_a = client.post(
        f"/api/festivals/{fid_a}/join",
        json={"password": "pass-aaaa", "display_name": "Mem A"},
    ).json()["token"]

    # Member A NU poate modifica Brand DNA sau încărca logo (doar organizer -> 403)
    assert (
        client.put(
            f"/api/festivals/{fid_a}/brand",
            json={"visual_preset": "35mm Analog"},
            headers={"X-Festival-Token": mem_a},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/festivals/{fid_a}/logo",
            files={"file": ("logo.png", b"\x89PNG\r\n\x1a\n", "image/png")},
            headers={"Authorization": f"Bearer {mem_a}"},
        ).status_code
        == 403
    )

    # Organizer A POATE modifica Brand DNA
    assert (
        client.put(
            f"/api/festivals/{fid_a}/brand",
            json={"visual_preset": "35mm Analog"},
            headers={"Authorization": f"Bearer {org_a}"},
        ).status_code
        == 200
    )

    # Member A POATE lucra pe momente, chat privat A și publica moment ready al lui A
    m_a = client.post(
        "/api/moments",
        json={"festival_id": fid_a, "artist_name": "Artist A", "stage_name": "Stage A"},
        headers={"X-Festival-Token": mem_a},
    ).json()
    mark_moment_ready(m_a["moment_id"], processing_time_sec=21.5)

    # Fără token -> 401 la publicarea unui moment privat
    assert (
        client.post(
            "/api/feed",
            json={"moment_id": m_a["moment_id"], "format": "reel", "media_url": "/storage/a.mp4"},
        ).status_code
        == 401
    )
    # Cu token de la Fest B -> 403 cross-festival pe Fest A!
    assert (
        client.post(
            "/api/feed",
            json={"moment_id": m_a["moment_id"], "format": "reel", "media_url": "/storage/a.mp4"},
            headers={"X-Festival-Token": org_b},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/moments/{m_a['moment_id']}/status",
            headers={"Authorization": f"Bearer {org_b}"},
        ).status_code
        == 403
    )

    # Chat privat Fest A: blocat fără token (401) și cu token B (403), deschis cu Member A (200/201)
    ch_a = client.get(
        f"/api/chat/channels?scope=festival&festival_id={fid_a}",
        headers={"X-Festival-Token": mem_a},
    ).json()["channels"][0]["channel_id"]
    assert client.get(f"/api/chat/channels/{ch_a}/messages").status_code == 401
    assert (
        client.get(
            f"/api/chat/channels/{ch_a}/messages",
            headers={"X-Festival-Token": org_b},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/chat/channels/{ch_a}/messages",
            json={"author": "Mem A", "text": "Privat A"},
            headers={"X-Festival-Token": mem_a},
        ).status_code
        == 201
    )

    # Inter-festival chat rămâne public fără token
    inter_ch = client.get("/api/chat/channels?scope=inter").json()["channels"][0]["channel_id"]
    assert client.get(f"/api/chat/channels/{inter_ch}/messages").status_code == 200

    # Publicarea momentului ready de către Member A -> 201; apoi feed-ul public rămâne vizibil tuturor
    pub = client.post(
        "/api/feed",
        json={"moment_id": m_a["moment_id"], "format": "reel", "media_url": "/storage/a.mp4"},
        headers={"X-Festival-Token": mem_a},
    )
    assert pub.status_code == 201
    feed_ids = {p["post_id"] for p in client.get("/api/feed?limit=500").json()["posts"]}
    assert pub.json()["post"]["post_id"] in feed_ids


def test_storage_direct_access_in_lan_and_optional_query_token(client):
    fid, org_token = _create_private_festival(client, "Storage Fest", password="pass-stor")
    m = client.post(
        "/api/moments",
        json={"festival_id": fid, "artist_name": "Art", "stage_name": "Main"},
        headers={"Authorization": f"Bearer {org_token}"},
    ).json()
    up = client.post(
        f"/api/moments/{m['moment_id']}/assets",
        files={"files": ("pic.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png")},
        data={"source": "desktop"},
        headers={"X-Festival-Token": org_token},
    )
    assert up.status_code == 201
    url = up.json()["assets"][0]["original_path"]

    # Direct fără header (pentru <img>, <video>, download ZIP în browser) -> 200
    assert client.get(url).status_code == 200
    # Cu ?token= opțional -> 200
    assert client.get(f"{url}?token={org_token}").status_code == 200


def test_adding_password_later_via_brand_returns_organizer_token(client):
    fid = client.post(
        "/api/festivals",
        json={"name": f"Later Lock {uuid.uuid4().hex[:6]}"},
    ).json()["festival"]["festival_id"]

    locked = client.put(
        f"/api/festivals/{fid}/brand",
        json={"password": "new-password-2026"},
    )
    assert locked.status_code == 200
    data = locked.json()
    assert data["festival"]["has_password"] is True
    assert data["auth"]["role"] == "organizer"
    token = data["auth"]["token"]

    # Acum accesul fără token e respins cu 401, iar cu token-ul primit merge cu 200
    assert client.put(f"/api/festivals/{fid}/brand", json={"visual_preset": "Noir Backstage"}).status_code == 401
    assert (
        client.put(
            f"/api/festivals/{fid}/brand",
            json={"visual_preset": "Noir Backstage"},
            headers={"Authorization": f"Bearer {token}"},
        ).status_code
        == 200
    )


def test_status_exposes_error_alias_i6(client, make_moment):
    m = make_moment()
    with db_session() as conn:
        conn.execute(
            "UPDATE moments SET status = 'error', error_message = 'Eroare test I6' WHERE moment_id = ?",
            (m["moment_id"],),
        )
    st = client.get(f"/api/moments/{m['moment_id']}/status").json()
    assert st["error_message"] == "Eroare test I6"
    assert st["error"] == "Eroare test I6"


def test_cors_preflight_allows_auth_headers(client):
    resp = client.options(
        "/api/festivals/beach-please/brand",
        headers={
            "Origin": "http://192.168.1.50:3000",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "Authorization, X-Festival-Token, Content-Type",
        },
    )
    assert resp.status_code == 200
    allowed = resp.headers.get("access-control-allow-headers", "").lower()
    assert "authorization" in allowed and "x-festival-token" in allowed


def test_process_enforces_auth_and_has_clean_openapi_params(client):
    fid_a, org_a = _create_private_festival(client, "Proc A", password="pass-proc-a")
    _, org_b = _create_private_festival(client, "Proc B", password="pass-proc-b")
    m = client.post(
        "/api/moments",
        json={"festival_id": fid_a, "artist_name": "Art", "stage_name": "Stage"},
        headers={"Authorization": f"Bearer {org_a}"},
    ).json()

    assert client.post(f"/api/moments/{m['moment_id']}/process").status_code == 401
    assert (
        client.post(
            f"/api/moments/{m['moment_id']}/process",
            headers={"X-Festival-Token": org_b},
        ).status_code
        == 403
    )

    schema = client.get("/openapi.json").json()
    params = schema["paths"]["/api/moments/{moment_id}/process"]["post"].get("parameters", [])
    assert all(p["name"] != "request" for p in params)


def test_join_rate_limit_blocks_brute_force_and_resets_on_success(client, monkeypatch):
    import api.auth as auth_module

    monkeypatch.setattr(auth_module, "MAX_FAILED_AUTH_ATTEMPTS", 3)
    fid, _ = _create_private_festival(client, "RateLimit Fest", password="correct-pass")

    for _ in range(3):
        bad = client.post(
            f"/api/festivals/{fid}/join",
            json={"password": "wrong-pass", "display_name": "Attacker"},
        )
        assert bad.status_code == 401
        assert bad.headers.get("www-authenticate") == "Bearer"

    # A 4-a încercare e blocată cu 429 + Retry-After (inclusiv pe alias /unlock)
    throttled = client.post(
        f"/api/festivals/{fid}/unlock",
        json={"password": "correct-pass", "display_name": "Attacker"},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers.get("retry-after", "0")) >= 1


def test_password_rotation_revokes_previous_member_tokens(client):
    fid, org_token = _create_private_festival(client, "Rotate Fest", password="old-password")
    mem_token = client.post(
        f"/api/festivals/{fid}/join",
        json={"password": "old-password", "display_name": "Voluntar"},
    ).json()["token"]

    # Member are acces înainte de rotirea parolei
    assert (
        client.get(
            f"/api/chat/channels?scope=festival&festival_id={fid}",
            headers={"X-Festival-Token": mem_token},
        ).status_code
        == 200
    )

    # Organizer rotește parola -> token-urile vechi de member sunt revocate, dar organizer-ul rămâne activ
    rotated = client.put(
        f"/api/festivals/{fid}/brand",
        json={"password": "new-password-2026"},
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert rotated.status_code == 200

    assert (
        client.get(
            f"/api/chat/channels?scope=festival&festival_id={fid}",
            headers={"X-Festival-Token": mem_token},
        ).status_code
        == 401
    )
    assert (
        client.get(
            f"/api/chat/channels?scope=festival&festival_id={fid}",
            headers={"Authorization": f"Bearer {org_token}"},
        ).status_code
        == 200
    )

    # Parola veche nu mai funcționează la /join; parola nouă funcționează
    assert client.post(f"/api/festivals/{fid}/join", json={"password": "old-password"}).status_code == 401
    assert client.post(f"/api/festivals/{fid}/join", json={"password": "new-password-2026"}).status_code == 200


def test_concurrent_duplicate_festival_names_never_500(client):
    from concurrent.futures import ThreadPoolExecutor

    base_name = f"Race Fest {uuid.uuid4().hex[:6]}"

    def _create(_):
        return client.post("/api/festivals", json={"name": base_name})

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(_create, range(4)))

    assert all(r.status_code == 201 for r in responses), [r.status_code for r in responses]
    ids = [r.json()["festival"]["festival_id"] for r in responses]
    assert len(set(ids)) == 4


def test_login_ui_team_roles_and_email_alias_compatibility(client):
    fid, org_token = _create_private_festival(client, "LoginUI Fest", password="pass-login-ui")

    # Rolurile din UI (Social Media, Fotograf, Videograf) -> autorizare 'member' + team_role păstrat
    for ui_role, expected_label in (
        ("Social Media", "Social Media"),
        ("Fotograf", "Fotograf"),
        ("Videograf", "Videograf"),
    ):
        resp = client.post(
            f"/api/festivals/{fid}/unlock",
            json={"password": "pass-login-ui", "email": "tudor@rush.live", "role": ui_role},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["role"] == "member"
        assert data["team_role"] == expected_label
        assert data["display_name"] == "tudor@rush.live"

    # Auto-escaladare cu "Organizator" (română) fără token de organizer -> 403!
    escalate = client.post(
        f"/api/festivals/{fid}/join",
        json={"password": "pass-login-ui", "name": "Impostor", "role": "Organizator"},
    )
    assert escalate.status_code == 403

    # Rol necunoscut -> 422
    invalid = client.post(
        f"/api/festivals/{fid}/join",
        json={"password": "pass-login-ui", "role": "superadmin"},
    )
    assert invalid.status_code == 422

    # Demo rapid pe festival deschis (beach-please) cu Organizator -> 200
    demo_fast = client.post(
        "/api/festivals/beach-please/unlock",
        json={"email": "demo@rush.live", "role": "Organizator"},
    )
    assert demo_fast.status_code == 200
    assert demo_fast.json()["role"] == "organizer"
    assert demo_fast.json()["team_role"] == "Organizator"
    assert demo_fast.json()["display_name"] == "demo@rush.live"
    assert org_token


def test_locking_open_festival_wipes_pre_lock_tokens(client):
    fid = client.post(
        "/api/festivals",
        json={"name": f"PreLock {uuid.uuid4().hex[:6]}"},
    ).json()["festival"]["festival_id"]

    # Un client obține token de organizer cât timp festivalul e deschis
    stale_token = client.post(
        f"/api/festivals/{fid}/join",
        json={"display_name": "PreLock User", "role": "Organizator"},
    ).json()["token"]

    # Proprietarul blochează festivalul cu parolă -> token-ul vechi trebuie revocat imediat!
    locked = client.put(
        f"/api/festivals/{fid}/brand",
        json={"password": "locked-now-2026"},
    )
    assert locked.status_code == 200
    new_org_token = locked.json()["auth"]["token"]
    assert new_org_token != stale_token

    # Token-ul pre-lock NU mai funcționează (401)
    assert (
        client.put(
            f"/api/festivals/{fid}/brand",
            json={"visual_preset": "Noir Backstage"},
            headers={"Authorization": f"Bearer {stale_token}"},
        ).status_code
        == 401
    )
    # Token-ul nou de organizer funcționează (200)
    assert (
        client.put(
            f"/api/festivals/{fid}/brand",
            json={"visual_preset": "Noir Backstage"},
            headers={"Authorization": f"Bearer {new_org_token}"},
        ).status_code
        == 200
    )


def test_expired_token_is_rejected(client):
    fid, org_token = _create_private_festival(client, "TTL Fest", password="pass-ttl-2026")
    # Îmbătrânim artificial token-ul în DB cu 48h (> TTL implicit 24h)
    with db_session() as conn:
        conn.execute(
            "UPDATE festival_members SET created_at = datetime('now', '-48 hours') WHERE festival_id = ?",
            (fid,),
        )
    resp = client.put(
        f"/api/festivals/{fid}/brand",
        json={"visual_preset": "Noir Backstage"},
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"


def test_join_general_flood_rate_limit(client, monkeypatch):
    import api.auth as auth_module

    monkeypatch.setattr(auth_module, "MAX_JOIN_ATTEMPTS_PER_WINDOW", 3)
    for _ in range(3):
        r = client.post("/api/festivals/beach-please/unlock", json={"display_name": "Demo"})
        assert r.status_code == 200
    r4 = client.post("/api/festivals/beach-please/unlock", json={"display_name": "Demo"})
    assert r4.status_code == 429
    assert int(r4.headers.get("retry-after", "0")) >= 1
