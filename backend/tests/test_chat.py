def test_seeded_channels(client):
    festival_channels = client.get(
        "/api/chat/channels?scope=festival&festival_id=beach-please"
    ).json()["channels"]
    assert len(festival_channels) == 3

    inter_channels = client.get("/api/chat/channels?scope=inter").json()["channels"]
    assert len(inter_channels) == 3
    assert {channel["name"] for channel in inter_channels} == {
        "#toate-festivalurile",
        "#provocări-for-you",
        "#echipamente-c2c",
    }


def test_channels_validation(client):
    assert client.get("/api/chat/channels?scope=festival").status_code == 422
    assert client.get("/api/chat/channels?scope=invalid").status_code == 422
    assert (
        client.get("/api/chat/channels?scope=festival&festival_id=missing").json()[
            "channels"
        ]
        == []
    )


def test_send_and_list_messages(client):
    channel_id = "ch_beach-please_general"
    response = client.post(
        f"/api/chat/channels/{channel_id}/messages",
        json={
            "author": "Omul 3",
            "role_or_festival": "Backend",
            "accent_color": "#00E5FF",
            "text": "Salut!",
        },
    )
    assert response.status_code == 201
    message = response.json()["message"]
    assert message["text"] == "Salut!"

    messages = client.get(f"/api/chat/channels/{channel_id}/messages").json()["messages"]
    assert any(item["message_id"] == message["message_id"] for item in messages)


def test_chat_errors(client):
    assert client.get("/api/chat/channels/missing/messages").status_code == 404
    assert (
        client.post(
            "/api/chat/channels/missing/messages",
            json={"author": "A", "text": "B"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/chat/channels/ch_beach-please_general/messages",
            json={"author": "", "text": ""},
        ).status_code
        == 422
    )


# --- Teste de margine (Gemini, F-Review) ---

CH = "ch_beach-please_general"


def _send(client, channel_id=CH, **overrides):
    body = {"author": "Omul 3", "text": "mesaj"}
    body.update(overrides)
    return client.post(f"/api/chat/channels/{channel_id}/messages", json=body)


def test_messages_order_within_same_second(client):
    channel = "ch_untold_foto-video"
    if client.get(f"/api/chat/channels/{channel}/messages").status_code == 404:
        channel = client.get("/api/chat/channels?scope=festival&festival_id=untold").json()["channels"][1]["channel_id"]
    sent = [_send(client, channel, text=f"m{i}").json()["message"]["message_id"] for i in range(5)]
    ids = [m["message_id"] for m in client.get(f"/api/chat/channels/{channel}/messages").json()["messages"]]
    assert ids[-5:] == sent


def test_messages_limit_returns_latest_chronological(client):
    channel = client.get("/api/chat/channels?scope=inter").json()["channels"][2]["channel_id"]
    sent = [_send(client, channel, text=f"l{i}").json()["message"]["text"] for i in range(4)]
    texts = [m["text"] for m in client.get(f"/api/chat/channels/{channel}/messages?limit=2").json()["messages"]]
    assert texts == sent[-2:]
    assert client.get(f"/api/chat/channels/{channel}/messages?limit=0").status_code == 422
    assert "_seq" not in client.get(f"/api/chat/channels/{channel}/messages").json()["messages"][0]


def test_message_validation(client):
    assert _send(client, author="   ").status_code == 422
    assert _send(client, text=" \n ").status_code == 422
    assert _send(client, text="x" * 2001).status_code == 422
    assert _send(client, accent_color="red").status_code == 422
    assert _send(client, accent_color="#12345").status_code == 422
    assert _send(client, accent_color="#0af").status_code == 201
    assert _send(client, text="x" * 2000).status_code == 201


def test_message_unicode_and_trim(client):
    response = _send(client, author="  Ana ", text="Salut 👋 șțăîâ", attachment_label="  ", role_or_festival=" Foto ")
    assert response.status_code == 201
    msg = response.json()["message"]
    assert msg["author"] == "Ana"
    assert msg["text"] == "Salut 👋 șțăîâ"
    assert msg["attachment_label"] is None
    assert msg["role_or_festival"] == "Foto"


def test_channels_isolated_per_festival(client):
    beach = client.get("/api/chat/channels?scope=festival&festival_id=beach-please").json()["channels"]
    untold = client.get("/api/chat/channels?scope=festival&festival_id=untold").json()["channels"]
    assert all(c["festival_id"] == "beach-please" for c in beach)
    assert not {c["channel_id"] for c in beach} & {c["channel_id"] for c in untold}
    assert all(c["scope"] == "inter" for c in client.get("/api/chat/channels?scope=inter").json()["channels"])


def test_messages_isolated_per_channel(client):
    other = client.get("/api/chat/channels?scope=festival&festival_id=untold").json()["channels"][0]["channel_id"]
    mid = _send(client, CH, text="doar beach").json()["message"]["message_id"]
    other_ids = {m["message_id"] for m in client.get(f"/api/chat/channels/{other}/messages").json()["messages"]}
    assert mid not in other_ids


def test_concurrent_messages_all_saved(client):
    from concurrent.futures import ThreadPoolExecutor

    channel = client.get("/api/chat/channels?scope=inter").json()["channels"][0]["channel_id"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(lambda i: _send(client, channel, text=f"c{i}").status_code, range(30)))
    assert all(code == 201 for code in codes)
    texts = {m["text"] for m in client.get(f"/api/chat/channels/{channel}/messages?limit=1000").json()["messages"]}
    assert {f"c{i}" for i in range(30)} <= texts


# --- Teste hardening, contoare canale & polling incremental after_id (Gemini) ---


def test_channels_include_message_counts_and_reject_blank_festival_id(client):
    assert client.get("/api/chat/channels?scope=festival&festival_id=%20%20").status_code == 422

    before = client.get("/api/chat/channels?scope=festival&festival_id=robotika").json()["channels"]
    target = before[0]
    initial_count = target["messages_count"]

    sent = _send(client, target["channel_id"], text="Check contor")
    assert sent.status_code == 201

    after = client.get("/api/chat/channels?scope=festival&festival_id=robotika").json()["channels"]
    updated = next(c for c in after if c["channel_id"] == target["channel_id"])
    assert updated["messages_count"] == initial_count + 1
    assert updated["last_message_at"] is not None


def test_messages_incremental_after_id_polling(client):
    channel = client.get("/api/chat/channels?scope=festival&festival_id=robotika").json()["channels"][1]["channel_id"]
    other_channel = client.get("/api/chat/channels?scope=inter").json()["channels"][1]["channel_id"]

    m0 = _send(client, channel, text="poll-0").json()["message"]["message_id"]
    m1 = _send(client, channel, text="poll-1").json()["message"]["message_id"]
    m2 = _send(client, channel, text="poll-2").json()["message"]["message_id"]
    other_msg = _send(client, other_channel, text="alt canal").json()["message"]["message_id"]

    delta = client.get(f"/api/chat/channels/{channel}/messages?after_id={m0}").json()["messages"]
    assert [m["message_id"] for m in delta] == [m1, m2]

    empty = client.get(f"/api/chat/channels/{channel}/messages?after_id={m2}").json()["messages"]
    assert empty == []

    # after_id inexistent sau din alt canal -> fallback sigur la ultimele mesaje din acest canal
    fallback = client.get(f"/api/chat/channels/{channel}/messages?after_id={other_msg}&limit=2").json()["messages"]
    assert [m["message_id"] for m in fallback] == [m1, m2]


def test_message_empty_accent_color_normalized_to_none(client):
    for blank in ("", "   "):
        resp = _send(client, accent_color=blank, text="fără culoare")
        assert resp.status_code == 201
        assert resp.json()["message"]["accent_color"] is None


def test_channels_preserve_seed_order_under_activity(client):
    channels = client.get("/api/chat/channels?scope=festival&festival_id=untold").json()["channels"]
    # Trimite mesaj în ultimul canal (#aprobare-live) înaintea celorlalte
    assert _send(client, channels[2]["channel_id"], text="activitate aprobare").status_code == 201
    after = client.get("/api/chat/channels?scope=festival&festival_id=untold").json()["channels"]
    assert [c["name"] for c in after] == ["#general", "#foto-video", "#aprobare-live"]


def test_messages_after_id_forward_pagination(client):
    channel = client.get("/api/chat/channels?scope=festival&festival_id=robotika").json()["channels"][2]["channel_id"]
    sent = [_send(client, channel, text=f"page-{i}").json()["message"]["message_id"] for i in range(5)]

    page1 = client.get(f"/api/chat/channels/{channel}/messages?after_id={sent[0]}&limit=2").json()["messages"]
    assert [m["message_id"] for m in page1] == sent[1:3]

    page2 = client.get(f"/api/chat/channels/{channel}/messages?after_id={sent[2]}&limit=2").json()["messages"]
    assert [m["message_id"] for m in page2] == sent[3:5]

    page3 = client.get(f"/api/chat/channels/{channel}/messages?after_id={sent[4]}&limit=2").json()["messages"]
    assert page3 == []


def test_message_control_chars_and_multiline_text(client):
    assert _send(client, author="Ana\nMaria", text="ok").status_code == 422
    assert _send(client, attachment_label="file\r\nx.jpg", text="ok").status_code == 422
    assert _send(client, text="salut\x00lume").status_code == 422

    ok = _send(client, text="Linia 1\nLinia 2")
    assert ok.status_code == 201
    assert ok.json()["message"]["text"] == "Linia 1\nLinia 2"
