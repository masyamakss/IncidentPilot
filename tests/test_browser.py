import json

from conftest import snapshot
from playwright.sync_api import expect


def test_desktop_investigation_export_and_replay(page):
    expect(page.get_by_role("heading", name="RTSP reconnect loop")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(10)
    snapshot(page, "workbench.png")
    page.get_by_role("button", name="Open source log:2", exact=True).first.click()
    expect(page.get_by_role("dialog")).to_contain_text("connection timeout waiting for RTP packets")
    snapshot(page, "evidence.png")
    page.keyboard.press("Escape")
    page.get_by_label("Filter event kind").select_option("reconnect_attempt")
    expect(page.locator("tbody tr")).to_have_count(3)
    page.get_by_role("button", name="Findings", exact=True).click()
    expect(page.locator("#panel")).to_contain_text("30, 30")
    page.get_by_role("button", name="Runbooks", exact=True).click()
    expect(page.locator("#panel")).to_contain_text("RTSP timeout cadence")
    page.get_by_role("button", name="Assistant", exact=True).click()
    expect(page.locator("#panel")).to_contain_text("assistant is off")
    page.get_by_role("button", name="Replay", exact=True).click()
    page.get_by_role("button", name="Approve replay").click()
    expect(page.locator("#panel")).to_contain_text("Last signal: Connection recovery")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Export JSON").click()
    with open(downloaded.value.path()) as f:
        case = json.load(f)
    assert case["replay"]["evidence_id"] == "log:10"
    page.reload()
    page.get_by_role("button", name="Replay", exact=True).click()
    expect(page.locator("#panel")).to_contain_text("Replay approved")


def test_paste_validation_search_pagination_and_delete(page):
    page.get_by_role("button", name="New investigation").first.click()
    page.get_by_role("button", name="Paste text").click()
    page.get_by_label("Log contents").fill("unstructured")
    page.get_by_role("button", name="Analyze & save").click()
    expect(page.get_by_role("alert")).to_contain_text("no valid")
    page.get_by_label("Case title").fill("Playback on cam A")
    logs = "\n".join(
        f"2026-03-04T11:00:{i:02}Z INFO cam frame={i} <sample> token=demo" for i in range(15)
    )
    page.get_by_label("Log contents").fill("noise\n" + logs)
    page.get_by_role("button", name="Analyze & save").click()
    expect(page.get_by_role("heading", name="Playback on cam A")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(12)
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.locator("tbody tr")).to_have_count(3)
    page.get_by_label("Search evidence").fill("frame=13")
    expect(page.locator("tbody tr")).to_have_count(1)
    expect(page.locator("tbody")).to_contain_text("<sample> token=[REDACTED]")
    page.get_by_text("1 skipped lines · show parser warnings").click()
    expect(page.locator(".parse-note")).to_contain_text("Line 1")
    page.get_by_role("button", name="Case history").click()
    page.get_by_label("Delete Playback on cam A").click()
    page.get_by_role("button", name="Delete case", exact=True).click()
    expect(page.get_by_role("button", name="Delete Playback on cam A")).to_have_count(0)


def test_mobile_upload_and_samples(page):
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.get_by_role("heading", name="RTSP reconnect loop")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    snapshot(page, "mobile.png")
    page.get_by_label("Toggle navigation").click()
    page.get_by_role("button", name="Steady playback", exact=True).click()
    expect(page.get_by_role("heading", name="Steady playback")).to_be_visible()
    page.get_by_label("Toggle navigation").click()
    page.get_by_role("button", name="New investigation").first.click()
    page.locator("#log-file").set_input_files(
        {
            "name": "fresh.log",
            "mimeType": "text/plain",
            "buffer": b"2026-03-04T11:00:00Z INFO cam stream started",
        }
    )
    page.get_by_role("button", name="Analyze & save").click()
    expect(page.get_by_role("heading", name="fresh.log")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_swagger_runs_entirely_from_local_assets(page, live_server):
    external = []
    page.on(
        "request", lambda r: external.append(r.url) if not r.url.startswith(live_server) else None
    )
    page.goto(live_server + "/docs")
    expect(page.get_by_text("/api/v1/incidents/analyze", exact=True)).to_be_visible()
    assert not external


def test_assistant_question_export_and_prior_format(page, live_server):
    # Browser contract with controlled API responses. Real model calls run in the benchmark.
    base = live_server
    workspace = page.request.get(base + "/api/v1/workspace").json()
    case = page.request.get(base + "/api/v1/cases/" + workspace["cases"][0]["id"]).json()
    old = {
        "model": "controlled",
        "hypothesis": "Timeout cadence may reflect a read deadline.",
        "evidence_id": "log:2",
        "runbook_id": "rb:timeout",
        "next_check": "Compare the deadline.",
        "turns": 3,
        "elapsed_ms": 1000,
        "trace": [],
    }
    case["ai"] = old
    page.route(
        "**/api/v1/workspace", lambda r: r.fulfill(json={**workspace, "model": "controlled"})
    )
    page.route("**/api/v1/cases/" + case["id"], lambda r: r.fulfill(json=case))
    question = "Which check addresses the timing?"

    def assess(route):
        assert route.request.post_data_json == {"question": question}
        route.fulfill(
            json={**case, "ai": {**old, "question": question, "check_id": "compare_deadline"}}
        )

    page.route("**/assistant", assess)
    page.reload()
    page.get_by_role("button", name="Assistant", exact=True).click()
    expect(page.get_by_text("Suggested check", exact=True)).to_be_visible()
    page.get_by_label("Investigation question").fill(question)
    page.get_by_role("button", name="Run assistant").click()
    expect(page.get_by_text("Selected runbook check", exact=True)).to_be_visible()
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Export JSON").click()
    with open(downloaded.value.path()) as f:
        assert json.load(f)["ai"]["question"] == question
