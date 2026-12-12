from db.connection import db_session


def _set_moment_fields(moment_id, **fields):
    assignments = ", ".join(f"{key} = ?" for key in fields)
    with db_session() as conn:
        conn.execute(
            f"UPDATE moments SET {assignments} WHERE moment_id = ?",
            (*fields.values(), moment_id),
        )


def test_unknown_resources_return_404(client):
    assert client.get("/api/moments/missing/status").status_code == 404
    assert client.post("/api/moments/missing/process").status_code == 404
    assert client.put("/api/festivals/missing/brand", json={}).status_code == 404
    assert client.get("/api/chat/channels/missing/messages").status_code == 404


def test_process_conflict_when_already_running(client, make_moment):
    moment = make_moment()
    _set_moment_fields(moment["moment_id"], status="rendering_media")

    response = client.post(f"/api/moments/{moment['moment_id']}/process")
    assert response.status_code == 409


def test_process_with_invalid_assets_sets_error(client, make_moment, upload_asset):
    moment = make_moment()
    upload_asset(moment["moment_id"])

    response = client.post(f"/api/moments/{moment['moment_id']}/process")
    assert response.status_code == 202

    status = client.get(f"/api/moments/{moment['moment_id']}/status").json()
    assert status["status"] == "error"
    assert status["error_message"]


def test_regenerate_requires_package(client, make_moment):
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/regenerate-copy",
        json={"instruction": "mai scurt"},
    )
    assert response.status_code == 409


def test_regenerate_without_ai_engine_returns_503(client, make_moment, monkeypatch):
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    moment = make_moment()
    _set_moment_fields(moment["moment_id"], ai_package_json='{"copy": {}}')

    response = client.post(
        f"/api/moments/{moment['moment_id']}/regenerate-copy",
        json={"instruction": "mai scurt"},
    )
    assert response.status_code == 503


def test_regenerate_instruction_validation(client, make_moment):
    moment = make_moment()
    response = client.post(
        f"/api/moments/{moment['moment_id']}/regenerate-copy",
        json={"instruction": "   "},
    )
    assert response.status_code == 422


def test_rerender_requires_rendered_package_and_valid_body(client, make_moment):
    moment = make_moment()
    assert (
        client.post(f"/api/moments/{moment['moment_id']}/rerender-carousel").status_code
        == 422
    )
    response = client.post(
        f"/api/moments/{moment['moment_id']}/rerender-carousel",
        json={"selected_photo_ids": ["a", "b", "c", "d"]},
    )
    assert response.status_code == 409


def test_regenerate_conflict_when_processing(client, make_moment):
    moment = make_moment()
    _set_moment_fields(moment["moment_id"], status="rendering_media")
    response = client.post(
        f"/api/moments/{moment['moment_id']}/regenerate-copy",
        json={"instruction": "mai scurt"},
    )
    assert response.status_code == 409


def test_rerender_conflict_when_processing(client, make_moment):
    moment = make_moment()
    _set_moment_fields(moment["moment_id"], status="analyzing_ai")
    response = client.post(
        f"/api/moments/{moment['moment_id']}/rerender-carousel",
        json={"selected_photo_ids": ["a", "b", "c", "d"]},
    )
    assert response.status_code == 409


def test_body_validation(client):
    assert client.post("/api/moments", json={}).status_code == 422
    assert (
        client.post(
            "/api/moments",
            json={"festival_id": "beach-please", "artist_name": "", "stage_name": ""},
        ).status_code
        == 422
    )


def test_moment_fields_are_trimmed(client):
    blank = client.post(
        "/api/moments",
        json={
            "festival_id": "beach-please",
            "artist_name": "   ",
            "stage_name": "Mainstage",
        },
    )
    assert blank.status_code == 422

    response = client.post(
        "/api/moments",
        json={
            "festival_id": "beach-please",
            "artist_name": "  Artist  ",
            "stage_name": "  Mainstage  ",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["artist_name"] == "Artist"
    assert body["stage_name"] == "Mainstage"


def test_validation_error_shape(client):
    response = client.post("/api/moments", json={})
    assert response.status_code == 422
    body = response.json()
    assert body["detail"] == "Date invalide."
    assert isinstance(body["errors"], list)
    assert body["errors"]
