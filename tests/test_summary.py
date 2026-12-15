"""Reporte final: lenguaje llano y cifras que salen de los archivos guardados."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tests import test_mixed_pilot
from tests.fixtures import parent, report, single
from variants_research import main
from variants_research.exports.pilot import prepare_pilot, run_pilot
from variants_research.exports.summary import explain, summary_lines
from variants_research.research.local import LocalReviewer, NeedsAI


class SummaryTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write
    setUp = test_mixed_pilot.MixedPilotTests.setUp

    def evidence(self, data):
        folder = self.runs / "evidence" / "caso"
        folder.mkdir(parents=True)
        (folder / "informe.json").write_text(json.dumps(data), encoding="utf-8")

    def run_sample(self, reason="Sin combinaciones estructuradas verificables."):
        sample = prepare_pilot(self.path, self.runs, size=10)
        with patch("variants_research.exports.workflow.trial", side_effect=NeedsAI(reason)):
            return "\n".join(summary_lines(run_pilot(self.path, self.runs, sample["manifest"], engine=LocalReviewer())))

    def test_counts_groups_and_explains_each_unsolved_product(self):
        self.evidence(report(("000", "001", "nueva"), family="F"))
        text = self.run_sample()
        self.assertIn("no usó cuota de Codex", text)
        self.assertIn("2 con variantes demostradas", text)
        self.assertIn("8 por revisar", text)
        self.assertIn("3 variantes por Color · 1 nueva · reúne 2 productos en uno", text)
        self.assertIn("2 productos actuales quedarían en 1", text)
        self.assertIn("2 ya las tienes y 1 son nuevas (1 sin SKU asignado)", text)
        self.assertNotIn("Título nuevo", text)
        self.assertIn("necesitan una decisión tuya", text)
        self.assertNotIn("intente resolver", text)
        self.assertNotIn("needs_review", text)

    def test_codex_is_suggested_only_when_it_can_help(self):
        text = self.run_sample("Las fichas separadas por modelo requieren interpretación")
        self.assertIn("Pulsa 2 para que Codex intente resolver 10", text)
        self.assertEqual(explain("motivo desconocido"), ("motivo desconocido", False))

    def test_existing_variants_rewritten_are_reported(self):
        self.rows = [*parent(), *(single(f"g{i}", f"9{i:02d}", f"x{i}") for i in range(9))]
        self.write()
        refs = [row["Part Numbers"] for row in parent() if row["Part Numbers"]]
        self.evidence(report(tuple(refs), family="F"))
        self.assertIn(f"{len(refs)} variantes que ya tenías", self.run_sample())

    def test_cli_is_readable_by_default_and_json_on_request(self):
        args = ["--input", str(self.path), "--reconcile-export"]
        with patch("variants_research.main.ROOT", self.root):
            for extra, check in (([], lambda text: self.assertIn("RESUMEN", text)),
                                 (["--json"], lambda text: self.assertEqual(json.loads(text)["source_products"], 12))):
                output = io.StringIO()
                with redirect_stdout(output):
                    main.main([*args, *extra])
                check(output.getvalue())


if __name__ == "__main__":
    unittest.main()
