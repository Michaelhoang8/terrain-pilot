"""Copy verified qualification receipts into a bounded, explicitly chosen catalog."""

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot.contract import digest, identity, write_json
from pilot.engine import validate_report

FILES = (
    "request.json",
    "report.json",
    "events.jsonl",
    "container.json",
    "effective-parameters.yaml",
    "reference.json",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, default=ROOT / "studies/qualified")
    args = parser.parse_args()
    destination = args.destination.resolve()
    if not destination.is_relative_to(ROOT):
        raise ValueError("Retained evidence must stay in this project")
    qualification = json.loads((args.source / "qualification.json").read_bytes())
    assert qualification["implementation"] == identity()
    rows = []
    for case in qualification["cases"]:
        source = args.source / case["id"]
        report, raw, _ = validate_report(
            source, json.loads((source / "request.json").read_bytes())
        )
        assert report["implementation"] == identity()
        output = destination / case["id"]
        output.mkdir(parents=True, exist_ok=False)
        for name in FILES:
            shutil.copyfile(source / name, output / name)
        rows.append(
            {
                "id": case["id"],
                "directory": output.relative_to(ROOT).as_posix(),
                "request": report["request"],
                "outcome": report["outcome"],
                "report_sha256": digest(raw),
                "run_id": report["run_id"],
            }
        )
    write_json(
        ROOT / "studies/catalog.json", {"schema": "terrain-catalog/v1", "runs": rows}
    )
    (ROOT / "evidence").mkdir(exist_ok=True)
    write_json(ROOT / "evidence/qualification.json", qualification)
    print(
        json.dumps(
            {"published_local_catalog": len(rows), "destination": str(destination)}
        )
    )


if __name__ == "__main__":
    main()
