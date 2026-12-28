"""Opt-in, real 60-second browser timeout check on a disposable local instance."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sample = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "A.json"
with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
    server = subprocess.Popen(
        [os.getenv("FD_PYTHON", sys.executable), "-m", "finding_desk.cli", "serve"],
        cwd=work,
        env={**os.environ, "FD_DATA_DIR": work},
        stderr=subprocess.DEVNULL,
    )
    try:
        b = pw.chromium.launch(executable_path=os.getenv("FD_CHROME") or None)
        context = b.new_context()
        p = context.new_page()
        time.sleep(1)
        assert server.poll() is None
        url = "http://127.0.0.1:8765"
        p.goto(url)
        expect(p.locator("#total")).to_have_text("0")
        posts = []
        polls = []

        def wait(route):
            polls.append(time.monotonic())
            route.fulfill(json={"id": route.request.url.split("/")[-1], "state": "PENDING"})

        p.on("request", lambda req: posts.append(req.url) if req.method == "POST" else None)
        p.route("**/api/v1/imports/*", wait)
        p.click("#import")
        p.set_input_files("#file", str(sample))
        t = time.monotonic()
        p.click("#submit")
        expect(p.locator("#result")).to_contain_text("Still processing", timeout=65000)
        print(
            "Elapsed %.1fs, %d polls and %d POST" % (time.monotonic() - t, len(polls), len(posts)),
            flush=True,
        )
        assert 1 <= len(polls) <= 30 and len(posts) == 1
        p.unroute("**/api/v1/imports/*")
        p.reload()
        p.click("#import")
        p.click("#result button")
        expect(p.locator("#result")).to_contain_text("Import complete")
        assert len(posts) == 1
        p.keyboard.press("Escape")
        expect(p.locator("#total")).to_have_text("4")
        p.click("#rows button")
        other = context.new_page()
        other.goto(url)
        other.click("#rows button")
        other.click("#edit button")
        expect(other.locator("#edit")).to_contain_text("Mark resolved")
        p.click("#edit button")
        expect(p.locator("#editMsg")).to_contain_text("VERSION_CONFLICT")
        expect(p.locator("#info")).to_contain_text("Version 2")
        expect(p.locator("#edit")).to_contain_text("Mark resolved")
        p.keyboard.press("Escape")
        print("PASS: refresh without resubmit and stale writer sees version 2")
        p.route(
            "**/dashboard",
            lambda r: r.fulfill(
                status=503,
                json={
                    "error": {"code": "AWS_CREDENTIALS", "message": "Reauthenticate"},
                    "request_id": "demo",
                },
            ),
        )
        p.click("#refresh")
        expect(p.locator("#warning")).to_contain_text("AWS_CREDENTIALS")
        expect(p.locator("#warning")).to_contain_text("Updated")
        expect(p.locator("#rows tr")).to_have_count(4)
        print("PASS: simulated credential error retains time and four records")
        b.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
