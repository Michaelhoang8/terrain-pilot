"""One local owner, two admitted jobs, and atomic publication of terminal evidence."""

import json
from pathlib import Path
import subprocess
import sys
import threading
import time

from .contract import ROOT, digest, identity, request, write_json
from .map import Map
from .ownership import OwnerLock
from .store import Store
from . import docker

LOADED_IDENTITY = identity()
RUNNER_TIMEOUT = 210


def validate_report(directory, admitted):
    raw = (directory / "report.json").read_bytes()
    if len(raw) > 12000000:
        raise ValueError("Report exceeds bounded evidence budget")
    report = json.loads(raw)
    events_raw = (directory / "events.jsonl").read_bytes()
    if len(events_raw) > 6000000:
        raise ValueError("Event trace exceeds bounded evidence budget")
    events = [json.loads(line) for line in events_raw.splitlines()]
    if (
        report["run_id"] != admitted["run_id"]
        or report["request"] != admitted["request"]
        or report["implementation"] != admitted["implementation"]
        or report["source_sha256"] != admitted["source_sha256"]
    ):
        raise ValueError("Terminal report does not match admitted identity")
    if report["events"] != {"count": len(events), "sha256": digest(events_raw)}:
        raise ValueError("ROS event trace integrity mismatch")
    if [event["sequence"] for event in events] != list(range(len(events))):
        raise ValueError("ROS event sequence is incomplete")
    if any(a["t_ns"] > b["t_ns"] for a, b in zip(events, events[1:])):
        raise ValueError("ROS event clock is not monotonic")
    reaped = [event for event in events if event["type"] == "server_reaped"]
    started = [event for event in events if event["type"] == "server_started"]
    if len(reaped) != 2 or {event["detail"]["pid"] for event in reaped} != {
        event["detail"]["pid"] for event in started
    }:
        raise ValueError("Missing owned server cleanup evidence")
    if any(event["detail"]["exit_code"] != 0 for event in reaped):
        raise ValueError("A Nav2 server exited abnormally")
    if report["plant_failure"] is not None:
        raise ValueError("Authored plant rejected a command or footprint")
    container = json.loads((directory / "container.json").read_text(encoding="utf-8"))
    if (
        container["state"]["Running"]
        or container["state"]["ExitCode"] != 0
        or container["state"]["OOMKilled"]
    ):
        raise ValueError("Owned container did not terminate cleanly")
    if container["limits"] != {
        "memory": 805306368,
        "memory_swap": 805306368,
        "nano_cpus": 2000000000,
        "network": "none",
        "read_only": True,
        "pids": 192,
    }:
        raise ValueError("Execution resource/isolation contract differs")
    if report["execution_image_id"] != container["image_id"]:
        raise ValueError("Execution image identity mismatch")
    if report["effective_parameters_sha256"] != digest(
        (directory / "effective-parameters.yaml").read_bytes()
    ):
        raise ValueError("Effective parameter identity mismatch")
    return report, raw, events


class Engine:
    def __init__(self, directory=None, start=True):
        self.directory = Path(directory or ROOT / "runtime/workbench").resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = OwnerLock(self.directory / "owner.lock")
        self.store = Store(self.directory / "ledger.sqlite")
        self.store.recover()
        self.world = Map()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.worker = threading.Thread(
            target=self.work, name="owned-ros-queue", daemon=True
        )
        self.retained = {}
        catalog = ROOT / "studies/catalog.json"
        if catalog.exists():
            self.retained = {
                row["id"]: row
                for row in json.loads(catalog.read_text(encoding="utf-8"))["runs"]
            }
        if start:
            self.worker.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.worker.is_alive():
            self.worker.join(timeout=20)
        if self.worker.is_alive():
            raise RuntimeError(
                "Owned ROS worker has not stopped; retaining ownership lock"
            )
        self.lock.close()

    def submit(self, key, value):
        if identity() != LOADED_IDENTITY:
            raise ValueError(
                "Loaded implementation differs from disk; restart the service"
            )
        value = request(value)
        if self.world.clearance(*value["start"]) < 0.2:
            raise ValueError(
                "Start requires at least 0.20m clearance from blocked or unknown cells"
            )
        row, created = self.store.submit(key, value, identity(), self.world.sha256)
        self.wake.set()
        return self.summary(row), created

    def cancel(self, run_id, version):
        row = self.store.cancel(run_id, version)
        directory = self.directory / "runs" / run_id
        if directory.exists():
            (directory / "cancel").write_text("requested", encoding="ascii")
        return self.summary(row)

    def summary(self, row):
        value = {
            name: row[name]
            for name in ("id", "status", "revision", "created", "updated", "error")
        }
        value["request"] = json.loads(row["payload"])["request"]
        value["retained"] = False
        if row["report_sha"]:
            value["outcome"] = self.report(row["id"])["outcome"]
        return value

    def listing(self):
        return [
            dict(row, retained=True, status="completed", revision=1)
            for row in self.retained.values()
        ] + [self.summary(row) for row in self.store.list()]

    def report(self, run_id):
        if run_id in self.retained:
            item = self.retained[run_id]
            directory, expected = ROOT / item["directory"], item["report_sha256"]
        else:
            row = self.store.get(run_id)
            if row["status"] != "completed" or not row["report_sha"]:
                raise ValueError("This run has no published terminal evidence")
            directory, expected = self.directory / "runs" / run_id, row["report_sha"]
        raw = (directory / "report.json").read_bytes()
        if digest(raw) != expected:
            raise ValueError("Published report integrity mismatch")
        result = json.loads(raw)
        if result["source_sha256"] != self.world.sha256:
            raise ValueError("Published report belongs to a different source map")
        return result

    def detail(self, run_id):
        report = self.report(run_id)
        directory = (
            ROOT / self.retained[run_id]["directory"]
            if run_id in self.retained
            else self.directory / "runs" / run_id
        )
        raw = (directory / "events.jsonl").read_bytes()
        if digest(raw) != report["events"]["sha256"]:
            raise ValueError("Published event integrity mismatch")
        return {
            "report": report,
            "events": [json.loads(line) for line in raw.splitlines()],
            "history": []
            if run_id in self.retained
            else self.store.get(run_id)["history"],
        }

    def work(self):
        while not self.stop.is_set():
            row = self.store.claim()
            if not row:
                self.wake.wait(0.3)
                self.wake.clear()
                continue
            directory = self.directory / "runs" / row["id"]
            payload = json.loads(row["payload"])
            admitted = {**payload, "run_id": row["id"]}
            process = None
            try:
                directory.mkdir(parents=True, exist_ok=False)
                write_json(directory / "request.json", admitted)
                if (
                    payload["implementation"] != identity()
                    or identity() != LOADED_IDENTITY
                ):
                    raise ValueError("Method changed after admission")
                with (directory / "owner.log").open("w", encoding="utf-8") as output:
                    process = subprocess.Popen(
                        [
                            # This runner imports only the standard library. Use
                            # the actual interpreter, not a Windows venv launcher.
                            getattr(sys, "_base_executable", sys.executable),
                            str(ROOT / "scripts/run_case.py"),
                            "--output",
                            str(directory),
                            "--admitted",
                            "--watch-parent",
                        ],
                        cwd=ROOT,
                        stdin=subprocess.PIPE,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                    )
                    deadline = time.monotonic() + RUNNER_TIMEOUT
                    while process.poll() is None:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(
                                "Owned runner exceeded its 210-second total budget"
                            )
                        if self.stop.is_set() or self.store.get(row["id"])["cancelled"]:
                            (directory / "cancel").write_text(
                                "requested", encoding="ascii"
                            )
                        time.sleep(0.2)
                    if process.returncode:
                        raise RuntimeError(
                            f"ROS execution exited {process.returncode}; inspect owned log"
                        )
                report, raw, _ = validate_report(directory, admitted)
                with (directory / "verification.log").open(
                    "w", encoding="utf-8"
                ) as output:
                    subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "scripts/verify_reference.py"),
                            str(directory),
                            "--output",
                            str(directory / "reference.json"),
                        ],
                        cwd=ROOT,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        check=True,
                        timeout=25,
                    )
                if (
                    identity() != payload["implementation"]
                    or Map().sha256 != payload["source_sha256"]
                ):
                    raise ValueError("Source/method drift before local publication")
                self.store.finish(row["id"], digest(raw), outcome=report["outcome"])
            except Exception as error:
                self.store.finish(row["id"], error=str(error)[:1200])
            finally:
                if process and process.stdin:
                    process.stdin.close()
                if process and process.poll() is None:
                    docker.reap(process)
                    try:
                        owned = docker.stop_owned(row["id"])
                        if owned is not None:
                            docker.call(["rm", "terrain-pilot-" + row["id"]])
                        write_json(
                            directory / "fallback-cleanup.json", {"confirmed": True}
                        )
                    except Exception as error:
                        write_json(
                            directory / "fallback-cleanup.json",
                            {"confirmed": False, "error": str(error)[:600]},
                        )
