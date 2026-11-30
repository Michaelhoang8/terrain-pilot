"""Historical evidence must resolve exact retained source, never current labels."""

import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from pilot.contract import identity
from pilot.engine import Engine
from scripts import verify_reference


class MethodReceipts(unittest.TestCase):
    def test_retained_review_keeps_old_identity_and_new_admission_uses_current(self):
        with tempfile.TemporaryDirectory() as temporary:
            engine = Engine(temporary, start=False)
            try:
                retained = [row for row in engine.listing() if row["retained"]]
                self.assertEqual(len(retained), 8)
                for item in retained:
                    report = engine.detail(item["id"])["report"]
                    self.assertNotEqual(report["implementation"], identity())
                    self.assertTrue(
                        verify_reference.verify_method(
                            report["implementation"]
                        ).startswith("evidence/method-snapshots/")
                    )
                row, _ = engine.submit(
                    "current-identity",
                    {
                        "scenario": "nominal",
                        "planner": "AStar",
                        "start": [-1.5, -1.5],
                        "goal": [1.5, 1.5],
                    },
                )
                admitted = json.loads(engine.store.get(row["id"])["payload"])
                self.assertEqual(admitted["implementation"], identity())
            finally:
                engine.close()

    def test_current_and_historical_sources_are_distinguished(self):
        self.assertEqual(verify_reference.verify_method(identity()), ".")
        report = json.loads(
            (
                verify_reference.ROOT / "studies/qualified/nominal-astar/report.json"
            ).read_bytes()
        )
        method = report["implementation"]
        self.assertEqual(
            verify_reference.verify_method(method),
            "evidence/method-snapshots/" + method["sha256"],
        )

    def test_rehashed_receipt_cannot_hide_missing_or_modified_historical_source(self):
        root = verify_reference.ROOT
        method = json.loads(
            (root / "studies/qualified/nominal-astar/report.json").read_bytes()
        )["implementation"]
        relative = Path("evidence/method-snapshots") / method["sha256"]
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary)
            for name in method["files"]:
                destination = local / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / name, destination)
            shutil.copytree(root / relative, local / relative)
            with patch.object(verify_reference, "ROOT", local):
                self.assertEqual(
                    verify_reference.verify_method(method), relative.as_posix()
                )
                changed = local / relative / "scripts/run_case.py"
                original = changed.read_bytes()
                changed.write_bytes(original + b"\n# unrecorded change\n")
                with self.assertRaises(AssertionError):
                    verify_reference.verify_method(method)
                changed.write_bytes(original)
                snapshot = local / relative / "snapshot.json"
                altered = json.loads(snapshot.read_bytes())
                altered["method"]["sha256"] = "0" * 64
                snapshot.write_text(json.dumps(altered), encoding="utf-8")
                with self.assertRaises(AssertionError):
                    verify_reference.verify_method(method)
                unknown = copy.deepcopy(method)
                unknown["files"]["scripts/run_case.py"] = "0" * 64
                encoded = json.dumps(
                    unknown["files"], sort_keys=True, separators=(",", ":")
                ).encode()
                unknown["sha256"] = verify_reference.sha(encoded)
                with self.assertRaises(FileNotFoundError):
                    verify_reference.verify_method(unknown)
