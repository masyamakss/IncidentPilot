import concurrent.futures
import json

import pytest
from fastapi.testclient import TestClient

from incidentpilot import store
from incidentpilot.api import app
from incidentpilot.boundary import MAX_BODY
from incidentpilot.investigation import analyze_log

LINE = b"2026-04-03T22:17:00Z INFO worker stream started\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INCIDENTPILOT_DB", str(tmp_path / "cases.sqlite3"))
    monkeypatch.delenv("INCIDENTPILOT_MODEL", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


def test_stateless_route_does_not_save(client):
    assert client.post("/api/v1/incidents/analyze", files={"file": LINE}).is_success
    assert len(client.get("/api/v1/workspace").json()["cases"]) == 1


def test_save_reopen_duplicate_delete_and_restart(client):
    response = client.post("/api/v1/cases", files={"file": LINE}, data={"title": "North camera"})
    assert response.is_success
    case = response.json()
    again = client.post("/api/v1/cases", files={"file": LINE}, data={"title": "Alias"}).json()
    assert case == again
    assert store.database_path().stat().st_mode & 0o077 == 0
    store.initialize()
    url = "/api/v1/cases/" + case["id"]
    assert client.get(url).json() == case
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404


def test_demo_is_seeded_only_once(client):
    demo = client.get("/api/v1/workspace").json()["cases"][0]
    client.delete("/api/v1/cases/" + demo["id"])
    store.initialize()
    assert store.list_cases() == []
    assert client.post("/api/v1/samples/reconnect").json()["id"] == demo["id"]


def test_concurrent_duplicates_and_bound(client, monkeypatch):
    monkeypatch.setattr(store, "MAX_CASES", 2)
    r = analyze_log(LINE)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        ids = list(pool.map(lambda i: store.save(r, f"Case {i}", "upload")["id"], range(8)))
    assert len(set(ids)) == 1
    assert client.post("/api/v1/cases", files={"file": LINE * 2}).status_code == 409
    assert len(store.list_cases()) == 2


def test_approval_is_replayable_and_final(client):
    case = client.post("/api/v1/samples/transport").json()
    url = "/api/v1/cases/" + case["id"] + "/decision"
    assert case["replay"] is None
    approved = client.post(url, json={"outcome": "approved"}).json()
    assert approved["replay"] == {"evidence_id": "log:5", "last_signal": "connection_recovered"}
    assert client.post(url, json={"outcome": "approved"}).json() == approved
    assert client.post(url, json={"outcome": "rejected"}).status_code == 409


def test_conflicting_decisions_serialize(client):
    case = client.post("/api/v1/samples/steady").json()

    def choose(value):
        try:
            return store.decide(case["id"], value)["decision"]
        except store.DecisionConflict:
            return "conflict"

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results = list(pool.map(choose, ["approved", "rejected"]))
    assert results.count("conflict") == 1
    final = store.get(case["id"])
    assert bool(final["replay"]) == (final["decision"] == "approved")


def test_oversize_stream_and_origin_and_host(client):
    assert (
        client.post(
            "/api/v1/cases", content=iter([b"a" * 65536] * (MAX_BODY // 65536 + 1))
        ).status_code
        == 413
    )
    assert (
        client.post(
            "/api/v1/samples/steady", headers={"Origin": "https://example.invalid"}
        ).status_code
        == 403
    )
    assert client.get("/health", headers={"Host": "example.invalid"}).status_code == 400
    assert (
        client.post("/api/v1/samples/steady", headers={"Origin": "http://127.0.0.1"}).status_code
        == 200
    )
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]


def test_validation_and_unconfigured_provider(client):
    case = client.post("/api/v1/samples/transport").json()
    assert client.post("/api/v1/cases/" + case["id"] + "/assistant").status_code == 503
    assert client.post("/api/v1/samples/missing").status_code == 404
    assert (
        client.post("/api/v1/cases", files={"file": LINE}, data={"title": "a\nb"}).status_code
        == 422
    )
    assert (
        client.post("/api/v1/cases", files={"file": LINE}, data={"title": "a" * 101}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/cases/" + case["id"] + "/decision", json={"outcome": "invalid"}
        ).status_code
        == 422
    )


def test_existing_golden_contract(client):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "examples"
    original = json.loads((root / "rtsp_connection_failure.report.json").read_text())
    actual = client.post(
        "/api/v1/incidents/analyze",
        files={"file": (root / "rtsp_connection_failure.log").read_bytes()},
    )
    assert actual.json() == original


def test_storage_error_returns_actionable_503(client, tmp_path, monkeypatch):
    file = tmp_path / "not-a-directory"
    file.write_text("test")
    monkeypatch.setenv("INCIDENTPILOT_DB", str(file / "cases.sqlite"))
    response = client.get("/api/v1/workspace")
    assert response.status_code == 503
    assert "disk space" in response.json()["detail"]


def test_stale_model_result_does_not_replace_reimported_case(client):
    case = store.save(analyze_log(LINE), "First import", "upload")
    store.remove(case["id"])
    replacement = store.save(analyze_log(LINE), "Second import", "upload")
    with pytest.raises(store.CaseNotFound):
        store.save_ai(case["id"], {}, case["created"])
    assert store.get(replacement["id"])["ai"] is None


def test_assistant_question_validation_and_legacy_request(client, monkeypatch):
    from incidentpilot import assistant

    case = client.post("/api/v1/samples/steady").json()
    url = "/api/v1/cases/" + case["id"] + "/assistant"
    received = []

    async def run(case, question):
        received.append(question)
        return {"question": question, "next_check": "Compare the baseline."}

    monkeypatch.setattr(assistant, "run", run)
    assert client.post(url, json={"question": "x" * 241}).status_code == 422
    assert client.post(url, json={"endpoint": "unused"}).status_code == 422
    assert client.post(url).is_success
    assert client.post(url, json={"question": "  Verify playback  "}).is_success
    assert received == [None, "Verify playback"]
    assert client.get("/api/v1/cases/" + case["id"]).json()["ai"]["question"] == "Verify playback"
