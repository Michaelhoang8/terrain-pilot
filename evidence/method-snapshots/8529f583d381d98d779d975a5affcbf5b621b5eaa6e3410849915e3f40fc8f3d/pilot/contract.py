"""Strict requests and identities shared by host orchestration and ROS execution."""

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = (
    "nominal",
    "progress-timeout",
    "stall-recovery",
    "tf-loss",
    "cancel",
    "deadline",
    "blocked-goal",
)
METHOD_FILES = (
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
)


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def identity():
    files = {
        name: digest((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
        for name in METHOD_FILES
    }
    return {
        "schema": "terrain-method/v1",
        "files": files,
        "sha256": digest(canonical(files)),
    }


def request(value):
    if not isinstance(value, dict) or set(value) != {
        "scenario",
        "planner",
        "start",
        "goal",
    }:
        raise ValueError("Choose scenario, planner, start and goal only")
    if (
        not isinstance(value["scenario"], str)
        or not isinstance(value["planner"], str)
        or value["scenario"] not in SCENARIOS
        or value["planner"]
        not in (
            "AStar",
            "Dijkstra",
        )
    ):
        raise ValueError("Unknown scenario or planner")
    result = {"scenario": value["scenario"], "planner": value["planner"]}
    for key in ("start", "goal"):
        coordinates = value[key]
        if not isinstance(coordinates, list) or len(coordinates) != 2:
            raise ValueError("Coordinates must be two numbers")
        if any(
            type(x) not in (float, int) or not -3 <= x <= 3 or not math.isfinite(x)
            for x in coordinates
        ):
            raise ValueError(
                "Coordinates must be finite numbers between -3 and 3 metres"
            )
        result[key] = [float(x) for x in coordinates]
    return result


def write_json(path, value):
    path.write_bytes(canonical(value) + b"\n")
