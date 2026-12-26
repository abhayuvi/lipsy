import pytest
from fastapi.testclient import TestClient

from lipsy.api.app import create_app
from lipsy.config import Settings


@pytest.fixture
def client(tmp_path):
    settings = Settings(jobs_dir=tmp_path / "jobs", frontend_dist=tmp_path / "none")
    with TestClient(create_app(settings, start_worker=False)) as test_client:
        yield test_client


def upload(client, name="clip.mp4", consent="true", data=b"x", **kwargs):
    return client.post("/api/jobs", files={"video": (name, data)},
                       data={"consent": consent}, **kwargs)


def test_consent_is_required(client):
    assert upload(client, consent="false").status_code == 400


def test_bad_type_and_empty_file_leave_no_job_behind(client):
    assert upload(client, name="notes.txt").status_code == 415
    assert upload(client, data=b"").status_code == 400
    assert client.get("/api/jobs").json() == []


def test_job_lifecycle(client):
    job = upload(client).json()
    assert job["status"] == "queued"
    url = f"/api/jobs/{job['id']}"
    assert client.delete(url).status_code == 409
    assert client.get(f"{url}/video").status_code == 404
    assert client.post(f"{url}/cancel").json()["status"] == "cancelled"
    assert client.post(f"{url}/retry?from_stage=lipsync").status_code == 409
    assert client.post(f"{url}/retry").json()["status"] == "queued"
    client.post(f"{url}/cancel")
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_cross_origin_writes_and_foreign_hosts_are_refused(client):
    assert upload(client, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/jobs", headers={"host": "evil.example"}).status_code == 400


def test_files_cannot_escape_the_job_directory(client):
    job = upload(client).json()
    for path in ("..%2F..%2F_server%2Fserver.log", "job.json/../../_server/server.log",
                 "input/original.mp4/../../../x.log"):
        assert client.get(f"/api/jobs/{job['id']}/files/{path}").status_code == 404
    assert client.get("/api/jobs/..%2F..%2Fetc").status_code == 404
