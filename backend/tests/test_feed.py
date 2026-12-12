def _mark_ready(moment_id: str) -> None:
    from db.connection import db_session

    with db_session() as conn:
        conn.execute("UPDATE moments SET status = 'ready' WHERE moment_id = ?", (moment_id,))


def _publish(client, moment_id, *, auto_ready=True, **overrides):
    if auto_ready:
        _mark_ready(moment_id)
    body = {
        "moment_id": moment_id,
        "format": "reel",
        "media_url": f"/storage/rendered/{moment_id}/reel_final.mp4",
        "headline": "Test headline",
        "caption": "Test caption",
        "hashtags": ["#Test"],
    }
    body.update(overrides)
    response = client.post("/api/feed", json=body)
    assert response.status_code == 201, response.text
    return response.json()["post"]


def test_publish_and_list_feed(client, make_moment):
    moment = make_moment()
    post = _publish(client, moment["moment_id"])

    assert post["festival_id"] == "beach-please"
    assert post["festival_name"] == "BEACH, PLEASE!"
    assert post["likes"] == 0

    response = client.get("/api/feed?festival_id=beach-please&format=reel")
    assert response.status_code == 200
    post_ids = [item["post_id"] for item in response.json()["posts"]]
    assert post["post_id"] in post_ids


def test_feed_filters_and_sorts(client, make_moment):
    moment = make_moment()
    _publish(client, moment["moment_id"], format="carousel", media_url="/storage/x.jpg")

    carousels = client.get(
        "/api/feed?festival_id=beach-please&format=carousel"
    ).json()["posts"]
    assert carousels
    assert all(item["format"] == "carousel" for item in carousels)

    fastest = client.get("/api/feed?sort=fastest")
    assert fastest.status_code == 200

    invalid = client.get("/api/feed?format=invalid")
    assert invalid.status_code == 422
    invalid_sort = client.get("/api/feed?sort=invalid")
    assert invalid_sort.status_code == 422


def test_like_and_comment(client, make_moment):
    moment = make_moment()
    post = _publish(client, moment["moment_id"])

    first = client.post(f"/api/feed/{post['post_id']}/like")
    second = client.post(f"/api/feed/{post['post_id']}/like")
    assert first.json()["likes"] == 1
    assert second.json()["likes"] == 2

    comment = client.post(
        f"/api/feed/{post['post_id']}/comments",
        json={"author": "Omul 1", "festival_tag": "BEACH, PLEASE!", "text": "Super!"},
    )
    assert comment.status_code == 201
    assert comment.json()["comment"]["text"] == "Super!"

    posts = client.get("/api/feed?festival_id=beach-please").json()["posts"]
    stored = next(item for item in posts if item["post_id"] == post["post_id"])
    assert stored["comments_count"] == 1


def test_feed_errors(client):
    assert (
        client.post(
            "/api/feed",
            json={
                "moment_id": "missing",
                "format": "reel",
                "media_url": "/storage/x.mp4",
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/feed",
            json={"moment_id": "x", "format": "invalid", "media_url": "/storage/x"},
        ).status_code
        == 422
    )
    assert client.post("/api/feed/missing/like").status_code == 404
    assert (
        client.post(
            "/api/feed/missing/comments", json={"author": "A", "text": "B"}
        ).status_code
        == 404
    )


def test_comment_validation(client, make_moment):
    moment = make_moment()
    post = _publish(client, moment["moment_id"])
    response = client.post(
        f"/api/feed/{post['post_id']}/comments",
        json={"author": "", "text": ""},
    )
    assert response.status_code == 422


# --- Teste de margine (Gemini, F-Review) ---


def test_feed_list_parses_hashtags_and_leaderboard(client, make_moment):
    moment = make_moment(festival_id="untold")
    post = _publish(client, moment["moment_id"], hashtags=["#A", " #A ", "", "#B"], turnaround_sec=12.5)
    assert post["hashtags"] == ["#A", "#B"]
    assert post["comments_count"] == 0

    data = client.get("/api/feed?festival_id=untold").json()
    stored = next(item for item in data["posts"] if item["post_id"] == post["post_id"])
    assert stored["hashtags"] == ["#A", "#B"]
    board = data["leaderboard"]
    assert [row["festival_id"] for row in board] == ["untold"]
    assert board[0]["posts_count"] >= 1
    assert board[0]["best_turnaround_sec"] <= 12.5


def test_feed_fastest_puts_null_turnaround_last(client, make_moment):
    moment = make_moment(festival_id="robotika")
    slow = _publish(client, moment["moment_id"], turnaround_sec=30)
    none = _publish(client, moment["moment_id"])  # processing_time_sec e NULL
    fast = _publish(client, moment["moment_id"], turnaround_sec=5)
    ids = [p["post_id"] for p in client.get("/api/feed?festival_id=robotika&sort=fastest").json()["posts"]]
    assert ids.index(fast["post_id"]) < ids.index(slow["post_id"]) < ids.index(none["post_id"])


def test_feed_recent_order_within_same_second(client, make_moment):
    moment = make_moment()
    posts = [_publish(client, moment["moment_id"], headline=f"h{i}") for i in range(3)]
    ids = [p["post_id"] for p in client.get("/api/feed?festival_id=beach-please&limit=3").json()["posts"]]
    assert ids == [p["post_id"] for p in reversed(posts)]


def test_feed_liked_sort_and_limit(client, make_moment):
    moment = make_moment()
    post = _publish(client, moment["moment_id"])
    for _ in range(50):
        client.post(f"/api/feed/{post['post_id']}/like")
    top = client.get("/api/feed?sort=liked&limit=1").json()["posts"]
    assert top[0]["post_id"] == post["post_id"]
    assert client.get("/api/feed?limit=0").status_code == 422
    assert client.get("/api/feed?limit=501").status_code == 422


def test_feed_publish_validation(client, make_moment):
    moment = make_moment()
    base = {"moment_id": moment["moment_id"], "media_url": "/storage/x.mp4"}
    assert client.post("/api/feed", json={**base, "media_url": "   "}).status_code == 422
    assert client.post("/api/feed", json={**base, "turnaround_sec": -1}).status_code == 422
    assert client.post("/api/feed", json={**base, "hashtags": ["#x"] * 31}).status_code == 422
    assert client.post("/api/feed", json={**base, "headline": "x" * 301}).status_code == 422
    assert client.post("/api/feed", json={"media_url": "/x"}).status_code == 422


def test_feed_publish_ignores_body_festival(client, make_moment):
    moment = make_moment(festival_id="untold")
    post = _publish(client, moment["moment_id"], festival_id="beach-please")
    assert post["festival_id"] == "untold"


def test_feed_multitenant_filter(client, make_moment):
    a = _publish(client, make_moment(festival_id="beach-please")["moment_id"])
    b = _publish(client, make_moment(festival_id="untold")["moment_id"])
    beach = {p["post_id"] for p in client.get("/api/feed?festival_id=beach-please&limit=500").json()["posts"]}
    assert a["post_id"] in beach and b["post_id"] not in beach
    assert client.get("/api/feed?festival_id=missing").json() == {"posts": [], "leaderboard": []}


def test_comment_whitespace_unicode_and_length(client, make_moment):
    post = _publish(client, make_moment()["moment_id"])
    url = f"/api/feed/{post['post_id']}/comments"
    assert client.post(url, json={"author": "   ", "text": "ok"}).status_code == 422
    assert client.post(url, json={"author": "A", "text": "\n\t "}).status_code == 422
    assert client.post(url, json={"author": "A", "text": "x" * 2001}).status_code == 422
    ok = client.post(url, json={"author": "  Ioana ", "text": "Superb 🔥 șțăîâ", "festival_tag": " "})
    assert ok.status_code == 201
    comment = ok.json()["comment"]
    assert comment["author"] == "Ioana"
    assert comment["text"] == "Superb 🔥 șțăîâ"
    assert comment["festival_tag"] is None
    assert client.post(url, json={"author": "A", "text": "x" * 2000}).status_code == 201


def test_like_concurrent_is_atomic(client, make_moment):
    from concurrent.futures import ThreadPoolExecutor

    post = _publish(client, make_moment()["moment_id"])
    url = f"/api/feed/{post['post_id']}/like"
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: client.post(url).status_code, range(40)))
    assert all(code == 200 for code in results)
    assert client.post(url).json()["likes"] == 41


# --- Teste hardening, securitate URL, comentarii batch & paginare (Gemini) ---


def test_feed_returns_comments_and_moment_metadata(client, make_moment):
    moment = make_moment(festival_id="untold", artist_name="Subcarpați", stage_name="Mainstage")
    post = _publish(client, moment["moment_id"], turnaround_sec=19.5)
    assert post["comments"] == []
    assert post["comments_count"] == 0
    assert post["artist_name"] == "Subcarpați"
    assert post["stage_name"] == "Mainstage"
    assert post["festival_color"]

    c1 = client.post(
        f"/api/feed/{post['post_id']}/comments",
        json={"author": "Foto 1", "text": "Primul"},
    ).json()["comment"]
    c2 = client.post(
        f"/api/feed/{post['post_id']}/comments",
        json={"author": "Social 1", "text": "Al doilea"},
    ).json()["comment"]

    posts = client.get("/api/feed?festival_id=untold&limit=500").json()["posts"]
    stored = next(item for item in posts if item["post_id"] == post["post_id"])
    assert stored["comments_count"] == 2
    assert [c["comment_id"] for c in stored["comments"]] == [c1["comment_id"], c2["comment_id"]]
    assert stored["artist_name"] == "Subcarpați"


def test_feed_rejects_unsafe_urls(client, make_moment):
    moment = make_moment()
    for bad in ("javascript:alert(1)", "data:text/html,<h1>x</h1>", "//evil.example/a.mp4", "ftp://host/x.mp4"):
        assert (
            client.post(
                "/api/feed",
                json={"moment_id": moment["moment_id"], "media_url": bad},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/feed",
                json={"moment_id": moment["moment_id"], "media_url": "/storage/ok.mp4", "cover_url": bad},
            ).status_code
            == 422
        )

    ok = _publish(
        client,
        moment["moment_id"],
        media_url="https://cdn.example.com/reel.mp4",
        cover_url="/storage/thumbs/cover.jpg",
    )
    assert ok["media_url"] == "https://cdn.example.com/reel.mp4"
    assert ok["cover_url"] == "/storage/thumbs/cover.jpg"


def test_feed_offset_pagination_and_hashtag_limit(client, make_moment):
    moment = make_moment(festival_id="robotika")
    p1 = _publish(client, moment["moment_id"], headline="page-1")
    p2 = _publish(client, moment["moment_id"], headline="page-2")
    p3 = _publish(client, moment["moment_id"], headline="page-3")

    page0 = client.get("/api/feed?festival_id=robotika&limit=2&offset=0").json()["posts"]
    page1 = client.get("/api/feed?festival_id=robotika&limit=2&offset=2").json()["posts"]
    assert [p["post_id"] for p in page0] == [p3["post_id"], p2["post_id"]]
    assert page1[0]["post_id"] == p1["post_id"]
    assert client.get("/api/feed?offset=-1").status_code == 422

    # Whitespace-only festival_id se tratează ca nefiltrat
    all_posts = client.get("/api/feed?festival_id=%20%20&limit=10").json()["posts"]
    assert len(all_posts) >= 1

    # Hashtag > 100 caractere -> 422
    assert (
        client.post(
            "/api/feed",
            json={
                "moment_id": moment["moment_id"],
                "media_url": "/storage/ok.mp4",
                "hashtags": ["#" + "a" * 100],
            },
        ).status_code
        == 422
    )


def test_feed_rejects_control_chars_traversal_and_empty_host(client, make_moment):
    moment = make_moment()
    mid = moment["moment_id"]

    for bad_url in (
        "/",
        "/?x=1",
        "/storage/../../etc/passwd",
        "/storage/%2e%2e/secret",
        "/storage/%252e%252e/secret",
        "/storage/%255csecret",
        "/storage/%00evil.mp4",
        "/storage/a%0db.mp4",
        "/storage/a\nb.mp4",
        "/storage/a\x00b.mp4",
        "http://",
        "https://",
        "http://example.com:99999/a.mp4",
    ):
        assert client.post("/api/feed", json={"moment_id": mid, "media_url": bad_url}).status_code == 422

    assert client.post("/api/feed", json={"moment_id": mid, "media_url": "/storage/ok.mp4", "headline": "line1\nline2"}).status_code == 422
    assert client.post("/api/feed", json={"moment_id": mid, "media_url": "/storage/ok.mp4", "hashtags": ["#bad\ntag"]}).status_code == 422

    # Multi-line caption e permis, dar null-byte e respins
    post = _publish(client, mid, caption="Linia 1\nLinia 2")
    assert post["caption"] == "Linia 1\nLinia 2"
    assert client.post("/api/feed", json={"moment_id": mid, "media_url": "/storage/ok.mp4", "caption": "a\x00b"}).status_code == 422

    # Comentariu multi-line permis; newline în author sau null-byte în text -> 422
    url = f"/api/feed/{post['post_id']}/comments"
    assert client.post(url, json={"author": "A\nB", "text": "ok"}).status_code == 422
    assert client.post(url, json={"author": "A", "text": "ok\x00"}).status_code == 422
    ok = client.post(url, json={"author": "A", "text": "Linia 1\nLinia 2"})
    assert ok.status_code == 201
    assert ok.json()["comment"]["text"] == "Linia 1\nLinia 2"


def test_feed_hashtags_case_insensitive_dedup_and_zero_turnaround(client, make_moment):
    moment = make_moment()
    post = _publish(
        client,
        moment["moment_id"],
        hashtags=["#RUSH", "#rush", " #BeachPlease ", "#beachplease"],
        turnaround_sec=0.0,
    )
    assert post["hashtags"] == ["#RUSH", "#BeachPlease"]
    assert post["turnaround_sec"] == 0.0

    # hashtags: null din formulare React/TS se normalizează la []
    null_tags = _publish(client, moment["moment_id"], hashtags=None)
    assert null_tags["hashtags"] == []


def test_feed_rejects_backslash_url_and_ranks_leaderboard_by_sort(client, make_moment):
    m_fast = make_moment(festival_id="robotika")
    m_liked = make_moment(festival_id="untold")

    for bad in (
        "/storage/..\\secret.jpg",
        "https://example.com\\x.mp4",
        "/storage/%2e%2e/rush.db",
        "/storage/%5csecret.jpg",
        "http://:80/reel.mp4",
        "https://user@/reel.mp4",
        "http://example.com:notaport/reel.mp4",
    ):
        assert (
            client.post("/api/feed", json={"moment_id": m_fast["moment_id"], "media_url": bad}).status_code
            == 422
        )

    # robotika: ultra-rapid (0.5s), puține like-uri
    _publish(client, m_fast["moment_id"], format="carousel", media_url="/storage/fast.jpg", turnaround_sec=0.5)
    # untold: mai lent (99s), dar cu multe like-uri
    popular = _publish(client, m_liked["moment_id"], format="carousel", media_url="/storage/pop.jpg", turnaround_sec=99.0)
    for _ in range(100):
        client.post(f"/api/feed/{popular['post_id']}/like")

    fastest_board = client.get("/api/feed?format=carousel&sort=fastest").json()["leaderboard"]
    liked_board = client.get("/api/feed?format=carousel&sort=liked").json()["leaderboard"]
    assert fastest_board[0]["festival_id"] == "robotika"
    assert liked_board[0]["festival_id"] == "untold"
    assert "festival_logo" in fastest_board[0]


def test_feed_accepts_media_engine_rendered_package(client, make_moment):
    from media_engine.contracts import build_rendered_package

    moment = make_moment(festival_id="beach-please", artist_name="Media Contract", stage_name="Mainstage")
    mid = moment["moment_id"]
    pkg = build_rendered_package(
        moment_id=mid,
        processing_time_sec=23.4,
        reel_url=f"/storage/rendered/{mid}/reel_final.mp4",
        carousel_urls=[f"/storage/rendered/{mid}/carousel_v1/slide_{i:02}.jpg" for i in range(1, 5)],
        download_zip_url=f"/storage/exports/rush_pack_{mid}.zip",
    )

    reel_post = _publish(
        client,
        mid,
        format="reel",
        media_url=pkg["reel_url"],
        cover_url=pkg["carousel_urls"][0],
        turnaround_sec=pkg["processing_time_sec"],
    )
    assert reel_post["media_url"] == pkg["reel_url"]
    assert reel_post["cover_url"] == pkg["carousel_urls"][0]
    assert reel_post["turnaround_sec"] == 23.4

    carousel_post = _publish(
        client,
        mid,
        format="carousel",
        media_url=pkg["carousel_urls"][0],
        turnaround_sec=pkg["processing_time_sec"],
    )
    assert carousel_post["format"] == "carousel"
    assert carousel_post["media_url"] == pkg["carousel_urls"][0]


def test_feed_accepts_ai_engine_package_and_media_urls(client, make_moment):
    from ai_engine.cli import run_dry_run
    from ai_engine.schemas import BrandProfileInput, MediaAssetInput
    from media_engine.contracts import build_rendered_package

    moment = make_moment(festival_id="untold", artist_name="Subcarpați", stage_name="Mainstage")
    mid = moment["moment_id"]
    brand = BrandProfileInput(
        festival_id="untold",
        name="UNTOLD",
        mandatory_hashtags=["#UNTOLD", "#ClujArena"],
    )
    assets = [
        MediaAssetInput(
            file_id=f"foto_{i:02}",
            path=f"/storage/thumbs/foto_{i:02}.jpg",
            source="photographer",
            media_type="photo",
        )
        for i in range(1, 7)
    ] + [
        MediaAssetInput(
            file_id="vid_01",
            path="/storage/proxies/vid_01.mp4",
            source="videographer",
            media_type="video",
            duration_sec=25.0,
        )
    ]
    ai_pkg = run_dry_run(mid, "Subcarpați", "Mainstage", brand, assets).model_dump()
    rendered = build_rendered_package(
        moment_id=mid,
        processing_time_sec=21.8,
        reel_url=f"/storage/rendered/untold/{mid}/v1/reel_final.mp4",
        carousel_urls=[f"/storage/rendered/untold/{mid}/v1/carousel/slide_{i:02}.jpg" for i in range(1, 5)],
        download_zip_url=f"/storage/rendered/untold/{mid}/v1/rush_pack_{mid}.zip",
    )

    post = _publish(
        client,
        mid,
        format="reel",
        media_url=rendered["reel_url"],
        cover_url=rendered["carousel_urls"][0],
        headline=ai_pkg["carousel"]["cover_headline"],
        caption=ai_pkg["copy"]["caption"],
        hashtags=ai_pkg["copy"]["hashtags"],
        turnaround_sec=rendered["processing_time_sec"],
    )
    assert post["festival_id"] == "untold"
    assert post["headline"] == ai_pkg["carousel"]["cover_headline"].strip()
    assert "#UNTOLD" in post["hashtags"]
    assert post["media_url"] == rendered["reel_url"]


def test_feed_publish_from_demo_ai_package_shape(client, make_moment):
    import json
    from pathlib import Path
    from media_engine.contracts import build_rendered_package

    demo_json = Path(__file__).resolve().parent.parent.parent / "demo_ai_package.json"
    if not demo_json.is_file():
        return

    ai_pkg = json.loads(demo_json.read_text(encoding="utf-8"))
    moment = make_moment(
        festival_id="beach-please",
        artist_name=ai_pkg["artist_name"],
        stage_name=ai_pkg["stage_name"],
    )
    mid = moment["moment_id"]
    rendered = build_rendered_package(
        moment_id=mid,
        processing_time_sec=22.8,
        reel_url=f"/storage/rendered/beach-please/{mid}/v1/reel_final.mp4",
        carousel_urls=[f"/storage/rendered/beach-please/{mid}/v1/carousel/slide_{i:02}.jpg" for i in range(1, 7)],
        download_zip_url=f"/storage/rendered/beach-please/{mid}/v1/rush_pack_{mid}.zip",
    )

    post = _publish(
        client,
        mid,
        format="reel",
        media_url=rendered["reel_url"],
        cover_url=rendered["carousel_urls"][0],
        headline=ai_pkg["carousel"]["cover_headline"],
        caption=ai_pkg["copy"]["caption"],
        hashtags=ai_pkg["copy"]["hashtags"],
        turnaround_sec=rendered["processing_time_sec"],
    )
    assert post["headline"] == ai_pkg["carousel"]["cover_headline"]
    assert post["caption"] == ai_pkg["copy"]["caption"]
    assert post["hashtags"] == ai_pkg["copy"]["hashtags"]
    assert post["turnaround_sec"] == 22.8


def test_feed_rejects_non_ready_moments_i8(client, make_moment):
    from db.connection import db_session

    moment = make_moment(festival_id="beach-please")
    mid = moment["moment_id"]
    payload = {
        "moment_id": mid,
        "format": "reel",
        "media_url": f"/storage/rendered/{mid}/reel_final.mp4",
    }

    # uploading -> 409
    resp_up = client.post("/api/feed", json=payload)
    assert resp_up.status_code == 409
    assert "ready" in resp_up.json()["detail"].lower()

    # analyzing_ai / rendering_media / error -> 409
    for st in ("analyzing_ai", "rendering_media", "error"):
        with db_session() as conn:
            conn.execute("UPDATE moments SET status = ? WHERE moment_id = ?", (st, mid))
        assert client.post("/api/feed", json=payload).status_code == 409

    # ready -> 201
    with db_session() as conn:
        conn.execute("UPDATE moments SET status = 'ready' WHERE moment_id = ?", (mid,))
    assert client.post("/api/feed", json=payload).status_code == 201
