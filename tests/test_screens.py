"""Pantallas sencillas: marcos alineados y solo los datos que importan."""
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests import test_mixed_pilot
from variants_research import frame
from variants_research.exports.batch import run_batch
from variants_research.portal.app import Portal
from variants_research.research.local import NOT_FOUND, NeedsAI


class FrameTests(unittest.TestCase):
    def test_long_lines_stay_inside_the_border(self):
        lines = frame.box("TÍTULO", ["corto", "", "  palabra " * 30, "x" * 300])
        self.assertEqual(len({len(line) for line in lines}), 1)
        self.assertTrue(lines[0].strip().startswith("╭") and lines[-1].strip().endswith("╯"))
        self.assertIn("TÍTULO", lines[0])

    def test_bar_never_looks_finished_or_empty_by_rounding(self):
        self.assertIn("99 %", frame.bar(299, 300))
        self.assertIn("1 %", frame.bar(1, 300))
        self.assertIn("100 %", frame.bar(300, 300))
        self.assertIn("0 %", frame.bar(0, 0))


class ScreenTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)
        (self.root / "files").mkdir()
        self.path = self.root / "files" / "export.csv"
        self.write()

    def typed(self, *messages):
        output = io.StringIO()
        with redirect_stdout(output), patch("variants_research.portal.app.read_command", side_effect=[*messages, "salir"]):
            Portal(self.root, offline=True).loop()
        return output.getvalue()

    def batch(self, error=None, size=2):
        error = error or NeedsAI("No encontrado", NOT_FOUND, "https://demo.invalid/search")
        output = io.StringIO()
        with redirect_stdout(output), patch("variants_research.exports.workflow.trial", side_effect=error):
            result = run_batch(self.path, self.runs, size=size)
        return output.getvalue(), result

    def test_home_shows_only_the_file_its_progress_and_two_options(self):
        self.batch()
        text = self.typed()
        for expected in ("export.csv", "Revisados", "Faltan", "Script sin IA", "Script con IA asistente"):
            self.assertIn(expected, text)
        for noise in ("files/", "runs/", "singles", "Status", "plan.json", "Codex", "{"):
            self.assertNotIn(noise, text)

    def test_unreadable_file_is_explained_without_technical_detail(self):
        (self.root / "files" / "roto.xlsx").write_bytes(b"no es un zip")
        text = self.typed()
        self.assertIn("No se pudo leer", text)
        self.assertNotIn("zip", text)

    def test_progress_names_each_product_and_its_result(self):
        text, _ = self.batch()
        self.assertIn("1 de 2", text)
        self.assertIn("No encontrado", text)
        self.assertNotIn("(g0)", text)
        text, _ = self.batch(NeedsAI("Visita detenida en https://demo.invalid/x (temporary)."), size=1)
        self.assertIn("se reintentará", text)

    def test_results_and_detail_open_without_choosing_a_report(self):
        self.batch()
        summary, detail = self.typed("resultados"), self.typed("detalle")
        self.assertIn("No encontrados", summary)
        self.assertNotIn(str(self.root), summary)
        self.assertNotIn("General g0", summary)
        self.assertIn("General g0", detail)

    def test_open_uses_the_folder_with_the_results(self):
        _, result = self.batch()
        with patch("variants_research.portal.app.os.startfile", create=True) as opened:
            self.typed("abrir")
        self.assertTrue(Path(opened.call_args.args[0]).samefile(Path(result["csv"]).parent))

    def test_every_word_works_before_the_first_run(self):
        text = self.typed("ayuda", "estado", "roadmap", "resultados", "detalle", "abrir", "menú")
        self.assertIn("Todavía no hay resultados", text)

    def test_review_has_no_internal_data(self):
        self.batch()
        output = io.StringIO()
        with redirect_stdout(output), patch("builtins.input", side_effect=["1", "", ""]):
            Portal(self.root, offline=True).review_results(self.path)
        self.assertNotIn("informe.json", output.getvalue())
        self.assertNotIn(json.dumps("kind"), output.getvalue())


if __name__ == "__main__":
    unittest.main()
