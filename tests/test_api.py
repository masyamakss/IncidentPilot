from pathlib import Path

from fastapi.testclient import TestClient

from incidentpilot.api import app

client = TestClient(app, base_url="http://127.0.0.1")
DEMO = Path(__file__).resolve().parents[1] / "examples" / "rtsp_connection_failure.log"


def upload(data: bytes, filename: str = "incident.log"):
    return client.post(
        "/api/v1/incidents/analyze",
        files={"file": (filename, data, "text/plain")},
    )


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_demo_scenario_over_real_http_boundary():
    response = upload(DEMO.read_bytes())
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["stats"]["event_counts"]["connection_timeout"] == 3
    assert data["stats"]["event_counts"]["reconnect_attempt"] == 3
    assert data["stats"]["event_counts"]["connection_recovered"] == 3
    assert [item["seconds"] for item in data["stats"]["timeout_intervals"]] == [30, 30]
    assert data["root_cause"] is None
    assert len(data["timeline"]) == 10


def test_empty_upload_returns_422():
    response = upload(b"")
    assert response.status_code == 422
    assert "empty" in response.json()["detail"]


def test_large_upload_returns_413():
    response = upload(b"x" * (1_048_576 + 1))
    assert response.status_code == 413


def test_invalid_utf8_returns_422():
    response = upload(b"\xff\xff")
    assert response.status_code == 422


def test_path_traversal_filename_not_used(tmp_path):
    name = "../../unexpected-output.log"
    response = upload(DEMO.read_bytes(), filename=name)
    assert response.status_code == 200
    assert not (tmp_path / "unexpected-output.log").exists()


def test_missing_upload_returns_422():
    response = client.post("/api/v1/incidents/analyze")
    assert response.status_code == 422


def test_docs_generated():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/incidents/analyze" in response.json()["paths"]
