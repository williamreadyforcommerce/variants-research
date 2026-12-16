"""Lotes sin red: límite, reanudación, parada por acceso y salvado al interrumpir."""
import unittest
from unittest.mock import patch

from tests import test_mixed_pilot
from variants_research.exports.batch import run_batch
from variants_research.exports.workflow import prepare
from variants_research.research.local import NeedsAI
from variants_research.storage import read_json


class BatchTests(unittest.TestCase):
    setUp = test_mixed_pilot.MixedPilotTests.setUp
    write = test_mixed_pilot.MixedPilotTests.write

    def test_limit_and_resume_skip_processed_products(self):
        response = {"status": "no_variants", "outcome": "no_variants", "page": "https://demo.invalid/item",
                    "reason": "La ficha oficial de la referencia no publica opciones."}
        with patch("variants_research.exports.workflow.trial", return_value=response) as trial:
            first = run_batch(self.path, self.runs, size=2)
            second = run_batch(self.path, self.runs, size=1)
        self.assertEqual(first["batch"]["slugs"], ["g0", "g1"])
        self.assertEqual(second["batch"]["slugs"], ["g2"])
        self.assertEqual(trial.call_count, 3)

    def test_three_access_failures_stop_the_block(self):
        error = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=error) as trial:
            result = run_batch(self.path, self.runs, size=None)
        self.assertEqual(trial.call_count, 3)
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
