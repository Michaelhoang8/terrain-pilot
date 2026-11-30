"""Reconcile old records against retained source without changing their receipts."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.verify_reference import verify


def main():
    catalog = json.loads((ROOT / "studies/catalog.json").read_bytes())
    directories = [ROOT / row["directory"] for row in catalog["runs"]]
    directories.extend(
        ROOT / "evidence" / name
        for name in (
            "browser-run-native",
            "browser-cancelled-native",
            "browser-cancelled-followup-native",
        )
    )
    results = []
    for directory in directories:
        value = verify(directory)
        old = json.loads((directory / "report.json").read_bytes())
        assert (
            old["implementation"]["sha256"]
            == "1152808f1e6722913f29e406b9f8e54992458a28cb8baad65b4b55df7700780d"
        )
        results.append(
            {"directory": directory.relative_to(ROOT).as_posix(), "verification": value}
        )
    output = {
        "schema": "terrain-historical-recheck/v1",
        "scope": "Fresh independent reconciliation against the original hash-bound method snapshot. No native execution or overwrite of original reports/reference receipts.",
        "runs": results,
        "cases": len(results),
        "samples": sum(row["verification"]["samples"] for row in results),
    }
    (ROOT / "evidence/historical-recheck.json").write_text(
        json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {"cases": output["cases"], "samples": output["samples"], "passed": True}
        )
    )


if __name__ == "__main__":
    main()
