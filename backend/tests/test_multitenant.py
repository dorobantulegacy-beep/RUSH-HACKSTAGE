import uuid


def _create_festival(client, prefix):
    response = client.post(
        "/api/festivals", json={"name": f"{prefix} {uuid.uuid4().hex[:6]}"}
    )
    assert response.status_code == 201
    return response.json()["festival"]["festival_id"]


def test_feed_is_isolated_per_festival(client, make_moment, mark_moment_ready):
    other_festival = _create_festival(client, "Other Festival")
    other_moment = make_moment(festival_id=other_festival)
    mark_moment_ready(other_moment["moment_id"])

    response = client.post(
        "/api/feed",
        json={
            "moment_id": other_moment["moment_id"],
            "format": "reel",
            "media_url": "/storage/other/reel.mp4",
            "festival_id": "beach-please",  # ignorat intenționat
        },
    )
    assert response.status_code == 201
    post = response.json()["post"]
    assert post["festival_id"] == other_festival

    beach_posts = client.get("/api/feed?festival_id=beach-please").json()["posts"]
    assert post["post_id"] not in {item["post_id"] for item in beach_posts}

    other_posts = client.get(f"/api/feed?festival_id={other_festival}").json()["posts"]
    assert post["post_id"] in {item["post_id"] for item in other_posts}


def test_chat_channels_are_isolated_per_festival(client):
    other_festival = _create_festival(client, "Chat Festival")

    beach_channels = client.get(
        "/api/chat/channels?scope=festival&festival_id=beach-please"
    ).json()["channels"]
    other_channels = client.get(
        f"/api/chat/channels?scope=festival&festival_id={other_festival}"
    ).json()["channels"]

    assert {channel["channel_id"] for channel in beach_channels}.isdisjoint(
        {channel["channel_id"] for channel in other_channels}
    )
    assert {channel["name"] for channel in beach_channels} == {
        channel["name"] for channel in other_channels
    }


def test_assets_and_counts_are_isolated(client, make_moment, upload_asset):
    other_festival = _create_festival(client, "Assets Festival")
    other_moment = make_moment(festival_id=other_festival)
    upload_asset(other_moment["moment_id"])

    other_status = client.get(
        f"/api/moments/{other_moment['moment_id']}/status"
    ).json()
    assert len(other_status["assets"]) == 1
    assert other_status["assets"][0]["festival_id"] == other_festival

    festivals = {
        item["festival_id"]: item
        for item in client.get("/api/festivals").json()["festivals"]
    }
    assert festivals[other_festival]["assets_count"] == 1
