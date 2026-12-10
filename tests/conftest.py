import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture
def live_server(tmp_path):
    """Use a fresh OS process, independent database and kernel-assigned port."""
    log = tmp_path / "uvicorn.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith("INCIDENTPILOT_MODEL")}
    env["INCIDENTPILOT_DB"] = str(tmp_path / "workbench.sqlite3")
    with log.open("w") as out:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "incidentpilot.api:app",
                "--host",
                "127.0.0.1",
                "--port",
                "0",
            ],
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                text = log.read_text()
                match = re.search(r"Uvicorn running on (http://127\.0\.0\.1:\d+)", text)
                if match:
                    yield match[1]
                    return
                if server.poll() is not None:
                    pytest.fail(text)
                time.sleep(0.05)
            pytest.fail("Uvicorn did not become ready: " + log.read_text())
        finally:
            server.terminate()
            try:
                server.wait(timeout=6)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


@pytest.fixture(scope="session")
def chromium():
    with sync_playwright() as pw:
        exe = os.getenv("INCIDENTPILOT_CHROMIUM")
        browser = pw.chromium.launch(executable_path=exe)
        yield browser
        browser.close()


@pytest.fixture
def page(chromium, live_server):
    p = chromium.new_page(
        viewport={"width": 1440, "height": 1000}, timezone_id="UTC", accept_downloads=True
    )
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(live_server)
    yield p
    p.context.close()
    assert not errors


def snapshot(page, name):
    if path := os.getenv("INCIDENTPILOT_SCREENSHOTS"):
        folder = Path(path)
        folder.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(folder / name), animations="disabled")
