"""Actual owned stand-in processes exercise failure paths without a container."""

from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from pilot import docker
from pilot.engine import Engine

VALUE = {
    "scenario": "nominal",
    "planner": "AStar",
    "start": [-1.5, -1.5],
    "goal": [1.5, 1.5],
}
PYTHON = getattr(sys, "_base_executable", sys.executable)


def wait(predicate):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("Expected bounded terminal state")


class ProcessBounds(unittest.TestCase):
    def test_actual_stalled_docker_control_call_times_out(self):
        real_run = subprocess.run
        recorded = []

        def fake_docker(arguments, **kwargs):
            recorded.append((arguments, kwargs))
            return real_run([PYTHON, "-c", "import time; time.sleep(30)"], **kwargs)

        begun = time.monotonic()
        with patch("pilot.docker.subprocess.run", side_effect=fake_docker):
            with self.assertRaises(subprocess.TimeoutExpired):
                docker.call(["image", "inspect", "test"], timeout=0.15)
        self.assertLess(time.monotonic() - begun, 3)
        self.assertEqual(recorded[0][0], ["docker", "image", "inspect", "test"])
        self.assertEqual(recorded[0][1]["stdin"], subprocess.DEVNULL)

    def test_actual_stalled_runner_is_killed_reaped_and_never_published(self):
        real_popen = subprocess.Popen
        children = []

        def fake_runner(arguments, **kwargs):
            self.assertEqual(arguments[0], PYTHON)
            process = real_popen(
                [PYTHON, "-c", "import time; time.sleep(30)"], **kwargs
            )
            children.append(process)
            return process

        with tempfile.TemporaryDirectory() as temporary:
            with (
                patch("pilot.engine.RUNNER_TIMEOUT", 0.15),
                patch("pilot.engine.subprocess.Popen", side_effect=fake_runner),
                patch("pilot.engine.docker.stop_owned", return_value=None) as cleanup,
            ):
                engine = Engine(temporary)
                try:
                    row, _ = engine.submit("bounded-worker", VALUE)
                    wait(lambda: engine.store.get(row["id"])["status"] == "failed")
                    wait(lambda: children and children[0].poll() is not None)
                    wait(
                        lambda: (
                            Path(temporary)
                            / "runs"
                            / row["id"]
                            / "fallback-cleanup.json"
                        ).exists()
                    )
                    record = engine.store.get(row["id"])
                    self.assertIn("total budget", record["error"])
                    self.assertIsNone(record["report_sha"])
                    cleanup.assert_called_once_with(row["id"])
                finally:
                    engine.close()

    def test_stage_creation_failure_does_not_kill_worker(self):
        with tempfile.TemporaryDirectory() as temporary:
            engine = Engine(temporary, start=False)
            try:
                row, _ = engine.submit("existing-stage", VALUE)
                (Path(temporary) / "runs" / row["id"]).mkdir(parents=True)
                engine.worker.start()
                wait(lambda: engine.store.get(row["id"])["status"] == "failed")
                self.assertTrue(engine.worker.is_alive())
                self.assertIsNone(engine.store.get(row["id"])["report_sha"])
            finally:
                engine.close()

    def test_unowned_container_cleanup_rejects_before_stop(self):
        import json

        result = subprocess.CompletedProcess(
            [],
            0,
            json.dumps(
                [
                    {
                        "Config": {
                            "Labels": {
                                "io.terrain-pilot.owner": "other",
                                "io.terrain-pilot.run": "expected",
                            }
                        },
                        "State": {"Running": True},
                    }
                ]
            ),
            "",
        )
        with patch("pilot.docker.call", return_value=result) as called:
            with self.assertRaises(ValueError):
                docker.stop_owned("expected")
            self.assertEqual(called.call_count, 1)
