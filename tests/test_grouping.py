"""Variantes del archivo sin opciones en la web: la IA opina si el grupo es correcto y Python lo aplica."""
import json
import unittest
from unittest.mock import Mock, patch

from tests import test_mixed_pilot, test_outcomes
from tests.fixtures import parent, single
from variants_research.codex import CodexUnavailable
from variants_research.exports.audit import clarify_export, decide, review_case
from variants_research.exports.summary import summary_lines
from variants_research.exports.workflow import workflow
from variants_research.portal.shortcuts import describe, shortcuts
from variants_research.portal.state import snapshot
from variants_research.research.local import NOT_FOUND


class GroupingTests(unittest.TestCase):
    setUp = test_outcomes.ProductOutcomeTests.setUp
    write = test_mixed_pilot.MixedPilotTests.write
    trial = test_outcomes.ProductOutcomeTests.trial
    run_sample = test_outcomes.ProductOutcomeTests.run_sample
    lines = test_outcomes.ProductOutcomeTests.lines

    def sample(self, refs=("100", "101", "102"), outcomes=None):
        self.rows = [*parent("p", refs), *(single(f"g{i}", f"{i:03d}", f"sku{i}") for i in range(11))]
        test_mixed_pilot.MixedPilotTests.write(self)
        return self.run_sample(outcomes)

    def engine(self, **verdicts):
        """Responde con el veredicto de cada referencia; por defecto, variante correcta."""
        def request(prompt, _schema):
            groups = json.loads(prompt.split("\nDATOS\n")[1])
            return {"groups": [{"id": g["id"], "reason": "Motivo de prueba", "variants": [
                {"ref": v["ref"], "verdict": verdicts.get("r" + v["ref"], "variant")} for v in g["variants"]]}
                for g in groups]}
        return Mock(request=Mock(side_effect=request))

    def review(self, **verdicts):
        return clarify_export(self.path, self.runs, engine=self.engine(**verdicts))

    def test_variants_without_options_wait_for_the_ai(self):
        result = self.sample()
        self.assertEqual(result["grouping"]["pending"], 1)
        row = self.lines(result, "p")[0]
        self.assertEqual((row["Status"], row["Action"]), ("needs_review", ""))
        self.assertIn("la IA", row["Status Detail"])
        self.assertIn("si 1 producto está bien agrupado", "\n".join(summary_lines(result)))
        option = {o.key: o for o in shortcuts(*snapshot(self.root))}["2"]
        self.assertEqual(option.actions[0]["kind"], "clarify_options")
        self.assertIn("agrupación de 1 producto", describe(option))

    def test_a_single_is_never_sent_to_the_ai(self):
        self.sample()
        engine = self.engine()
        clarify_export(self.path, self.runs, engine=engine)
        groups = json.loads(engine.request.call_args.args[0].split("\nDATOS\n")[1])
        self.assertEqual([g["product"] for g in groups], ["General"])
        self.assertEqual(groups[0]["variants"][0]["options"], {"Color": "Old-100"})

    def test_a_parent_with_one_variant_is_also_reviewed(self):
        self.assertEqual(self.sample(("100",))["grouping"]["pending"], 1)

    def test_correct_group_stays_without_changes_and_can_be_approved(self):
        self.sample()
        result = self.review()
        rows = self.lines(result, "p")
        self.assertEqual({(r["Action"], r["Status"]) for r in rows}, {("No Change", "researched")})
        self.assertIn("Motivo de prueba", rows[0]["Status Detail"])
        self.assertIn("AGRUPACIÓN REVISADA POR LA IA", "\n".join(summary_lines(result)))
        case = review_case(self.path, self.runs, slug="p")
        self.assertTrue(case["can_validate"])
        decide(self.path, self.runs, slug="p", decision="validated", fingerprint=case["fingerprint"])
        self.assertEqual(self.lines(workflow(self.path, self.runs), "p")[0]["Status"], "validated")

    def test_reviewed_group_is_shown_even_if_the_last_run_was_another(self):
        self.sample()
        workflow(self.path, self.runs, slug="g0")
        self.assertIn("AGRUPACIÓN REVISADA POR LA IA", "\n".join(summary_lines(self.review())))

    def test_wrong_variant_becomes_a_single_and_keeps_its_data(self):
        self.sample()
        result = self.review(r102="single")
        root, first, second, moved = self.lines(result, "p")
        self.assertEqual([r["Action"] for r in (root, first, second, moved)],
                         ["Re-Create", "No Change", "No Change", "Delete"])
        table = [r for r in self.lines_by_ref(result, "102") if r["Action"] == "New Product"]
        self.assertEqual(len(table), 1)
        new = table[0]
        self.assertEqual((new["SKU"], new["Barcodes"], new["Brands"]), ("SKU-102", "000102", "Marca"))
        self.assertEqual((new["Option 1 Name"], new["Option 1 Value"]), ("", ""))
        self.assertTrue(new["Slug"].startswith("p--vr-"))
        self.assertTrue(new["Title"].startswith("Marca - "))
        self.assertEqual({r["Status"] for r in (root, first, second, moved, new)}, {"researched"})

    def lines_by_ref(self, result, ref):
        from variants_research.exports.tables import read_table
        table = read_table(result["csv"])
        return table[table["Part Numbers"] == ref].to_dict("records")

    def test_fully_wrong_group_removes_the_empty_parent(self):
        self.sample()
        result = self.review(r100="single", r101="single", r102="single")
        self.assertEqual([r["Action"] for r in self.lines(result, "p")], ["Delete"] * 4)
        self.assertEqual(result["action_counts"]["New Product"], 3)

    def test_unsafe_answers_change_nothing(self):
        # Duda, una sola hija restante o mover algo que la web no encontró.
        for outcomes, verdicts in (({}, {"r100": "unclear"}), ({}, {"r100": "single", "r101": "single"}),
                                   ({"102": NOT_FOUND}, {"r102": "single"})):
            with self.subTest(verdicts=verdicts):
                GroupingTests.setUp(self)
                self.sample(outcomes=outcomes)
                result = self.review(**verdicts)
                self.assertEqual({(r["Action"], r["Status"]) for r in self.lines(result, "p")}, {("", "needs_review")})
                self.assertEqual(result["grouping"]["pending"], 0)

    def test_malformed_or_missing_reply_stays_pending(self):
        self.sample()
        for reply in (None, {"groups": []}, {"groups": [{"id": "1", "reason": "x", "variants": []}]}):
            engine = Mock(request=Mock(return_value=reply))
            self.assertEqual(clarify_export(self.path, self.runs, engine=engine)["grouping"]["pending"], 1)
        with self.assertRaises(CodexUnavailable):
            clarify_export(self.path, self.runs, engine=Mock(request=Mock(side_effect=CodexUnavailable("cuota"))))

    def test_answer_is_kept_until_the_facts_change(self):
        self.sample()
        self.review()
        engine = self.engine()
        clarify_export(self.path, self.runs, engine=engine)
        engine.request.assert_not_called()
        with self.trial({"102": NOT_FOUND}), patch("variants_research.exports.workflow.Codex"):
            from variants_research.research.local import LocalReviewer
            result = workflow(self.path, self.runs, slug="p", investigate=True, refresh=True, engine=LocalReviewer())
        self.assertEqual(result["grouping"]["pending"], 1)

    def test_group_with_some_missing_references_asks_about_the_found_ones(self):
        result = self.sample(outcomes={"102": NOT_FOUND})
        self.assertEqual(result["grouping"]["pending"], 1)
        rows = self.lines(self.review(), "p")
        self.assertEqual({r["Action"] for r in rows}, {"No Change"})
        self.assertIn("102", rows[0]["Status Detail"])

    def test_group_without_any_official_page_is_unchanged_and_not_asked(self):
        result = self.sample(outcomes=dict.fromkeys(("100", "101", "102"), NOT_FOUND))
        self.assertEqual(result["grouping"]["pending"], 0)
        self.assertEqual({(r["Action"], r["Status"]) for r in self.lines(result, "p")}, {("No Change", "not_found")})


if __name__ == "__main__":
    unittest.main()
