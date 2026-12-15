"""Muestra fija, validación de alcance y reanudación del piloto sin consultas externas."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.fixtures import business_records, parent, report, single
from variants_research.exports.pilot import load_pilot, prepare_pilot, run_pilot
from variants_research.exports.tables import COLUMNS


class MixedPilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runs = self.root / "runs"
        self.runs.mkdir()
        self.path = self.root / "export.csv"
        self.rows = [single(f"g{i}", f"{i:03d}", f"sku{i}") for i in range(12)]
        self.write()

    def write(self):
        with self.path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(self.rows)

    def evidence(self):
        for i in range(12):
            folder = self.runs / f"case{i}"
            folder.mkdir()
            (folder / "informe.json").write_text(json.dumps(report((f"{i:03d}", f"new{i}"), family=f"F{i}")), encoding="utf-8")

    def test_prepare_is_local_stable_and_includes_both_product_kinds(self):
        self.rows += parent("p", ("100", "101"))
        self.write()
        with patch("variants_research.exports.workflow.Codex") as engine:
            first = prepare_pilot(self.path, self.runs)
            second = prepare_pilot(self.path, self.runs)
            engine.assert_not_called()
        self.assertEqual(first, second)
        self.assertEqual(first["size"], 12)
        self.assertIn("parent", first["kinds"])
        self.assertIn("single", first["kinds"])
        self.assertEqual(first["eligibility"], "declared_unoptimized")
        self.assertFalse(first["import_ready"])

    def test_invalid_size_and_duplicate_selection_are_rejected(self):
        for size in (1, 9, 21, True):
            with self.subTest(size=size), self.assertRaises(ValueError):
                prepare_pilot(self.path, self.runs, size=size)
        with self.assertRaises(ValueError):
            prepare_pilot(self.path, self.runs, size=10, slugs=["g0"] * 10)

    def test_changed_input_or_modified_selection_cannot_reuse_manifest(self):
        sample = prepare_pilot(self.path, self.runs, size=10)
        manifest = Path(sample["manifest"])
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["slugs"][0] = "g11"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_pilot(self.path, self.runs, manifest)
        self.rows[0]["Title"] = "Changed"
        self.write()
        with self.assertRaises(ValueError):
            load_pilot(self.path, self.runs, manifest)

    def test_fixed_pilot_combines_only_selected_products_and_resumes(self):
        self.evidence()
        sample = prepare_pilot(self.path, self.runs, size=10)
        with patch("variants_research.exports.workflow.Codex") as engine:
            result = run_pilot(self.path, self.runs, sample["manifest"])
            engine.assert_not_called()
        rows = business_records(Path(result["csv"]))
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["pilot"]["processed"], 10)
        self.assertEqual(result["requested_slugs"], sample["slugs"])
        self.assertEqual([r for r in rows if r["Slug"] in {"g10", "g11"}], self.rows[10:])
        before = Path(result["csv"]).read_bytes()
        with patch("variants_research.exports.pilot.workflow") as research:
            resumed = run_pilot(self.path, self.runs, sample["manifest"])
            research.assert_not_called()
        self.assertEqual(Path(resumed["csv"]).read_bytes(), before)

    def test_interrupt_preserves_selection_and_does_not_restart_completed_product(self):
        self.evidence()
        sample = prepare_pilot(self.path, self.runs, size=10)
        with patch("variants_research.exports.pilot.workflow", side_effect=[{"status": "completed"}, KeyboardInterrupt]):
            with self.assertRaises(KeyboardInterrupt):
                run_pilot(self.path, self.runs, sample["manifest"])
        with patch("variants_research.exports.pilot.workflow", return_value={"status": "completed"}) as research:
            result = run_pilot(self.path, self.runs, sample["manifest"])
        called = [call.kwargs["slug"] for call in research.call_args_list]
        self.assertNotIn(sample["slugs"][0], called)
        self.assertEqual(len(called), 9)
        self.assertEqual(result["pilot"]["processed"], 10)

    def test_cli_preparation_does_not_start_codex(self):
        from variants_research import main
        with patch("variants_research.main.ROOT", self.root), patch("builtins.print"), patch("variants_research.exports.workflow.Codex") as engine:
            self.assertEqual(main.main(["--input", str(self.path), "--prepare-mixed-pilot", "--pilot-size", "10"]), 0)
            engine.assert_not_called()

    def test_portal_can_prepare_and_select_fixed_pilot_but_offline_cannot_run_it(self):
        from variants_research.portal.app import Portal
        from variants_research.portal.commands import command
        from variants_research.portal.state import snapshot
        files = self.root / "files"
        files.mkdir()
        self.path = self.path.replace(files / "export.csv")
        _, actions = snapshot(self.root)
        prepare_action = actions["prepare_pilot:1"]
        self.assertIn("--prepare-mixed-pilot", command(prepare_action, self.root))
        self.assertIn("--pilot-size=12", command(prepare_action, self.root))
        prepare_pilot(self.path, self.runs)
        _, actions = snapshot(self.root)
        action = actions["run_pilot:1:1"]
        self.assertIn("--run-mixed-pilot", command(action, self.root))
        self.assertIn("--pilot-manifest", command(action, self.root))
        with self.assertRaisesRegex(ValueError, "modo local"):
            Portal(self.root, offline=True).execute(action)
