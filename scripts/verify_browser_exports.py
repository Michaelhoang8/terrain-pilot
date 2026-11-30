"""Bind actual browser downloads to source records and a read-only local ledger.

This verifier imports no application modules. It checks exported objects against
the original report/event bytes, ledger payload and complete revision history.
The separate numerical oracle remains responsible for motion reconciliation.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(path, runtime):
    downloaded = path.read_bytes()
    value = json.loads(downloaded)
    assert set(value) == {"report", "events", "history"}
    run_id = value["report"]["run_id"]
    catalog = json.loads((ROOT / "studies/catalog.json").read_bytes())
    retained = next((row for row in catalog["runs"] if row["run_id"] == run_id), None)
    if retained:
        directory = ROOT / retained["directory"]
        expected_sha = retained["report_sha256"]
        assert value["history"] == []
        ledger_status = "retained immutable catalog"
    else:
        database = (runtime / "ledger.sqlite").resolve()
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            assert row is not None, "Downloaded run is absent from the ledger"
            assert row["status"] == "completed" and row["report_sha"]
            history = [
                dict(item)
                for item in db.execute(
                    "SELECT * FROM history WHERE run_id=? ORDER BY revision", (run_id,)
                )
            ]
            assert value["history"] == history
            assert [item["revision"] for item in history] == list(
                range(1, row["revision"] + 1)
            )
            assert history[-1]["status"] == row["status"]
            assert history[-1]["at"] == row["updated"]
            payload_raw = row["payload"].encode("utf-8")
            assert sha(payload_raw) == row["payload_sha"]
            payload = json.loads(payload_raw)
            for name in ("request", "implementation", "source_sha256"):
                assert payload[name] == value["report"][name]
            expected_sha = row["report_sha"]
            ledger_status = row["status"]
        directory = runtime / "runs" / run_id

    # Read each accepted source once; compare the downloaded semantic objects
    # without requiring a browser to preserve the source JSON whitespace.
    raw_report = (directory / "report.json").read_bytes()
    raw_events = (directory / "events.jsonl").read_bytes()
    assert sha(raw_report) == expected_sha
    assert json.loads(raw_report) == value["report"]
    assert [json.loads(line) for line in raw_events.splitlines()] == value["events"]
    assert sha(raw_events) == value["report"]["events"]["sha256"]
    reference = json.loads((directory / "reference.json").read_bytes())
    assert reference["report_sha256"] == expected_sha
    assert reference["source_sha256"] == value["report"]["source_sha256"]
    assert reference["run_id"] == run_id
    return {
        "download": path.relative_to(ROOT).as_posix()
        if path.is_relative_to(ROOT)
        else path.name,
        "bytes": len(downloaded),
        "sha256": sha(downloaded),
        "run_id": run_id,
        "ledger_status": ledger_status,
        "outcome": value["report"]["outcome"],
        "source_report_sha256": expected_sha,
        "method_sha256": value["report"]["implementation"]["sha256"],
        "samples": len(value["report"]["samples"]),
        "events": len(value["events"]),
        "history_revisions": len(value["history"]),
        "checks": "Exact source report/events and full SQLite history/payload agree",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", nargs="+", type=Path)
    parser.add_argument("--runtime", type=Path, default=ROOT / "runtime/workbench")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "Read-only download/source/SQLite verification; no browser interaction or native execution",
        "verifier_sha256_lf": sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        "exports": [
            verify(path.resolve(), args.runtime.resolve()) for path in args.exports
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"verified_exports": len(result["exports"])}))


if __name__ == "__main__":
    main()
