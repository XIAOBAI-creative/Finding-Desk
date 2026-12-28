"""Optional Chromium acceptance run. Uses a disposable folder and local API only."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
python = os.getenv("FD_PYTHON", sys.executable)
art = Path(os.getenv("FD_EVIDENCE", root / "build" / "evidence")).resolve()
art.mkdir(parents=True, exist_ok=True)
cmd = [python, "-m", "finding_desk.cli"]
with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
    shutil.copytree(root / "tests/fixtures", Path(work) / "tests/fixtures")
    env = {**os.environ, "FD_DATA_DIR": str(Path(work) / "data")}
    subprocess.run(cmd + ["demo", "--phase", "start"], check=True, cwd=work, env=env)
    server = subprocess.Popen(
        cmd + ["serve", "--mode", "local"], cwd=work, env=env, stderr=subprocess.DEVNULL
    )
    try:
        size = {"width": 1400, "height": 1050}
        b = pw.chromium.launch(executable_path=os.getenv("FD_CHROME") or None)
        context = b.new_context(viewport=size, record_video_dir=str(art), record_video_size=size)
        p = context.new_page()
        errors = []
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.on("dialog", lambda d: d.accept())
        p.set_default_timeout(6500)
        time.sleep(0.9)
        assert server.poll() is None
        p.goto("http://127.0.0.1:8765")

        def check(metrics):
            for key, v in zip(("total", "active", "urgent", "resolved"), metrics, strict=True):
                expect(p.locator("#" + key)).to_have_text(str(v))
            print(metrics, flush=True)

        def snap(name):
            p.mouse.move(1, 1)
            p.wait_for_timeout(350)
            p.screenshot(path=str(art / (name + ".png")), full_page=True)

        def upload(name, result="Import complete", shot=None):
            p.click("#import")
            p.set_input_files("#file", str(Path(work) / "demo" / (name + ".json")))
            p.wait_for_timeout(550)
            p.click("#submit")
            expect(p.locator("#result")).to_contain_text(result, timeout=8000)
            p.wait_for_timeout(1100)
            if shot:
                snap(shot)
            print(name, p.locator("#result").inner_text().split("Batch ID")[0].strip(), flush=True)
            p.click("#importBox .close")

        check([0, 0, 0, 0])
        p.wait_for_timeout(800)
        upload("A")
        check([4, 4, 2, 0])
        upload("A", "Already processed", "duplicate")
        p.click("#rows button")
        p.wait_for_timeout(700)
        p.click("#edit button")
        expect(p.locator("#edit")).to_contain_text("Mark resolved")
        p.wait_for_timeout(750)
        p.click("#edit button")
        check([4, 3, 1, 1])
        p.wait_for_timeout(900)
        p.keyboard.press("Escape")
        expect(p.locator("#rows button").first).to_be_focused()
        subprocess.run(cmd + ["demo", "--phase", "followup"], cwd=work, env=env, check=True)
        upload("B")
        check([5, 5, 3, 0])
        snap("overview")
        p.click("#rows button")
        expect(p.locator("#history")).to_contain_text("Reopened")
        snap("reopened")
        p.wait_for_timeout(1600)
        p.click("#detail .close")
        upload("old")
        p.select_option("#severity", "HIGH")
        p.select_option("#owner", "team-blue")
        expect(p.locator("#rows tr")).to_have_count(2)
        check([5, 5, 3, 0])
        p.fill("#query", "  PORtal ")
        expect(p.locator("#rows tr")).to_have_count(1)
        p.fill("#query", "xzy")
        expect(p.locator("#empty")).to_be_visible()
        p.click("#clear")
        p.click("#numbers")
        expect(p.locator("#values p")).to_have_count(4)
        p.keyboard.press("Escape")
        upload("bad", "Row 2")
        upload("tie", "TIME_CONFLICT")
        check([5, 5, 3, 0])
        p.reload()
        check([5, 5, 3, 0])
        p.set_viewport_size({"width": 390, "height": 844})
        snap("mobile-check")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        video = p.video
        context.close()
        video.save_as(str(art / "browser.webm"))
        video.delete()
        b.close()
        print("Browser flow passed")
    finally:
        server.terminate()
        server.wait(timeout=10)
