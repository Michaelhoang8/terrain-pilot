"""Real HTTP cancellation and hard-owner-loss drill on an isolated local ledger."""

import argparse
import http.client
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot.contract import identity, now, write_json
from pilot.engine import Engine, validate_report


def wait(predicate, seconds=80):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    raise TimeoutError("Lifecycle observation did not arrive within its bound")


def assert_cancel_evidence(report, events, reason):
    """An interrupted client wait is not evidence of a cancelled remote action."""
    assert report["attempts"], (
        "Missing terminal controller attempt after active-goal cancellation"
    )
    terminal = report["attempts"][-1]["controller"]
    assert terminal["status"] == 5 and terminal["cancellation"] == reason
    accepted = [event for event in events if event["type"] == "controller_accepted"]
    responses = [event for event in events if event["type"] == "action_cancel_response"]
    results = [event for event in events if event["type"] == "controller_result"]
    assert len(accepted) == len(responses) == len(results) == 1
    assert len(bytes.fromhex(accepted[0]["detail"]["goal_uuid"])) == 16
    assert responses[0]["detail"] == {
        "reason": reason,
        "return_code": 0,
        "goals_canceling": 1,
    }
    assert accepted[0]["sequence"] < responses[0]["sequence"] < results[0]["sequence"]
    assert results[0]["detail"] == terminal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    actual_pid_path = directory / "server-pid.json"
    bootstrap = (
        "import os,json,sys; from pathlib import Path; "
        "Path(sys.argv[1]).write_text(json.dumps({'pid':os.getpid()})); "
        "sys.argv=['server','--port','0','--runtime',sys.argv[2]]; "
        "from pilot.server import main; main()"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", bootstrap, str(actual_pid_path), str(directory)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    actual_pid = None
    checks = []
    try:
        line = process.stdout.readline().strip()
        assert line.startswith("Terrain Pilot: "), line
        address = urlsplit(line.removeprefix("Terrain Pilot: "))
        actual_pid = json.loads(actual_pid_path.read_bytes())["pid"]

        def call(method, path, payload=None):
            client = http.client.HTTPConnection(
                address.hostname, address.port, timeout=10
            )
            try:
                body = json.dumps(payload) if payload is not None else None
                headers = (
                    {"Content-Type": "application/json", "X-Terrain-Request": "1"}
                    if body
                    else {}
                )
                client.request(method, path, body=body, headers=headers)
                response = client.getresponse()
                return response.status, json.loads(response.read())
            finally:
                client.close()

        def submit(key):
            return call(
                "POST",
                "/api/runs",
                {
                    "key": key,
                    "request": {
                        "scenario": "nominal",
                        "planner": "AStar",
                        "start": [-1.5, -1.5],
                        "goal": [1.5, 1.5],
                    },
                },
            )

        def row(run):
            return next(r for r in call("GET", "/api/runs")[1] if r["id"] == run)

        def action_started(run):
            path = directory / "runs" / run / "controller.log"
            return (
                path.exists()
                and "Received a goal, begin computing control effort"
                in path.read_text(encoding="utf-8", errors="replace")
            )

        status, cancelled = submit("lifecycle-cancel")
        assert status == 201
        run = cancelled["id"]
        wait(lambda: action_started(run))
        current = row(run)
        assert submit("lifecycle-cancel")[0] == 200
        assert (
            call(
                "POST", f"/api/runs/{run}/cancel", {"revision": current["revision"] - 1}
            )[0]
            == 409
        )
        assert (
            call("POST", f"/api/runs/{run}/cancel", {"revision": current["revision"]})[
                0
            ]
            == 200
        )
        terminal = wait(
            lambda: (
                r if r["status"] not in ("queued", "running", "cancelling") else None
            )
            if (r := row(run))
            else None
        )
        assert (
            terminal["status"] == "completed" and terminal["outcome"] == "cancelled"
        ), terminal
        exported = call("GET", f"/api/runs/{run}/export")
        assert exported[0] == 200
        assert_cancel_evidence(exported[1]["report"], exported[1]["events"], "user")
        write_json(directory / "cancel-export.json", exported[1])
        checks.append(
            "Actual HTTP revisioned cancellation produces CancelGoal status5 and source-bound export; stale revision rejected"
        )

        status, lost = submit("lifecycle-owner-loss")
        assert status == 201
        run = lost["id"]
        wait(lambda: action_started(run))
        # PID is written by the launched Python process, not assumed equal to a
        # Windows virtualenv redirector PID. No unrelated process enumeration.
        os.kill(actual_pid, signal.SIGTERM)
        process.wait(timeout=10)
        actual_pid = None
        stage = directory / "runs" / run
        wait(lambda: (stage / "container.json").exists(), 30)
        admitted = json.loads((stage / "request.json").read_bytes())
        report, _, events = validate_report(stage, admitted)
        assert report["outcome"] == "interrupted"
        assert any(event["type"] == "owner_heartbeat_expired" for event in events)
        assert_cancel_evidence(report, events, "owner_lost")
        inspection = subprocess.run(
            ["docker", "inspect", "terrain-pilot-" + run], capture_output=True
        )
        wait(
            lambda: subprocess.run(
                ["docker", "inspect", "terrain-pilot-" + run], capture_output=True
            ).returncode
            != 0
        )
        with sqlite3.connect(directory / "ledger.sqlite") as db:
            before = db.execute(
                "SELECT status,report_sha FROM runs WHERE id=?", (run,)
            ).fetchone()
        assert before == ("running", None)
        engine = Engine(directory, start=False)
        try:
            recovered = engine.store.get(run)
            assert (
                recovered["status"] == "interrupted" and recovered["report_sha"] is None
            )
            assert engine.store.get(cancelled["id"])["status"] == "completed"
            try:
                engine.report(run)
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Unpublished interrupted stage became downloadable"
                )
        finally:
            engine.close()
        subprocess.run(
            [
                sys.executable,
                "scripts/verify_reference.py",
                str(stage),
                "--output",
                str(stage / "reference.json"),
            ],
            cwd=ROOT,
            check=True,
            timeout=30,
        )
        checks.append(
            "Hard owner termination closes parent pipe; heartbeat expiry stops plant, cancels real action, reaps both servers and removes owned container"
        )
        checks.append(
            "Restart retains completed cancellation receipt, marks unpublished active run interrupted, and does not expose its stage as verified output"
        )
        result = {
            "schema": "terrain-lifecycle/v1",
            "completed_utc": now(),
            "implementation": identity(),
            "checks": checks,
            "cancelled_run": cancelled["id"],
            "owner_loss_run": run,
            "owner_loss_report": report["outcome"],
            "initial_post_exit_container_lookup": inspection.returncode,
            "limits": "Actual isolated HTTP and process execution; observed single interruption, not a universal failure-time guarantee.",
        }
        write_json(directory / "lifecycle.json", result)
        print(json.dumps(result), flush=True)
    finally:
        if actual_pid is not None:
            try:
                os.kill(actual_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        if process.poll() is None:
            process.wait(timeout=15)


if __name__ == "__main__":
    main()
