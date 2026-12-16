"""Contrato de Action: filas originales intactas, altas separadas y traslados trazables."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tests.fixtures import business_records, parent, report, single
from variants_research.exports.actions import validate_plan
from variants_research.exports.audit import decide, review_case
from variants_research.exports.tables import BASE_COLUMNS, COLUMNS, read_table
from variants_research.exports.workflow import workflow
from variants_research.review import decision


class ActionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runs = self.root / "runs"
        self.runs.mkdir()
        self.path = self.root / "export.csv"

    def write(self, rows, columns=COLUMNS):
        with self.path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows([{k: row[k] for k in columns} for row in rows])

    def evidence(self, data, name="evidence"):
        folder = self.runs / name
        folder.mkdir(exist_ok=True)
        (folder / "informe.json").write_text(json.dumps(data), encoding="utf-8")

    def run_plan(self, **kwargs):
        result = workflow(self.path, self.runs, **kwargs)
        return result, business_records(Path(result["csv"]))

    def canonical_parent(self, slug="family", refs=("001", "002")):
        records = parent(slug, refs)
        for row in records[1:]:
            row["Option 1 Value"] = "Color-" + row["Part Numbers"]
        return records

    def test_missing_action_created_and_unknown_action_rejected(self):
        self.write([single()], BASE_COLUMNS)
        self.assertIn("Action", read_table(self.path).columns)
        _, rows = self.run_plan()
        self.assertEqual(rows[0]["Action"], "")
        self.write([single(Action="Remove")])
        with self.assertRaisesRegex(ValueError, "Action"):
            read_table(self.path)

    def test_existing_action_position_and_values_are_preserved(self):
        columns = ["Action", *BASE_COLUMNS]
        self.write([single(Action="No Change")], columns)
        _, rows = self.run_plan()
        self.assertEqual(list(rows[0]), columns)
        self.assertEqual(rows[0]["Action"], "No Change")

    def test_single_row_becomes_recreated_parent_and_core_moves_to_first_child(self):
        original = single()
        self.write([original])
        self.evidence(report())
        _, rows = self.run_plan()
        self.assertEqual(rows[0], {**original, "SKU": "", "Part Numbers": "", "Barcodes": "", "Action": "Re-Create"})
        self.assertEqual([r["Title"] for r in rows[1:]], ["Color-001", "Color-002"])
        self.assertEqual([r["Action"] for r in rows], ["Re-Create", "New Product", "New Product"])
        self.assertEqual(rows[1]["SKU"], original["SKU"] + "-V1")

    def test_unchanged_verified_family_is_no_change(self):
        original = self.canonical_parent()
        self.write(original)
        self.evidence(report())
        _, rows = self.run_plan()
        self.assertEqual(rows, [{**r, "Action": "No Change"} for r in original])

    def test_changed_child_is_updated_in_its_own_row_without_delete(self):
        original = parent(refs=("001", "002"))
        self.write(original)
        self.evidence(report(("001", "002", "003")))
        _, rows = self.run_plan()
        self.assertEqual([r["Action"] for r in rows], ["Re-Create"] + ["New Product"] * 3)
        for before, after in zip(original[1:], rows[1:3], strict=True):
            value = "Color-" + before["Part Numbers"]
            self.assertEqual(after, {**before, "Title": value, "Option 1 Value": value, "Action": "New Product"})

    def test_only_the_changed_child_is_updated(self):
        original = self.canonical_parent()
        original[1]["Option 1 Value"] = "Antes"
        self.write(original)
        self.evidence(report())
        _, rows = self.run_plan()
        self.assertEqual([r["Action"] for r in rows], ["Re-Create", "New Product", "No Change"])

    def test_hard_guard_rejects_update_that_touches_identifiers(self):
        self.write(parent())
        self.evidence(report())
        result, rows = self.run_plan()
        folder = Path(result["csv"]).parent / "datos"
        changes = json.loads((folder / "cambios.json").read_text(encoding="utf-8"))
        info = json.loads((folder / "inventario.json").read_text(encoding="utf-8"))
        rows[1]["SKU"] = "LOST"
        with self.assertRaisesRegex(ValueError, "original"):
            validate_plan(parent(), rows, changes, info)

    def test_rejecting_an_update_restores_the_original_rows(self):
        original = parent()
        self.write(original)
        self.evidence(report())
        case = review_case(self.path, self.runs, product_number=1)
        result = decide(self.path, self.runs, product_number=1, decision="rejected",
                        fingerprint=case["fingerprint"], note="No")
        self.assertEqual(business_records(Path(result["xlsx"])), original)

    def test_converted_single_with_specific_title_takes_the_official_family_name(self):
        for title, expected in (("Marca Pieza 001", "Marca - Modelo"), ("Pieza Color 001 grande", "Marca - Modelo"),
                                ("Pieza general", "Pieza general")):
            with self.subTest(title=title):
                self.write([{**single(), "Title": title}])
                self.evidence(report())
                _, rows = self.run_plan()
                self.assertEqual(rows[0]["Title"], expected)

    def test_new_variant_existing_parent_does_not_delete_existing_children(self):
        original = self.canonical_parent()
        self.write(original)
        self.evidence(report(("001", "002", "003")))
        _, rows = self.run_plan()
        self.assertEqual(rows[:3], [{**r, "Action": "No Change"} for r in original])
        self.assertEqual(rows[-1]["Action"], "New Product")
        self.assertEqual(rows[-1]["Part Numbers"], "003")

    def test_variant_moves_from_wrong_parent_and_donor_keeps_remaining_child(self):
        a, b = self.canonical_parent("a"), self.canonical_parent("b", ("003", "004"))
        self.write([*a, *b])
        self.evidence(report(("001", "002", "003")))
        result, rows = self.run_plan(slug="a")
        source_child = next(r for r in rows if r["Slug"] == "b" and r["Part Numbers"] == "003")
        self.assertEqual(source_child, {**b[1], "Action": "Delete"})
        self.assertEqual(next(r for r in rows if r["Slug"] == "b" and not r["Part Numbers"])["Action"], "Re-Create")
        self.assertEqual(next(r for r in rows if r["Slug"] == "b" and r["Part Numbers"] == "004")["Action"], "")
        new = next(r for r in rows if r["Slug"] == "a" and r["Part Numbers"] == "003")
        self.assertEqual((new["Action"], new["SKU"]), ("New Product", "APL000001-V3"))
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["review"], 1)

    def test_parent_without_remaining_children_is_deleted(self):
        a, b = self.canonical_parent("a"), self.canonical_parent("b", ("003",))
        self.write([*a, *b])
        self.evidence(report(("001", "002", "003")))
        _, rows = self.run_plan(slug="a")
        self.assertEqual([r for r in rows if r["Slug"] == "b"], [{**r, "Action": "Delete"} for r in b])

    def test_single_target_can_take_variant_from_incomplete_other_parent(self):
        target, donor = single("a"), self.canonical_parent("b", ("002", "004"))
        self.write([target, *donor])
        self.evidence(report())
        result, rows = self.run_plan(slug="a")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(next(r for r in rows if r["Slug"] == "a" and not r["Part Numbers"])["Action"], "Re-Create")
        self.assertEqual(next(r for r in rows if r["Slug"] == "b" and not r["Part Numbers"])["Action"], "Re-Create")

    def test_split_keeps_original_deletes_and_marks_recreated_parent(self):
        original = self.canonical_parent(refs=("001", "002", "003", "004"))
        self.write(original)
        self.evidence(report(("001", "002")), "a")
        self.evidence(report(("003", "004"), family="G", model="Otro"), "b")
        _, rows = self.run_plan()
        self.assertEqual(rows[0], {**original[0], "Action": "Re-Create"})
        deleted = [r for r in rows if r["Action"] == "Delete"]
        self.assertEqual(deleted, [{**r, "Action": "Delete"} for r in original[3:]])
        self.assertEqual(len([r for r in rows if r["Action"] == "New Product"]), 3)

    def test_verified_single_without_variants_is_no_change(self):
        self.write([single()])
        self.evidence({"status": "single", "evidence": {"brand": "Marca", "model": "Solo", "part": "001",
            "sources": [], "facts": [{"kind": "single", "id": "only", "model": "Solo", "statement": "Configuración única"}]},
            "decision": decision("single", "Configuración explícita", ["only"])})
        _, rows = self.run_plan()
        self.assertEqual(rows, [{**single(), "Action": "No Change"}])

    def test_first_product_cli_success_is_independent_of_rest_of_catalog(self):
        from variants_research import main
        self.write([single(), single("other", "009", "0009")])
        self.evidence(report())
        with patch("variants_research.main.ROOT", self.root), patch("builtins.print"), patch("variants_research.codex.Codex") as engine:
            status = main.main(["--input", str(self.path), "--investigate-export", "--product-number", "1"])
            self.assertEqual(status, 0)
            engine.assert_not_called()
        result, _ = self.run_plan(product_number=1)
        self.assertEqual(result["requested_slug"], "one")
        self.assertEqual(result["review"], 1)

    def test_excel_copy_roundtrips_and_original_bytes_are_intact(self):
        self.write([single()])
        original_bytes = self.path.read_bytes()
        self.evidence(report())
        result, rows = self.run_plan()
        self.assertEqual(business_records(Path(result["xlsx"])), rows)
        self.assertEqual(self.path.read_bytes(), original_bytes)
        self.assertEqual(next(r for r in rows if r["Action"] == "New Product" and r["SKU"])["Barcodes"], "000009")

    def test_retry_review_is_explicit_and_uses_selected_product(self):
        self.write([single()])
        with patch("variants_research.exports.workflow.trial", return_value={"status": "review", "reason": "Ensayo"}) as research:
            self.run_plan(slug="one", investigate=True, engine=Mock())
            self.run_plan(slug="one", investigate=True, engine=Mock())
            self.assertEqual(research.call_count, 1)
            self.run_plan(slug="one", investigate=True, retry=True, engine=Mock())
            self.assertEqual(research.call_count, 2)

    def test_refresh_revalidates_even_when_evidence_is_known(self):
        self.write([single()])
        self.evidence(report())
        with patch("variants_research.exports.workflow.trial", return_value={"status": "review", "reason": "Ensayo"}) as research:
            self.run_plan(slug="one", investigate=True, refresh=True, engine=Mock())
            self.assertTrue(research.call_args.kwargs["refresh"])

    def test_hard_guard_rejects_mutation_of_original_delete_row(self):
        original = single()
        changed = {**original, "Title": "Cambió", "Action": "Delete"}
        with self.assertRaisesRegex(ValueError, "original"):
            validate_plan([original], [changed], [{"source_index": 0}], {"groups": []})

    def test_hard_guard_rejects_delete_without_new_destination(self):
        original = single()
        with self.assertRaisesRegex(ValueError, "destino"):
            validate_plan([original], [{**original, "Action": "Delete"}], [{"source_index": 0}], {"groups": []})

    def test_hard_guard_rejects_recreate_on_single(self):
        original = single()
        info = {"groups": [{"kind": "single", "indexes": [0]}]}
        with self.assertRaisesRegex(ValueError, "parent"):
            validate_plan([original], [{**original, "Action": "Re-Create"}], [{"source_index": 0}], info)

    def test_official_single_detaches_child_and_deletes_empty_parent(self):
        original = self.canonical_parent(refs=("001",))
        self.write(original)
        self.evidence({"status": "single", "evidence": {"brand": "Marca", "model": "Solo", "part": "001",
            "sources": [], "facts": [{"kind": "single", "id": "only", "model": "Solo", "statement": "Configuración única"}]},
            "decision": decision("single", "Configuración explícita", ["only"])})
        _, rows = self.run_plan()
        self.assertEqual(rows[:2], [{**r, "Action": "Delete"} for r in original])
        self.assertEqual(rows[2]["Action"], "New Product")
        self.assertEqual(rows[2]["Brands"], "Marca")
        self.assertEqual(rows[2]["SKU"], original[1]["SKU"])
        self.assertEqual(rows[2]["Option 1 Name"], "")

    def test_selected_single_is_first_child_even_when_other_single_occurs_earlier(self):
        other = single("other", "002", "0002")
        target = single("target", "001", "APL000001")
        self.write([other, target])
        self.evidence(report())
        _, rows = self.run_plan(slug="target")
        self.assertEqual(rows[0], {**other, "Action": "Delete"})
        self.assertEqual(rows[1]["Action"], "Re-Create")
        self.assertEqual(rows[1]["Slug"], "target")
        self.assertEqual(rows[2]["Part Numbers"], "001")
        self.assertEqual(rows[3]["Part Numbers"], "002")

    def test_conversion_audit_guards_core_values_and_parent_fields(self):
        original = single()
        self.write([original])
        self.evidence(report())
        result, rows = self.run_plan()
        folder = Path(result["csv"]).parent / "datos"
        changes = json.loads((folder / "cambios.json").read_text(encoding="utf-8"))
        info = json.loads((folder / "inventario.json").read_text(encoding="utf-8"))
        self.assertEqual(changes[0]["role"], "converted_parent")
        self.assertEqual(changes[0]["before"], original)
        rows[1]["SKU"] = "LOST"
        with self.assertRaisesRegex(ValueError, "core"):
            validate_plan([original], rows, changes, info)
