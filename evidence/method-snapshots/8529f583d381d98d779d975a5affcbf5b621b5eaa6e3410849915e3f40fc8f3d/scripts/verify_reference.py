"""Independent source raster, motion quadrature and action-trace reconciliation.

No pilot imports. Pillow decodes the original PGM; NumPy evaluates rectangle
distances and Simpson quadrature integrates commanded motion independently.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify_method(method):
    """Validate current or explicitly retained historical source, never relabel it."""
    expected_files = {
        "pilot/contract.py",
        "pilot/map.py",
        "pilot/geometry.py",
        "pilot/ros_run.py",
        "pilot/engine.py",
        "pilot/store.py",
        "pilot/ownership.py",
        "pilot/docker.py",
        "scripts/run_case.py",
        "scripts/verify_reference.py",
        "container/Dockerfile",
        "container/nav2.yaml",
    }
    files = method["files"]
    assert set(files) == expected_files
    canonical = json.dumps(
        files, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    assert re.fullmatch(r"[0-9a-f]{64}", method["sha256"])
    assert sha(canonical) == method["sha256"]
    source_root = ROOT
    if any(
        sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) != digest
        for name, digest in files.items()
    ):
        source_root = ROOT / "evidence/method-snapshots" / method["sha256"]
        snapshot = json.loads((source_root / "snapshot.json").read_bytes())
        assert snapshot["method"] == method
    for name, digest in files.items():
        assert (
            sha((source_root / name).read_bytes().replace(b"\r\n", b"\n")) == digest
        ), name
    return source_root.relative_to(ROOT).as_posix()


def verify(directory):
    report_raw = (directory / "report.json").read_bytes()
    report = json.loads(report_raw)
    event_raw = (directory / "events.jsonl").read_bytes()
    events = [json.loads(line) for line in event_raw.splitlines()]
    commands = [
        event["detail"] for event in events if event["type"] == "cmd_vel_received"
    ]
    admitted = json.loads((directory / "request.json").read_bytes())
    assert report["request"] == admitted["request"]
    assert report["run_id"] == admitted["run_id"]
    assert report["implementation"] == admitted["implementation"]
    method_source = verify_method(report["implementation"])
    source = ROOT / "sources/nav2/tb3_sandbox.pgm"
    assert (
        sha(source.read_bytes()) == report["source_sha256"] == admitted["source_sha256"]
    )
    with Image.open(source) as image:
        raw = np.asarray(image).copy()
    assert raw.shape == (384, 384)
    occupancy = (255 - raw.astype(float)) / 255
    blocked = np.flipud(occupancy >= 0.196)
    iy, ix = np.nonzero(blocked)
    # Every qualifying pose is within [-3,3]. Discard only rectangles farther
    # than the capped0.6m clearance distance from that entire allowed region.
    centres = np.column_stack((-10 + (ix + 0.5) * 0.05, -10 + (iy + 0.5) * 0.05))
    centres = centres[(np.abs(centres) <= 3.7).all(axis=1)]

    def clearance(points):
        points = np.asarray(points)
        result = []
        for start in range(0, len(points), 32):
            delta = np.maximum(
                np.abs(points[start : start + 32, None, :] - centres[None, :, :])
                - 0.025,
                0,
            )
            result.extend(
                np.minimum(
                    0.6, np.sqrt((delta * delta).sum(axis=2)).min(axis=1)
                ).tolist()
            )
        return np.asarray(result)

    # Composite Simpson rule is an independent integration, not reuse of the
    # implementation's closed-form arc displacement.
    weights = np.ones(129)
    weights[1:-1:2] = 4
    weights[2:-1:2] = 2
    nodes = np.linspace(0, 1, 129)

    def integrate(pose, velocity, dt):
        linear, angular = velocity
        angles = pose[2] + angular * dt * nodes
        dx = linear * dt / 384 * np.dot(weights, np.cos(angles))
        dy = linear * dt / 384 * np.dot(weights, np.sin(angles))
        yaw = (pose[2] + angular * dt + math.pi) % (2 * math.pi) - math.pi
        return np.array([pose[0] + dx, pose[1] + dy, yaw])

    samples = report["samples"]
    assert 0 < len(samples) <= 9000
    motion_error = clearance_error = 0.0
    minimum_clearance = 0.6
    previous = None
    command_position = -1
    for sample in samples:
        assert 0 <= sample["dt_s"] <= 0.1
        assert sample["dt_s"] == min(0.1, sample["elapsed_s"])
        before, actual = np.array(sample["before"]), np.array(sample["pose"])
        assert np.isfinite(before).all() and np.isfinite(actual).all()
        assert (np.abs(before[:2]) <= 3).all() and (np.abs(actual[:2]) <= 3).all()
        if previous:
            assert sample["t_ns"] > previous["t_ns"]
            assert before.tolist() == previous["pose"]
        applied = sample["applied"]
        while (
            command_position + 1 < len(commands)
            and commands[command_position + 1]["received_t_ns"] <= sample["t_ns"]
        ):
            command_position += 1
        if command_position >= 0:
            command = commands[command_position]
            assert sample["command"] == [command["linear_x"], command["angular_z"]]
            age = (sample["t_ns"] - command["received_t_ns"]) / 1e9
            assert abs(age - sample["command_age_s"]) < 1e-12
        else:
            assert sample["command"] == [0.0, 0.0] and sample["command_age_s"] is None
        stopped = (
            sample["stall"]
            or sample["owner_lost"]
            or sample["command_age_s"] is None
            or sample["command_age_s"] >= 0.3
        )
        assert applied == ([0.0, 0.0] if stopped else sample["command"])
        assert abs(applied[0]) <= 0.5 and abs(applied[1]) <= 2
        steps = max(1, math.ceil(abs(applied[0]) * sample["dt_s"] / 0.005))
        slack = abs(applied[0]) * sample["dt_s"] / steps / 2
        checkpoints = [
            integrate(before, applied, sample["dt_s"] * i / steps)
            for i in range(steps + 1)
        ]
        distances = clearance([point[:2] for point in checkpoints])
        minimum = float(distances.min())
        clearance_error = max(
            clearance_error, abs(minimum - sample["sample_clearance_m"])
        )
        assert abs(slack - sample["arc_sampling_slack_m"]) < 1e-14
        assert sample["sweep_accepted"] == (minimum >= 0.12 + slack)
        expected = checkpoints[-1] if sample["sweep_accepted"] else before
        difference = np.abs(expected - actual)
        difference[2] = abs(
            math.atan2(
                math.sin(expected[2] - actual[2]), math.cos(expected[2] - actual[2])
            )
        )
        motion_error = max(motion_error, float(difference.max()))
        if (
            sample["stall"]
            or sample["command_age_s"] is None
            or sample["command_age_s"] >= 0.3
        ):
            assert applied == [0.0, 0.0]
        minimum_clearance = min(minimum_clearance, minimum - slack)
        previous = sample
    assert motion_error < 1e-9 and clearance_error < 1e-9
    assert minimum_clearance >= 0.12 - 1e-9 and report["plant_failure"] is None
    assert report["final_pose"] == samples[-1]["pose"]
    assert (
        abs(
            math.dist(report["final_pose"][:2], report["request"]["goal"])
            - report["goal_error_m"]
        )
        < 1e-12
    )
    assert report["events"] == {"count": len(events), "sha256": sha(event_raw)}
    assert [event["sequence"] for event in events] == list(range(len(events)))
    assert all(a["t_ns"] <= b["t_ns"] for a, b in zip(events, events[1:]))
    actual_plans = [
        event["detail"] for event in events if event["type"] == "planner_result"
    ]
    actual_results = [
        event["detail"] for event in events if event["type"] == "controller_result"
    ]
    assert actual_results == [attempt["controller"] for attempt in report["attempts"]]
    assert actual_plans[: len(report["attempts"])] == [
        attempt["planner"] for attempt in report["attempts"]
    ]
    for attempt in report["attempts"]:
        assert (
            attempt["planner"]["status"] == 4 and attempt["planner"]["error_code"] == 0
        )
        assert len(attempt["planner"]["path"]) > 1
        if attempt["controller"]["status"] == 4:
            assert attempt["controller"]["error_code"] == 0
            assert (
                math.dist(
                    attempt["controller"]["final_pose"][:2], report["request"]["goal"]
                )
                <= 0.08 + 1e-8
            )
    cleanups = [event["detail"] for event in events if event["type"] == "server_reaped"]
    assert len(cleanups) == 2 and all(record["exit_code"] == 0 for record in cleanups)
    assert {record["pid"] for record in cleanups} == {
        event["detail"]["pid"] for event in events if event["type"] == "server_started"
    }
    container = json.loads((directory / "container.json").read_bytes())
    assert report["execution_image_id"] == container["image_id"] == admitted["image_id"]
    assert (
        container["state"]["ExitCode"] == 0
        and not container["state"]["Running"]
        and not container["state"]["OOMKilled"]
    )
    return {
        "run_id": report["run_id"],
        "outcome": report["outcome"],
        "source_sha256": report["source_sha256"],
        "report_sha256": sha(report_raw),
        "method_source": method_source,
        "verifier_sha256_lf": sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        "samples": len(samples),
        "events": len(events),
        "action_results": actual_results,
        "maximum_motion_error_m_or_rad": motion_error,
        "maximum_clearance_error_m": clearance_error,
        "minimum_conservative_swept_clearance_m": minimum_clearance,
        "goal_error_m": report["goal_error_m"],
        "scope": "Independent source raster, Simpson motion quadrature, rectangle geometry and action/event/result identity. Does not reimplement NavFn or certify a physical robot.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.directory)
    if args.output:
        args.output.write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    print(json.dumps(result))
