"""Status propio, revisiones vigentes y rechazo indivisible de traslados sin red."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.fixtures import business_records, report, single
from variants_research.exports.audit import decide, review_case
from variants_research.exports.tables import COLUMNS, read_table
from variants_research.exports.workflow import workflow


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runs = self.root / "runs"
        self.runs.mkdir()
        self.path = self.root / "export.csv"

    def write(self, rows, columns=None):
        with self.path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns or COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    def evidence(self, data=None):
        folder = self.runs / "known"
        folder.mkdir(exist_ok=True)
        path = folder / "informe.json"
        path.write_text(json.dumps(data or report()), encoding="utf-8")
        return path

    def test_received_status_and_action_do_not_validate_an_export(self):
        self.write([{**single(Action="No Change"), "Status": "validated"}], [*COLUMNS, "Status"])
        result = workflow(self.path, self.runs)
        self.assertEqual(result["status_counts"], {"pending": 1})
        self.assertEqual(read_table(Path(result["csv"])).iloc[0]["Status"], "pending")
        self.assertEqual(read_table(Path(result["csv"])).iloc[0]["Action"], "No Change")

    def test_confirmed_evidence_is_researched_but_not_automatically_validated(self):
        self.write([single()])
        self.evidence()
        result = workflow(self.path, self.runs)
        self.assertEqual(result["status_counts"], {"researched": 1})
        self.assertEqual(set(read_table(Path(result["csv"]))["Status"]), {"researched"})

    def test_explicit_validation_is_persisted_with_actor_and_exact_fingerprint(self):
        self.write([single()])
        self.evidence()
        original = self.path.read_bytes()
        case = review_case(self.path, self.runs, product_number=1)
        result = decide(self.path, self.runs, product_number=1, decision="validated", fingerprint=case["fingerprint"], reviewer="Tester")
        self.assertEqual(result["status_counts"], {"validated": 1})
        ledger = json.loads((Path(case["folder"]) / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["products"]["one"]["Status"], "validated")
        reviews = json.loads((Path(case["folder"]) / "reviews.json").read_text(encoding="utf-8"))
        self.assertEqual(reviews["history"][0]["reviewer"], "Tester")
        self.assertEqual(reviews["history"][0]["fingerprint"], case["fingerprint"])
        self.assertEqual(workflow(self.path, self.runs)["status_counts"], {"validated": 1})
        self.assertEqual(self.path.read_bytes(), original)

    def test_missing_evidence_cannot_be_validated(self):
        self.write([single()])
        case = review_case(self.path, self.runs, product_number=1)
        with self.assertRaisesRegex(ValueError, "evidencia completa"):
            decide(self.path, self.runs, product_number=1, decision="validated", fingerprint=case["fingerprint"])

    def test_reject_restores_original_rows_and_removes_new_actions(self):
        original = [single()]
        self.write(original)
        self.evidence()
        case = review_case(self.path, self.runs, product_number=1)
        result = decide(self.path, self.runs, product_number=1, decision="rejected", fingerprint=case["fingerprint"], note="Familia incorrecta")
        self.assertEqual(result["status_counts"], {"rejected": 1})
        self.assertEqual(business_records(Path(result["xlsx"])), original)
        self.assertEqual(set(read_table(Path(result["xlsx"]))["Status"]), {"rejected"})

    def test_reject_transfer_restores_both_donor_and_destination_as_one_case(self):
        original = [single("one"), single("two", "002", "0002")]
        self.write(original)
        self.evidence()
        case = review_case(self.path, self.runs, product_number=1)
        self.assertEqual(set(case["slugs"]), {"one", "two"})
        result = decide(self.path, self.runs, product_number=1, decision="rejected", fingerprint=case["fingerprint"], note="Revisar traslado")
        self.assertEqual(result["status_counts"], {"rejected": 2})
        self.assertEqual(business_records(Path(result["xlsx"])), original)

    def test_changed_evidence_invalidates_review_and_old_fingerprint(self):
        self.write([single()])
        self.evidence()
        case = review_case(self.path, self.runs, product_number=1)
        decide(self.path, self.runs, product_number=1, decision="validated", fingerprint=case["fingerprint"])
        new = report()
        for fact in new["evidence"]["facts"]:
            fact["options"][0][1] = "Changed-" + fact["ref"]
        self.evidence(new)
        result = workflow(self.path, self.runs)
        self.assertEqual(result["status_counts"], {"researched": 1})
        with self.assertRaisesRegex(ValueError, "cambió"):
            decide(self.path, self.runs, product_number=1, decision="validated", fingerprint=case["fingerprint"])

    def test_reopening_rejected_case_restores_candidate_without_validating_it(self):
        self.write([single()])
        self.evidence()
        case = review_case(self.path, self.runs, product_number=1)
        decide(self.path, self.runs, product_number=1, decision="rejected", fingerprint=case["fingerprint"], note="Comprobar")
        result = decide(self.path, self.runs, product_number=1, decision="pending", fingerprint=case["fingerprint"])
        self.assertEqual(result["status_counts"], {"researched": 1})
        self.assertEqual(read_table(Path(result["xlsx"])).iloc[0]["Action"], "Re-Create")

    def test_review_does_not_expand_existing_selected_scope(self):
        self.write([single(), single("other", "009", "0009")])
        self.evidence()
        extra = self.runs / "extra"
        extra.mkdir()
        (extra / "informe.json").write_text(json.dumps(report(("009", "010"), family="Other")), encoding="utf-8")
        result = workflow(self.path, self.runs, product_number=1)
        review_case(self.path, self.runs, product_number=1)
        plan = json.loads((Path(result["csv"]).parent / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["requested_slug"], "one")
        other = read_table(Path(plan["csv"]))
        self.assertEqual(other[other["Slug"] == "other"].iloc[0]["Action"], "")

    def test_rejection_requires_reason(self):
        self.write([single()])
        self.evidence()
        case = review_case(self.path, self.runs, product_number=1)
        with self.assertRaisesRegex(ValueError, "motivo"):
            decide(self.path, self.runs, product_number=1, decision="rejected", fingerprint=case["fingerprint"])

    def test_guided_portal_review_records_only_explicit_local_choice(self):
        from variants_research.portal.app import Portal
        self.write([single()])
        self.evidence()
        portal = Portal(self.root, offline=True)
        with patch("builtins.input", side_effect=["1", "v", ""]), patch("builtins.print"), patch("variants_research.exports.workflow.Codex") as engine:
            portal.review_results(self.path)
            engine.assert_not_called()
        self.assertEqual(review_case(self.path, self.runs)["counts"], {"validated": 1})

    def test_cli_requires_fingerprint_and_review_selection(self):
        from variants_research import main
        self.write([single()])
        self.evidence()
        with patch("variants_research.main.ROOT", self.root), patch("builtins.print"), patch("variants_research.exports.workflow.Codex") as engine:
            result = main.main(["--input", str(self.path), "--review-export", "--product-number", "1", "--decision", "validate"])
            self.assertEqual(result, 2)
            engine.assert_not_called()

    def test_metrics_and_research_status_survive_interruption(self):
        from variants_research.telemetry import latest
        self.write([single()])
        with patch("variants_research.exports.workflow.trial", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                workflow(self.path, self.runs, product_number=1, investigate=True, engine=object())
        runs = latest(self.runs, file=self.path)
        self.assertEqual(runs[0]["state"], "interrupted")
        self.assertEqual(review_case(self.path, self.runs)["counts"], {"needs_review": 1})

    def test_removed_evidence_cannot_keep_a_previous_validation(self):
        self.write([single()])
        proof = self.evidence()
        case = review_case(self.path, self.runs, product_number=1)
        decide(self.path, self.runs, product_number=1, decision="validated", fingerprint=case["fingerprint"])
        proof.unlink()
        refreshed = review_case(self.path, self.runs, product_number=1)
        self.assertNotEqual(refreshed["Status"], "validated")
        self.assertFalse(refreshed["can_validate"])
