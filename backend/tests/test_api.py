import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.main import app
from app.models import DatasetBatch, IngestionJob


def zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_batch_upload_contract_and_invalid_archive_error(tmp_path: Path) -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    def override_settings():
        return Settings(database_url="sqlite://", upload_dir=tmp_path / "uploads")

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = override_settings
    client = TestClient(app)
    try:
        response = client.post(
            "/api/v1/batches",
            data={"name": "接口测试", "batch_type": "evaluation"},
            files={
                "html_zip": (
                    "html.zip",
                    zip_bytes(
                        {
                            "t20260001_100.html": b"<html>one</html>",
                            "t20260001_101.html": b"<html>two</html>",
                        }
                    ),
                    "application/zip",
                ),
                "attachment_zip": (
                    "attachments.zip",
                    zip_bytes({"t20260001_100.zip": b"PK\x03\x04placeholder"}),
                    "application/zip",
                ),
            },
        )
        assert response.status_code == 202, response.text
        payload = response.json()
        assert payload["html_count"] == 2
        assert payload["attachment_count"] == 1
        assert payload["missing_attachment_count"] == 1
        assert payload["status"] == "queued"
        assert isinstance(payload["batch_id"], int)
        job=client.get('/api/v1/jobs/'+str(payload['job_id'])).json()
        assert job['import_completed_at'].endswith('Z')
        assert job['started_at'] is None

        with Session(engine) as db:
            assert db.scalar(select(DatasetBatch.name)) == "接口测试"
            assert db.scalar(select(IngestionJob.total)) == 2

        invalid = client.post(
            "/api/v1/batches",
            data={"name": "坏包", "batch_type": "user"},
            files={"html_zip": ("html.zip", b"not a zip", "application/zip")},
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "INVALID_ARCHIVE"

        batch_id = payload["batch_id"]
        assert client.patch(f"/api/v1/batches/{batch_id}/visibility", json={"hidden": True}).status_code == 409
        with Session(engine) as db:
            batch = db.get(DatasetBatch, batch_id)
            assert batch is not None
            batch.status = "completed"
            db.commit()
        assert client.patch(f"/api/v1/batches/{batch_id}/visibility", json={"hidden": True}).json()["is_hidden"] is True
        assert all(item["id"] != batch_id for item in client.get("/api/v1/batches").json())
        assert any(item["id"] == batch_id for item in client.get("/api/v1/batches?include_hidden=true").json())
        assert client.post(f"/api/v1/batches/{batch_id}/activate").status_code == 409
        assert client.patch(f"/api/v1/batches/{batch_id}/visibility", json={"hidden": False}).json()["is_hidden"] is False
        assert client.post(f"/api/v1/batches/{batch_id}/activate").status_code == 200
        assert client.patch(f"/api/v1/batches/{batch_id}/visibility", json={"hidden": True}).status_code == 409
        with Session(engine) as db:
            assert db.get(DatasetBatch, batch_id) is not None
            assert db.scalar(select(IngestionJob.total)) == 2
    finally:
        app.dependency_overrides.clear()

