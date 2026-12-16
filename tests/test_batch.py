"""Lotes sin red: límite, reanudación, parada por acceso y salvado al interrumpir."""
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import test_mixed_pilot
from variants_research.exports import batch
from variants_research.exports.batch import run_batch
from variants_research.exports.outcomes import load_attempts
from variants_research.exports.tables import read_table
from variants_research.exports.workflow import prepare, workflow
from variants_research.research.local import NOT_FOUND, LocalReviewer, NeedsAI
from variants_research.storage import read_json


class BatchTests(unittest.TestCase):
    setUp = test_mixed_pilot.MixedPilotTests.setUp
    write = test_mixed_pilot.MixedPilotTests.write
    found = {"status": "no_variants", "outcome": "no_variants", "page": "https://demo.invalid/item",
             "reason": "La ficha oficial de la referencia no publica opciones."}

    def test_limit_and_resume_skip_processed_products(self):
        with patch("variants_research.exports.workflow.trial", return_value=self.found) as trial:
            first = run_batch(self.path, self.runs, size=2)
            second = run_batch(self.path, self.runs, size=1)
        self.assertEqual(first["batch"]["slugs"], ["g0", "g1"])
        self.assertEqual(second["batch"]["slugs"], ["g2"])
        self.assertEqual(trial.call_count, 3)

    def test_four_access_failures_stop_the_block(self):
        error = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=error) as trial:
            result = run_batch(self.path, self.runs, size=None)
        self.assertEqual(trial.call_count, 4)
        self.assertEqual(result["batch"]["stop_reason"], "repeated_access_errors")

    def test_block_stops_immediately(self):
        error = NeedsAI("Visita detenida en https://demo.invalid/search (blocked).")
        with patch("variants_research.exports.workflow.trial", side_effect=error) as trial:
            result = run_batch(self.path, self.runs)
        self.assertEqual(trial.call_count, 1)
        self.assertEqual(result["batch"]["stop_reason"], "access_restriction")

    def test_interruption_is_saved(self):
        with patch("variants_research.exports.workflow.trial", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                run_batch(self.path, self.runs)
        folder = prepare(self.path, self.runs)[2]
        self.assertEqual(read_json(folder / "ultimo_lote.json")["stop_reason"], "interrupted")

    def test_access_failures_are_retried_after_the_pending_products(self):
        failure = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=[failure, self.found, failure]):
            run_batch(self.path, self.runs, size=3)
        with patch("variants_research.exports.workflow.trial", return_value=self.found):
            result = run_batch(self.path, self.runs, size=None)
        self.assertEqual(result["batch"]["slugs"], [f"g{i}" for i in range(3, 12)] + ["g0", "g2"])
        self.assertEqual(result["status_counts"], {"no_variants": 12})

    def test_a_persistent_failure_is_retried_once_per_run_and_goes_last(self):
        failure = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=[failure, failure, *[self.found] * 10, failure, self.found]):
            result = run_batch(self.path, self.runs, size=None)
        self.assertEqual(result["batch"]["slugs"][-2:], ["g0", "g1"])
        self.assertEqual(result["batch"]["stop_reason"], "no_unattempted_products")
        self.assertEqual(result["batch"]["access_errors"], 1)

    def test_interrupted_product_is_resumed_but_a_block_is_not(self):
        with patch("variants_research.exports.workflow.trial", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                run_batch(self.path, self.runs)
        blocked = NeedsAI("Visita detenida en https://demo.invalid/search (blocked).")
        with patch("variants_research.exports.workflow.trial", side_effect=blocked):
            run_batch(self.path, self.runs)
        with patch("variants_research.exports.workflow.trial", return_value=self.found):
            result = run_batch(self.path, self.runs, size=None)
        self.assertEqual(result["batch"]["slugs"][-1], "g0")
        self.assertNotIn("g1", result["batch"]["slugs"])

    def test_retry_replaces_the_access_error_with_the_new_answer(self):
        failure = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=failure):
            run_batch(self.path, self.runs, size=1)
        with patch("variants_research.exports.workflow.trial", side_effect=NeedsAI("Configuración incompleta.")):
            workflow(self.path, self.runs, slug="g0", investigate=True, retry=True, engine=LocalReviewer())
        folder = prepare(self.path, self.runs)[2]
        self.assertEqual(load_attempts(folder)["0"]["reason"], "Configuración incompleta.")

    def test_failed_revalidation_keeps_the_previous_result(self):
        missing = NeedsAI("No encontrado por part number o barcode", NOT_FOUND)
        failure = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=[self.found, missing]):
            run_batch(self.path, self.runs, size=2)
        with patch("variants_research.exports.workflow.trial", side_effect=failure):
            for slug in ("g0", "g1"):
                result = workflow(self.path, self.runs, slug=slug, investigate=True, refresh=True, engine=LocalReviewer())
                self.assertIn("Visita detenida", result["needs_ai"][0]["reason"])
        self.assertEqual(result["status_counts"], {"no_variants": 1, "not_found": 1, "pending": 10})

    def test_assistance_is_requested_in_groups_not_per_product(self):
        with patch("variants_research.exports.workflow.trial", return_value=self.found), \
                patch("variants_research.exports.batch.enqueue", return_value={}) as enqueue, \
                patch("variants_research.exports.workflow.enqueue") as per_product:
            run_batch(self.path, self.runs, size=3, assist=True)
            per_product.assert_not_called()
            self.assertEqual([call.kwargs.get("minimum", 1) for call in enqueue.call_args_list], [20, 20, 20, 1])
            enqueue.reset_mock()
            run_batch(self.path, self.runs, size=1)
            enqueue.assert_not_called()

    def test_researched_without_an_answer_goes_to_review_and_is_explained(self):
        reason = "La familia oficial tiene 4 opciones (Size, Colour, Cut Outs, Variant); el catálogo admite 3."
        with patch("variants_research.exports.workflow.trial", side_effect=NeedsAI(reason)):
            result = run_batch(self.path, self.runs, size=1)
        self.assertEqual(result["status_counts"], {"needs_review": 1, "pending": 11})
        review = read_table(Path(result["deliveries"]["review"]["path"]))
        self.assertEqual(review.iloc[0]["Slug"], "g0")
        self.assertIn("4 opciones", review.iloc[0]["Status Detail"])


class RemainingTimeTests(unittest.TestCase):
    def test_estimate_follows_the_real_pace(self):
        self.assertEqual(batch.remaining_time(4, 120, 122), "≈ 1 h 5 min")
        self.assertEqual(batch.remaining_time(4, 120, 20), "≈ 10 min")
        self.assertEqual(batch.remaining_time(10, 100, 2), "≈ 1 min")

    def test_no_estimate_without_enough_products_or_work_left(self):
        self.assertEqual(batch.remaining_time(2, 60, 100), "")
        self.assertEqual(batch.remaining_time(10, 300, 0), "")

    def test_a_family_that_solves_several_products_speeds_up_the_estimate(self):
        with patch.object(batch, "_unattempted", return_value=[1] * 60), patch.object(batch, "failed_groups", return_value=[]), \
                patch.object(batch.time, "monotonic", return_value=1200):
            self.assertEqual(batch._estimate({}, None, ["a"] * 20, 0, 100, None), "≈ 30 min")
            self.assertEqual(batch._estimate({}, None, ["a"] * 20, 0, 100, 25), "≈ 5 min")
