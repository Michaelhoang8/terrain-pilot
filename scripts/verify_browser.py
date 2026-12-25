"""Hosted-only actual Chromium interaction, downloads, screenshots and recording."""

import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot import docker

OUTPUT = ROOT / "evidence/ci-browser"


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    errors, network, checks = [], [], []
    with tempfile.TemporaryDirectory(prefix="terrain-browser-") as temporary:
        runtime = Path(temporary)
        pid_path = runtime / "server-pid.json"
        bootstrap = "import os,json,sys;from pathlib import Path;Path(sys.argv[1]).write_text(json.dumps({'pid':os.getpid()}));sys.argv=['server','--port','0','--runtime',sys.argv[2]];from pilot.server import main;main()"
        process = subprocess.Popen(
            [sys.executable, "-c", bootstrap, str(pid_path), str(runtime)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        actual_pid = None
        try:
            line = process.stdout.readline().strip()
            assert line.startswith("Terrain Pilot: "), line
            base = line.removeprefix("Terrain Pilot: ").rstrip("/")
            actual_pid = json.loads(pid_path.read_bytes())["pid"]
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                context = browser.new_context(
                    viewport={"width": 1440, "height": 1000},
                    reduced_motion="reduce",
                    record_video_dir=str(OUTPUT / "video"),
                    record_video_size={"width": 1440, "height": 1000},
                )
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on(
                    "console",
                    lambda message: errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                context.on(
                    "response",
                    lambda response: network.append(
                        {
                            "url": response.url,
                            "status": response.status,
                            "type": response.request.resource_type,
                        }
                    ),
                )
                page.goto(base)
                page.evaluate("document.fonts.ready")
                expect(page.locator("#outcome")).to_have_text("succeeded")
                expect(page.locator("#position")).to_contain_text("x ")
                assert page.evaluate(
                    "document.fonts.check('16px Karla') && document.fonts.check('16px Lilita')"
                )
                assert page.locator("#runs option").count() == 8
                assert page.locator("#map").evaluate(
                    "c => {const p=c.getContext('2d').getImageData(0,0,c.width,c.height).data;const colors=new Set();for(let i=0;i<p.length;i+=4)colors.add(p[i]+','+p[i+1]+','+p[i+2]);return colors.size>10;}"
                )
                checks.append(
                    "Eight actual ROS receipts loaded; local fonts and populated map rendered"
                )
                page.locator("#compare").check()
                page.screenshot(path=str(OUTPUT / "overview.png"))
                page.locator("#scrub").fill("0")
                expect(page.locator("#sample-state")).to_contain_text("Moment 1 of")
                page.locator("#play").click()
                expect(page.locator("#scrub")).not_to_have_value("0")
                page.locator("#play").click()
                expect(page.locator("#play")).to_have_text("Play")
                checks.append(
                    "Explicit recorded-clock playback advances and pauses; no autoplay"
                )
                page.locator("#runs").select_option("stall-recovery")
                expect(page.locator("#outcome")).to_have_text("succeeded")
                page.locator("#inspect-open").click()
                expect(page.locator("#attempts")).to_contain_text("Try 1: Gave up")
                expect(page.locator("#attempts")).to_contain_text(
                    "Try 2: Succeeded"
                )
                page.screenshot(path=str(OUTPUT / "recovery.png"))
                page.locator("#inspect-close").click()
                page.locator("#runs").select_option("tf-loss")
                expect(page.locator("#outcome")).to_have_text("controller failed")
                expect(page.locator("#transform")).to_have_text(
                    "Not told where it is"
                )
                page.screenshot(path=str(OUTPUT / "tf-loss.png"))
                checks.append(
                    "Actual recovery attempts and withheld-TF failure render their observed outcomes"
                )
                with page.expect_download() as download:
                    page.locator("#export").click()
                download.value.save_as(OUTPUT / "retained-export.json")
                downloaded = json.loads((OUTPUT / "retained-export.json").read_bytes())
                assert downloaded == page.request.get(base + "/api/runs/tf-loss").json()
                checks.append(
                    "Native browser attachment exactly equals retained report/events/history"
                )
                page.locator("#configure-open").click()
                page.locator("#scenario").select_option("nominal")
                page.locator("#planner").select_option("Dijkstra")
                page.locator("#submit").click()
                expect(page.locator("#settings")).not_to_be_visible()
                expect(page.locator("#runs")).to_have_value(
                    re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
                )
                run = page.locator("#runs").input_value()
                assert len(run) == 36
                expect(page.locator("#export")).to_have_attribute(
                    "href", f"/api/runs/{run}/export", timeout=120000
                )
                expect(page.locator("#export")).to_have_attribute(
                    "aria-disabled", "false", timeout=120000
                )
                expect(page.locator("#outcome")).to_have_text("succeeded")
                expect(page.locator("#position")).to_contain_text("x ")
                with page.expect_download() as download:
                    page.locator("#export").click()
                download.value.save_as(OUTPUT / "actual-run.json")
                actual = json.loads((OUTPUT / "actual-run.json").read_bytes())
                assert actual == page.request.get(base + f"/api/runs/{run}").json()
                assert actual["report"]["request"]["planner"] == "Dijkstra"
                assert actual["report"]["attempts"][-1]["controller"]["status"] == 4
                page.screenshot(path=str(OUTPUT / "actual-run.png"))
                checks.append(
                    "Actual browser form executed fresh ROS planner/controller and downloaded exact terminal evidence"
                )
                page.reload()
                expect(page.locator("#position")).to_contain_text("x ")
                assert any(
                    r["id"] == run and r["status"] == "completed"
                    for r in page.request.get(base + "/api/runs").json()
                )
                page.set_viewport_size({"width": 390, "height": 844})
                page.reload()
                page.evaluate("document.fonts.ready")
                expect(page.locator("#position")).to_contain_text("x ")
                page.locator("#runs").select_option(run)
                expect(page.locator("#export")).to_have_attribute(
                    "href", f"/api/runs/{run}/export"
                )
                expect(page.locator("#runs option:checked")).to_contain_text(
                    "yours " + run[:8]
                )
                geometry = page.evaluate(
                    "() => { const s=document.querySelector('#runs').getBoundingClientRect(); return {width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,selectLeft:s.left,selectRight:s.right}; }"
                )
                assert geometry["scroll"] <= geometry["width"], geometry
                assert (
                    0
                    <= geometry["selectLeft"]
                    < geometry["selectRight"]
                    <= geometry["width"]
                ), geometry
                page.screenshot(path=str(OUTPUT / "mobile.png"))
                page.locator("#inspect-open").click()
                expect(page.locator("#inspector")).to_be_visible()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
                )
                page.screenshot(path=str(OUTPUT / "mobile-inspector.png"))
                checks.append(
                    "390px page, selected local-run control and inspector have no horizontal overflow; persisted run survives reload"
                )
                page.goto(base + "/legacy")
                page.evaluate("document.fonts.ready")
                assert "Karla" in page.locator("body").evaluate(
                    "node=>getComputedStyle(node).fontFamily"
                )
                page.screenshot(path=str(OUTPUT / "legacy.png"))
                page.goto(base + "/trails/")
                page.get_by_role("button", name="Remember the rooms").click()
                expect(page.locator("#say")).to_contain_text("table legs")
                page.get_by_role("button", name="Do it for me").click()
                expect(page.locator("#miss")).to_contain_text("Got it", timeout=15000)
                page.screenshot(path=str(OUTPUT / "trails.png"))
                checks.append("the lost robot's map and its puzzle work")
                assert not errors, errors
                assert not [r for r in network if r["status"] >= 400], network
                checks.append(
                    "The grid planner loads; no unexpected JS/HTTP/console errors"
                )
                context.close()
                browser.close()
                (OUTPUT / "workflow.json").write_text(
                    json.dumps(
                        {
                            "status": "passed",
                            "checks": checks,
                            "browser": "Actual hosted Chromium / Playwright1.58.0",
                            "viewport": geometry,
                            "new_run_id": run,
                            "console_errors": errors,
                            "scope": "Real source map and actual ROS action data; separate from browser screenshots.",
                        },
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                    newline="\n",
                )
        finally:
            (OUTPUT / "network.json").write_text(
                json.dumps(network, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            if actual_pid is not None:
                try:
                    os.kill(actual_pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            if process.poll() is None:
                process.wait(timeout=15)
            # Only exact IDs in this isolated temporary workspace may be cleaned.
            for stage in (runtime / "runs").glob("*"):
                try:
                    metadata = docker.stop_owned(stage.name)
                    if metadata is not None:
                        docker.call(["rm", "terrain-pilot-" + stage.name])
                except Exception as error:
                    print("Owned browser-run cleanup not confirmed:", stage.name, error)


if __name__ == "__main__":
    main()
