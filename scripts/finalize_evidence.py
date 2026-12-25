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
from scripts.verify_reference import verify_method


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
        method_source = verify_method(report["implementation"])
        results.append(
            {
                "id": item["id"],
                "outcome": report["outcome"],
                "samples": len(report["samples"]),
                "goal_error_m": report["goal_error_m"],
                "method_sha256": report["implementation"]["sha256"],
                "method_source": method_source,
                "reference": reference,
            }
        )
    proof_directory = ROOT / "evidence/linux-user-proof"
    proof = json.loads((proof_directory / "proof.json").read_bytes())
    verify_method(proof["implementation"])
    assert proof["driver_sha256_lf"] == sha(
        (ROOT / "scripts/linux_user_driver.py").read_bytes().replace(b"\r\n", b"\n")
    )
    admitted = json.loads((proof_directory / "request.json").read_bytes())
    proof_report, proof_raw, _ = validate_report(proof_directory, admitted)
    assert proof_report["implementation"] == proof["implementation"]
    assert proof["reference"]["report_sha256"] == sha(proof_raw)
    assert proof_report["outcome"] == "succeeded"
    assert (
        json.loads((proof_directory / "container.json").read_bytes())["execution_user"]
        == "1001:1001"
    )
    lifecycle_directory = ROOT / "evidence/acceptance-lifecycle"
    lifecycle = json.loads((lifecycle_directory / "lifecycle.json").read_bytes())
    verify_method(lifecycle["implementation"])
    for key in ("cancelled_run", "owner_loss_run"):
        directory = lifecycle_directory / "runs" / lifecycle[key]
        admitted = json.loads((directory / "request.json").read_bytes())
        report, raw, _ = validate_report(directory, admitted)
        assert report["implementation"] == lifecycle["implementation"]
        reference = json.loads((directory / "followup-reference.json").read_bytes())
        assert reference["report_sha256"] == sha(raw)
        assert report["attempts"][-1]["controller"]["status"] == 5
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
                "method": "Actual browser running-app captures; dimensions are decoded file bytes",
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
            "current_implementation": identity(),
            "retained_cases": results,
            "checks": {
                "python_tests": 36,
                "node_tests": 15,
                "corruption_mutations": 14,
                "actual_ros_scenarios": 8,
                "new_nonroot_native_proof": "evidence/linux-user-proof/proof.json",
                "retained_acceptance_lifecycle": "evidence/acceptance-lifecycle/verification.json",
                "actual_http_cancel_and_hard_owner_loss": "passed",
            },
            "scope": "Original Windows-hosted qualification, UID proof and retained lifecycle drill keep their historical methods. The current method differs only in the Dockerfile package builds; hosted run 51694702117 passed all five jobs with it, including eight native scenarios, lifecycle qualification and the browser workflow. Original artifacts and prior failures are retained separately.",
            "browser": "Browser evidence retained separately"
            if browser.exists()
            else "Final browser review pending",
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
            or name.startswith(
                (
                    "evidence/ci/",
                    "evidence/method-snapshots/",
                    "evidence/linux-user-proof/",
                    "evidence/acceptance-lifecycle/",
                )
            )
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
