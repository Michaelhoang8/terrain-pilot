"""Execute the bounded scenario matrix through actual ROS 2 actions, serially."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot.contract import identity, now, write_json
from pilot.engine import validate_report

CASES = (
    ("nominal-astar", "nominal", "AStar", "succeeded", [4]),
    ("nominal-dijkstra", "nominal", "Dijkstra", "succeeded", [4]),
    ("progress-timeout", "progress-timeout", "AStar", "controller_failed", [6]),
    ("stall-recovery", "stall-recovery", "AStar", "succeeded", [6, 4]),
    ("tf-loss", "tf-loss", "AStar", "controller_failed", [6]),
    ("action-cancel", "cancel", "AStar", "cancelled", [5]),
    ("action-deadline", "deadline", "AStar", "timed_out", [5]),
    ("blocked-goal", "blocked-goal", "AStar", "planning_failed", []),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    method = identity()
    records = []
    for slug, scenario, planner, outcome, statuses in CASES:
        directory = args.output / slug
        subprocess.run(
            [
                sys.executable,
                "scripts/run_case.py",
                "--scenario",
                scenario,
                "--planner",
                planner,
                "--output",
                str(directory),
            ],
            cwd=ROOT,
            check=True,
            timeout=180,
        )
        admitted = json.loads((directory / "request.json").read_bytes())
        report, _, events = validate_report(directory, admitted)
        assert report["implementation"] == method == identity()
        assert report["outcome"] == outcome, (slug, report["outcome"], report["error"])
        assert [a["controller"]["status"] for a in report["attempts"]] == statuses
        if outcome == "succeeded":
            assert report["goal_error_m"] <= 0.08
        if scenario == "stall-recovery":
            assert any(e["type"] == "recovery_started" for e in events)
            assert report["attempts"][0]["controller"]["error_code"] == 105
        if scenario in ("tf-loss", "progress-timeout"):
            # This is the observed Nav2 progress-checker abort, not an asserted
            # transform-specific error or a universal fault response guarantee.
            assert report["attempts"][0]["controller"]["error_code"] == 105
        subprocess.run(
            [
                sys.executable,
                "scripts/verify_reference.py",
                str(directory),
                "--output",
                str(directory / "reference.json"),
            ],
            cwd=ROOT,
            check=True,
            timeout=30,
        )
        records.append(
            {
                "id": slug,
                "directory": str(directory.relative_to(ROOT))
                if directory.is_absolute()
                else directory.as_posix(),
                "outcome": outcome,
                "run_id": report["run_id"],
                "samples": len(report["samples"]),
                "goal_error_m": report["goal_error_m"],
                "controller_statuses": statuses,
            }
        )
        print(json.dumps({"qualified": slug, "outcome": outcome}), flush=True)
    write_json(
        args.output / "qualification.json",
        {
            "schema": "terrain-qualification/v1",
            "completed_utc": now(),
            "implementation": method,
            "cases": records,
            "scope": "Actual isolated ROS2/Nav2 actions on an authored ideal plant. Single observed run per case, not a latency distribution or hardware safety claim.",
        },
    )


if __name__ == "__main__":
    main()
