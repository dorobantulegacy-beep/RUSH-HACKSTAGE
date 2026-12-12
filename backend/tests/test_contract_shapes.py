def _publish(client, moment_id):
    from db.connection import db_session

    with db_session() as conn:
        conn.execute("UPDATE moments SET status = 'ready' WHERE moment_id = ?", (moment_id,))
    response = client.post(
        "/api/feed",
        json={
            "moment_id": moment_id,
            "format": "reel",
            "media_url": f"/storage/rendered/{moment_id}/reel.mp4",
            "headline": "H",
            "caption": "C",
            "hashtags": ["#T"],
        },
    )
    assert response.status_code == 201
    return response.json()["post"]


def test_festival_contract_shape(client):
    festival = client.get("/api/festivals").json()["festivals"][0]
    required = {
        "festival_id",
        "name",
        "edition",
        "location",
        "primary_color",
        "font_family",
        "logo_path",
        "visual_preset",
        "tone_of_voice",
        "mandatory_hashtags_json",
        "watermark_position",
        "ai_style_notes",
        "created_at",
        "posts_count",
        "assets_count",
        "has_password",
    }
    assert required <= set(festival)
    assert "password_hash" not in festival


def test_moment_status_contract_shape(client, make_moment, upload_asset):
    moment = make_moment()
    upload_asset(moment["moment_id"])

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    required = {
        "moment_id",
        "festival_id",
        "artist_name",
        "stage_name",
        "status",
        "processing_time_sec",
        "error_message",
        "error",
        "ai_package_json",
        "rendered_package_json",
        "created_at",
        "ai_package",
        "rendered_package",
        "assets",
    }
    assert required <= set(status)
    assert status["assets"][0]["file_id"]


def test_feed_contract_shape(client, make_moment):
    moment = make_moment()
    post = _publish(client, moment["moment_id"])
    required = {
        "post_id",
        "festival_id",
        "moment_id",
        "format",
        "media_url",
        "cover_url",
        "headline",
        "caption",
        "hashtags_json",
        "turnaround_sec",
        "likes",
        "created_at",
        "festival_name",
    }
    assert required <= set(post)

    listed = client.get("/api/feed?festival_id=beach-please").json()["posts"]
    stored = next(item for item in listed if item["post_id"] == post["post_id"])
    assert "comments_count" in stored


def test_chat_contract_shape(client):
    channel = client.get(
        "/api/chat/channels?scope=festival&festival_id=beach-please"
    ).json()["channels"][0]
    assert {"channel_id", "scope", "festival_id", "name", "topic"} <= set(channel)

    response = client.post(
        f"/api/chat/channels/{channel['channel_id']}/messages",
        json={"author": "Contract", "text": "Salut"},
    )
    assert response.status_code == 201
    message = response.json()["message"]
    assert {
        "message_id",
        "channel_id",
        "author",
        "role_or_festival",
        "accent_color",
        "text",
        "attachment_label",
        "created_at",
    } <= set(message)
