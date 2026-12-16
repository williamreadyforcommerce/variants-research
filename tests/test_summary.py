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
from variants_research.exports.summary import detail_lines, explain, summary_lines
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
            plan = run_pilot(self.path, self.runs, sample["manifest"], engine=LocalReviewer())
        return "\n".join(summary_lines(plan)), "\n".join(detail_lines(plan))

    def test_counts_groups_and_explains_each_unsolved_product(self):
        self.evidence(report(("000", "001", "nueva"), family="F"))
        summary, text = self.run_sample()
        self.assertRegex(summary, r"Con variantes +2\n")
        self.assertRegex(summary, r"Por revisar +8\n")
        self.assertIn("10 productos en", summary)
        self.assertIn("3 variantes por Color · 1 nueva · reúne 2 productos en uno", text)
        self.assertIn("2 productos actuales quedarían en 1", text)
        self.assertIn("2 ya las tienes y 1 son nuevas", text)
        self.assertNotIn("Título nuevo", text)
        self.assertIn("Decide sobre 8 por revisar", summary)
        self.assertNotIn("needs_review", summary + text)
        self.assertLessEqual(len(summary.splitlines()), 22)

    def test_unknown_reason_is_shown_as_is(self):
        self.assertEqual(explain("motivo desconocido"), ("motivo desconocido", False))

    def test_existing_variants_rewritten_are_reported(self):
        self.rows = [*parent(), *(single(f"g{i}", f"9{i:02d}", f"x{i}") for i in range(9))]
        self.write()
        refs = [row["Part Numbers"] for row in parent() if row["Part Numbers"]]
        self.evidence(report(tuple(refs), family="F"))
        self.assertIn(f"{len(refs)} variantes que ya tenías", self.run_sample()[1])

    def test_cli_is_readable_by_default_and_json_on_request(self):
        args = ["--input", str(self.path), "--reconcile-export"]
        with patch("variants_research.main.ROOT", self.root):
            for extra, check in (([], lambda text: self.assertIn("RESULTADO", text)),
                                 (["--json"], lambda text: self.assertEqual(json.loads(text)["source_products"], 12))):
                output = io.StringIO()
                with redirect_stdout(output):
                    main.main([*args, *extra])
                check(output.getvalue())


if __name__ == "__main__":
    unittest.main()
