"""Reject controlled corruption of real retained execution receipts."""

import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot.contract import canonical, digest, now, write_json
from pilot.engine import validate_report

spec = importlib.util.spec_from_file_location(
    "independent_terrain_reference", ROOT / "scripts/verify_reference.py"
)
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads((args.directory / "report.json").read_bytes())
    admitted = json.loads((args.directory / "request.json").read_bytes())
    validate_report(args.directory, admitted)
    oracle.verify(args.directory)
    checks = []
    mutations = {
        "different admitted run": lambda r: r.update(run_id="wrong"),
        "different map identity": lambda r: r.update(source_sha256="0" * 64),
        "different implementation": lambda r: r["implementation"].update(
            sha256="0" * 64
        ),
        "unbound event bytes": lambda r: r["events"].update(sha256="0" * 64),
        "plant collision rejection": lambda r: r.update(plant_failure="collision"),
        "different native image": lambda r: r.update(
            execution_image_id="sha256:" + "0" * 64
        ),
    }
    with tempfile.TemporaryDirectory(prefix="terrain-corruption-") as temporary:
        base = Path(temporary)
        for name, mutation in mutations.items():
            directory = base / str(len(checks))
            shutil.copytree(args.directory, directory)
            changed = copy.deepcopy(report)
            mutation(changed)
            write_json(directory / "report.json", changed)
            try:
                validate_report(directory, admitted)
            except (ValueError, AssertionError):
                checks.append(name)
            else:
                raise AssertionError("Publication gate accepted " + name)
        for name in (
            "resource bound",
            "native OOM",
            "parameter bytes",
            "rehash abnormal server exit",
        ):
            directory = base / str(len(checks))
            shutil.copytree(args.directory, directory)
            if name in ("resource bound", "native OOM"):
                container = json.loads((directory / "container.json").read_bytes())
                if name == "resource bound":
                    container["limits"]["network"] = "host"
                else:
                    container["state"]["OOMKilled"] = True
                write_json(directory / "container.json", container)
            elif name == "parameter bytes":
                with (directory / "effective-parameters.yaml").open("ab") as stream:
                    stream.write(b"\n# changed\n")
            else:
                events = [
                    json.loads(line)
                    for line in (directory / "events.jsonl").read_bytes().splitlines()
                ]
                next(e for e in events if e["type"] == "server_reaped")["detail"][
                    "exit_code"
                ] = 9
                raw = b"".join(canonical(event) + b"\n" for event in events)
                (directory / "events.jsonl").write_bytes(raw)
                changed = copy.deepcopy(report)
                changed["events"]["sha256"] = digest(raw)
                write_json(directory / "report.json", changed)
            try:
                validate_report(directory, admitted)
            except (ValueError, AssertionError):
                checks.append(name)
            else:
                raise AssertionError("Publication gate accepted " + name)
        numerical = {
            "impossible integrated pose": lambda r: r["samples"][10][
                "pose"
            ].__setitem__(0, 0.5),
            "wrong command age": lambda r: next(
                s for s in r["samples"] if s["command_age_s"] is not None
            ).update(command_age_s=9),
            "wrong reported clearance": lambda r: r["samples"][0].update(
                sample_clearance_m=0.5
            ),
            "wrong terminal goal distance": lambda r: r.update(goal_error_m=0.0),
        }
        for name, mutation in numerical.items():
            directory = base / str(len(checks))
            shutil.copytree(args.directory, directory)
            changed = copy.deepcopy(report)
            mutation(changed)
            write_json(directory / "report.json", changed)
            # Structural publication validation alone is insufficient: the
            # independently implemented numerical gate must also reject this.
            validate_report(directory, admitted)
            try:
                oracle.verify(directory)
            except (ValueError, AssertionError):
                checks.append(name)
            else:
                raise AssertionError("Independent oracle accepted " + name)
    write_json(
        args.output,
        {
            "schema": "terrain-corruption/v1",
            "checked_utc": now(),
            "source_run_id": report["run_id"],
            "implementation": report["implementation"],
            "rejected": checks,
            "count": len(checks),
            "unchanged_passed": True,
            "scope": "Temporary mutations of an actual record, never live workbench state or source files.",
        },
    )
    print(json.dumps({"rejected": len(checks), "passed": True}))


if __name__ == "__main__":
    main()
