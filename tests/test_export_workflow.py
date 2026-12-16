"""Reconstrucción sin red: cada dato y fila de origen conserva trazabilidad."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from tests.fixtures import business_records, parent, report, single
from variants_research.exports.evidence import evidence_reports
from variants_research.exports.inventory import inventory
from variants_research.exports.tables import read_table
from variants_research.exports.workflow import inspect_local, workflow


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runs = self.root / "runs"
        self.runs.mkdir()
        self.path = self.root / "export.csv"

    def write(self, rows, delimiter=",", columns=None):
        with self.path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns or list(rows[0]), delimiter=delimiter)
            writer.writeheader()
            writer.writerows(rows)
        return self.path

    def evidence(self, data, name="case"):
        folder = self.runs / name
        folder.mkdir(exist_ok=True)
        path = folder / "informe.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def result(self):
        return workflow(self.path, self.runs)

    def test_mixed_inventory_and_exact_text_roundtrip(self):
        rows = [single(), *parent(refs=("003", "004"))]
        rows[0]["Title"] = "NA, café\nTexto"
        self.write(rows, delimiter=";")
        before = self.path.read_bytes()
        info = inventory(read_table(self.path))
        self.assertEqual((info["rows"], info["products"], info["singles"], info["parents"], info["children"]), (4, 2, 1, 1, 2))
        result = self.result()
        self.assertEqual(business_records(Path(result["csv"])), rows)
        self.assertEqual(self.path.read_bytes(), before)
        folder = Path(result["csv"]).parent / "datos"
        self.assertEqual((folder / "original.csv").read_bytes(), before)
        self.assertEqual(len(json.loads((folder / "cambios.json").read_text(encoding="utf-8"))), 4)

    def test_single_converts_and_keeps_identifiers(self):
        self.write([single()])
        self.evidence(report())
        result = self.result()
        rows = business_records(Path(result["csv"]))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], {**single(), "SKU": "", "Part Numbers": "", "Barcodes": "", "Action": "Re-Create"})
        self.assertEqual(rows[0]["SKU"], "")
        self.assertEqual(rows[1]["Action"], "New Product")
        self.assertEqual(rows[1]["SKU"], "APL000001-V1")
        self.assertEqual(rows[1]["Barcodes"], "000009")
        self.assertEqual(rows[2]["SKU"], "APL000001-V2")
        self.assertFalse(result["import_ready"])
        self.assertEqual(result["operations"][0]["kind"], "convert")

    def test_parent_adds_and_corrects_only_evidenced_options(self):
        original = parent()
        self.write(original)
        self.evidence(report(("001", "002", "003")))
        result = self.result()
        rows = business_records(Path(result["csv"]))
        self.assertEqual(len(rows), 4)
        for old, new in zip(original[1:], rows[1:], strict=False):
            for key in ("SKU", "Barcodes", "Part Numbers"):
                self.assertEqual(old[key], new[key])
        self.assertEqual(rows[0]["Action"], "Re-Create")
        self.assertEqual([r["Option 1 Value"] for r in rows[1:]], ["Color-001", "Color-002", "Color-003"])
        self.assertEqual({r["Action"] for r in rows[1:]}, {"New Product"})
        folder = Path(result["csv"]).parent / "datos"
        changes = json.loads((folder / "cambios.json").read_text(encoding="utf-8"))
        self.assertEqual(changes[1]["before"]["Option 1 Value"], "Old-001")
        before = Path(result["csv"]).read_bytes()
        self.assertEqual(Path(self.result()["csv"]).read_bytes(), before)

    def test_split_parent_requires_evidence_for_every_existing_reference(self):
        original = parent(refs=("001", "002", "003", "004"))
        self.write(original)
        self.evidence(report(("001", "002")), "a")
        result = self.result()
        self.assertEqual(result["proposed"], 0)
        self.assertEqual(business_records(Path(result["csv"])), original)
        self.evidence(report(("003", "004"), model="Otro", family="G"), "b")
        result = self.result()
        rows = business_records(Path(result["csv"]))
        self.assertEqual(result["operations"][0]["kind"], "split")
        self.assertEqual(len(rows), 8)
        self.assertEqual(len({r["Slug"] for r in rows}), 2)
        self.assertEqual(rows[0], {**original[0], "Action": "Re-Create"})
        self.assertEqual({r["SKU"] for r in rows if r["SKU"]}, {r["SKU"] for r in original if r["SKU"]})
        self.assertEqual(len([r for r in rows if not r["Part Numbers"]]), 2)
        self.assertTrue(any(r["Title"] == "Otro" and r["Action"] == "New Product" for r in rows))
        self.assertEqual({r["Title"] for r in rows if r["Action"] == "Delete"},
                         {r["Title"] for r in original[3:]})

    def test_existing_singles_join_without_duplicating_or_losing_identifiers(self):
        original = [single("first"), single("second", "002", "0002")]
        self.write(original)
        self.evidence(report())
        result = self.result()
        rows = business_records(Path(result["csv"]))
        self.assertEqual(result["proposed"], 2)
        self.assertEqual(len(rows), 4)
        active = [r for r in rows if r["Action"] != "Delete"]
        self.assertEqual({r["Slug"] for r in active}, {"first"})
        self.assertEqual([r["SKU"] for r in active], ["", "APL000001-V1", "APL000001-V2"])
        self.assertEqual([r for r in rows if r["Action"] == "Delete"], [{**original[1], "Action": "Delete"}])
        self.assertEqual(rows[0]["Action"], "Re-Create")
        changes = json.loads((Path(result["csv"]).parent / "datos" / "cambios.json").read_text(encoding="utf-8"))
        self.assertEqual({c["source_index"] for c in changes if c["source_index"] is not None}, {0, 1})

    def test_unknown_columns_are_preserved_and_require_roles_for_transform(self):
        original = [single(Description="NA", Price="0")]
        self.write(original)
        self.evidence(report())
        result = self.result()
        self.assertEqual(business_records(Path(result["csv"])), original)
        fields = self.root / "fields.json"
        fields.write_text(json.dumps({"Description": "parent", "Price": "retail"}))
        result = workflow(self.path, self.runs, mapping=fields)
        rows = business_records(Path(result["csv"]))
        self.assertEqual(rows[0]["Description"], "NA")
        self.assertEqual(rows[1]["Price"], "0")
        self.assertEqual(rows[1]["Description"], "")

    def test_orphans_duplicates_and_cross_brand_reference(self):
        rows = [single(), single("two", "001", "0002"), single("three", "001", "0003")]
        rows[2]["Brands"] = "Otra"
        rows.append(single("", "004", "0004"))
        rows.append(single("five", "005", "APL000001"))
        info = inventory(pd.DataFrame(rows))
        self.assertFalse(info["groups"][0]["eligible"])
        self.assertTrue(info["groups"][2]["eligible"])
        self.assertFalse(info["groups"][3]["eligible"])
        self.assertFalse(info["groups"][4]["eligible"])

    def test_conflicting_reports_keep_original_parent_unchanged(self):
        original = parent()
        self.write(original)
        self.evidence(report(("001", "003"), family="F"), "a")
        self.evidence(report(("002", "003"), family="G"), "b")
        result = self.result()
        self.assertEqual(result["proposed"], 0)
        self.assertEqual(business_records(Path(result["csv"])), original)

    def test_new_reference_collision_rolls_back_both_proposals(self):
        original = [single(), single("second", "004", "0004")]
        self.write(original)
        self.evidence(report(("001", "002"), family="F"), "a")
        self.evidence(report(("004", "002"), family="G"), "b")
        result = self.result()
        self.assertEqual(result["proposed"], 0)
        self.assertEqual(business_records(Path(result["csv"])), original)

    def test_latest_review_supersedes_earlier_confirmation(self):
        self.evidence(report(), "a")
        self.evidence({"status": "review", "product": {"Brands": "Marca", "Part Numbers": "001"}}, "z")
        self.assertEqual(evidence_reports(self.runs), [])

    def test_research_skips_covered_references_and_completed_reviews(self):
        self.write(parent())
        engine = Mock()
        def obtain(path, brand, root, passed_engine, **kwargs):
            self.assertIs(passed_engine, engine)
            self.assertNotIn("export", kwargs)
            return {"status": "review", "reason": "Bloqueo ficticio"}
        with patch("variants_research.exports.workflow.trial", side_effect=obtain) as research:
            workflow(self.path, self.runs, slug="family", investigate=True, engine=engine)
            workflow(self.path, self.runs, slug="family", investigate=True, engine=engine)
            self.assertEqual(research.call_count, 2)
        self.evidence(report())
        with patch("variants_research.exports.workflow.trial") as research:
            workflow(self.path, self.runs, slug="family", investigate=True, engine=engine)
            research.assert_not_called()

    def test_interrupted_request_is_not_automatically_repeated(self):
        self.write([single()])
        with patch("variants_research.exports.workflow.trial", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                workflow(self.path, self.runs, slug="one", investigate=True, engine=Mock())
        with patch("variants_research.exports.workflow.trial") as research:
            workflow(self.path, self.runs, slug="one", investigate=True, engine=Mock())
            research.assert_not_called()

    def test_unclassified_business_fields_prevent_join(self):
        self.write([single("one", Description="A"), single("two", "002", "0002", Description="B")])
        self.evidence(report())
        fields = self.root / "fields.json"
        fields.write_text('{"Description":"parent"}')
        result = workflow(self.path, self.runs, mapping=fields)
        self.assertEqual(result["proposed"], 0)
        self.assertEqual(len(read_table(Path(result["csv"]))), 2)

    def test_source_and_rules_change_create_new_scope(self):
        self.write([single()])
        _, _, first = inspect_local(self.path, self.runs)
        with patch("variants_research.exports.workflow.load_rules", return_value={"version": "new"}):
            _, _, second = inspect_local(self.path, self.runs)
        self.assertNotEqual(first, second)
        self.write([single(ref="009")])
        _, _, third = inspect_local(self.path, self.runs)
        self.assertNotEqual(first, third)

    def test_join_is_also_rolled_back_when_new_reference_collides(self):
        original = [single(), single("two", "002", "0002"), single("four", "004", "0004")]
        self.write(original)
        self.evidence(report(("001", "002", "003"), family="F"), "a")
        self.evidence(report(("004", "003"), family="G"), "b")
        result = self.result()
        self.assertEqual(result["proposed"], 0)
        self.assertEqual(business_records(Path(result["csv"])), original)

    def test_duplicate_sku_within_parent_is_blocked(self):
        rows = parent()
        rows[2]["SKU"] = rows[1]["SKU"]
        self.assertFalse(inventory(pd.DataFrame(rows))["groups"][0]["eligible"])

    def test_inspection_cli_does_not_start_codex(self):
        from variants_research import main
        self.write([single()])
        with patch("variants_research.main.ROOT", self.root), patch("variants_research.main.Codex") as engine, patch("builtins.print"):
            self.assertEqual(main.main(["--input", str(self.path), "--inspect-export"]), 0)
            engine.assert_not_called()

    def test_research_only_trial_persists_without_exporting_a_family(self):
        from variants_research.research.trial import trial
        item = {"Brands": "Marca", "Part Numbers": "001", "SKU": "0001", "Title": "Test"}
        def research(reader, site, product, engine, result):
            result.update(report())
            return [["row"]]
        with patch("variants_research.research.trial.discover", return_value={"catalog": "https://demo.invalid/catalog"}), \
                patch("variants_research.research.trial.Browser"), patch("variants_research.research.trial.research", side_effect=research):
            result = trial(None, "Marca", self.runs, Mock(), item=item)
            self.assertEqual(result["status"], "confirmed")
            self.assertIsNone(result["csv"])
            self.assertTrue(list(self.runs.glob("evidence/*/informe.json")))


if __name__ == "__main__":
    unittest.main()
