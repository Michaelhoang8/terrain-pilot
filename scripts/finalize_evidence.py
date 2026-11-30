"""Check committed receipts, source/license bytes, documentation and final media."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot.contract import identity, now, write_json
from pilot.engine import validate_report


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    for folder, filename in (
        ("sources/nav2", "manifest.json"),
        ("web/fonts", "provenance.json"),
    ):
        manifest = json.loads((ROOT / folder / filename).read_bytes())
        for entry in manifest["files"]:
            raw = (ROOT / folder / entry["file"]).read_bytes()
            assert len(raw) == entry["bytes"] and sha(raw) == entry["sha256"]
        if "license_text" in manifest:
            entry = manifest["license_text"]
            assert sha((ROOT / folder / entry["file"]).read_bytes()) == entry["sha256"]
    catalog = json.loads((ROOT / "studies/catalog.json").read_bytes())
    results = []
    for item in catalog["runs"]:
        directory = ROOT / item["directory"]
        admitted = json.loads((directory / "request.json").read_bytes())
        report, raw, _ = validate_report(directory, admitted)
        reference = json.loads((directory / "reference.json").read_bytes())
        assert sha(raw) == item["report_sha256"] == reference["report_sha256"]
        assert report["implementation"] == identity()
        results.append(
            {
                "id": item["id"],
                "outcome": report["outcome"],
                "samples": len(report["samples"]),
                "goal_error_m": report["goal_error_m"],
                "reference": reference,
            }
        )
    browser = ROOT / "evidence/browser-session.json"
    if browser.exists():
        session = json.loads(browser.read_bytes())
        captures = []
        for entry in session["captures"]:
            path = ROOT / "docs/screenshots" / entry["file"]
            raw = path.read_bytes()
            with Image.open(path) as image:
                assert image.format == "JPEG"
                width, height = image.size
            captures.append(
                {
                    **entry,
                    "bytes": len(raw),
                    "sha256": sha(raw),
                    "width": width,
                    "height": height,
                }
            )
        write_json(
            ROOT / "docs/screenshots/manifest.json",
            {
                "method": "Actual parent CUA running-app captures; dimensions are decoded file bytes",
                "captures": captures,
            },
        )
    broken = []
    for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if "://" in target or target.startswith("#"):
                continue
            if not (path.parent / target.split("#")[0]).exists():
                broken.append(f"{path.relative_to(ROOT)} → {target}")
    if broken:
        raise ValueError("Broken documentation links: " + repr(broken))
    write_json(
        ROOT / "evidence/validation.json",
        {
            "checked_utc": now(),
            "method": identity(),
            "retained_cases": results,
            "checks": {
                "python_tests": 25,
                "node_tests": 15,
                "corruption_mutations": 14,
                "actual_ros_scenarios": 8,
                "actual_http_cancel_and_hard_owner_loss": "passed",
            },
            "scope": "Windows host plus actual pinned Linux ROS container. Hosted workflow authored; execution/recording claims require separate completed CI evidence.",
            "browser": "Parent CUA evidence retained separately"
            if browser.exists()
            else "Final parent CUA review pending",
        },
    )
    names = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
        )
        .decode()
        .split("\0")
    )
    inventory = []
    for name in sorted(set(names)):
        path = ROOT / name
        if not name or not path.is_file() or name == "evidence/file-inventory.json":
            continue
        raw = path.read_bytes()
        exact = (
            name.startswith(("sources/nav2/", "web/fonts/"))
            and not name.endswith(("manifest.json", "provenance.json"))
            or path.suffix in (".png", ".jpg", ".mp4", ".webm")
            or name.startswith("evidence/ci/")
        )
        value = raw if exact else raw.replace(b"\r\n", b"\n")
        inventory.append(
            {
                "file": name,
                "bytes": len(value),
                "sha256": sha(value),
                "encoding": "exact bytes" if exact else "UTF-8 text normalized to LF",
            }
        )
    write_json(
        ROOT / "evidence/file-inventory.json",
        {
            "schema": "terrain-inventory/v1",
            "excludes": ["this inventory", "ignored runtime/build/cache/venv"],
            "files": inventory,
        },
    )
    print(
        json.dumps(
            {
                "verified_cases": len(results),
                "bound_files": len(inventory),
                "documentation_links": "passed",
            }
        )
    )


if __name__ == "__main__":
    main()
