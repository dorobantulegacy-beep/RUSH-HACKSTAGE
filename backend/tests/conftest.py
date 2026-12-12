import os
import shutil
import tempfile
from pathlib import Path

import pytest

# Mediul de test trebuie setat ÎNAINTE de importul aplicației.
TMP_ROOT = Path(tempfile.mkdtemp(prefix="rush-tests-"))
os.environ["RUSH_DB_PATH"] = str(TMP_ROOT / "rush-test.db")
os.environ["RUSH_STORAGE_DIR"] = str(TMP_ROOT / "storage")
os.environ.setdefault("RUSH_AI_MODE", "dry_run")

from fastapi.testclient import TestClient  # noqa: E402

from api.auth import reset_auth_rate_limits  # noqa: E402
from db.connection import init_db  # noqa: E402
from db.seed import seed  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    reset_auth_rate_limits()
    yield
    reset_auth_rate_limits()


@pytest.fixture(scope="session", autouse=True)
def _cleanup():
    yield
    shutil.rmtree(TMP_ROOT, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    init_db()
    seed()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def make_moment(client):
    def _make(
        festival_id="beach-please",
        artist_name="Test Artist",
        stage_name="Mainstage",
        headers=None,
    ):
        response = client.post(
            "/api/moments",
            json={
                "festival_id": festival_id,
                "artist_name": artist_name,
                "stage_name": stage_name,
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _make


@pytest.fixture()
def mark_moment_ready():
    from db.connection import db_session

    def _mark(moment_id: str, processing_time_sec: float | None = None):
        with db_session() as conn:
            conn.execute(
                "UPDATE moments SET status = 'ready', processing_time_sec = ? WHERE moment_id = ?",
                (processing_time_sec, moment_id),
            )
        return moment_id

    return _mark


@pytest.fixture()
def upload_asset(client):
    def _upload(
        moment_id,
        filename="photo.jpg",
        content=b"\xff\xd8\xff\xe0rush-test",
        content_type="image/jpeg",
        source="desktop",
    ):
        response = client.post(
            f"/api/moments/{moment_id}/assets",
            files={"files": (filename, content, content_type)},
            data={"source": source},
        )
        assert response.status_code == 201, response.text
        return response.json()["assets"][0]

    return _upload
