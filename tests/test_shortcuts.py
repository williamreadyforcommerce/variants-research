"""Opciones de una tecla y continuidad cuando Codex no está disponible."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_mixed_pilot
from variants_research.portal import terminal
from variants_research.portal.app import Portal
from variants_research.portal.commands import command
from variants_research.portal.shortcuts import shortcuts
from variants_research.portal.state import snapshot
from variants_research.research.discovery import saved_site
from variants_research.research.local import LocalReviewer, NeedsAI


class ShortcutTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)
        (self.root / "files").mkdir()
        self.path = self.root / "files" / "export.csv"
        self.write()

    def options(self):
        return {option.key: option for option in shortcuts(*snapshot(self.root))}

    def test_access_failure_does_not_repeat_as_next_product(self):
        from variants_research.exports.workflow import workflow

        error = NeedsAI("Visita detenida en https://demo.invalid/search (temporary).")
        with patch("variants_research.exports.workflow.trial", side_effect=error):
            result = workflow(self.path, self.runs, slug="g0", investigate=True, engine=LocalReviewer())
        self.assertEqual(result["status_counts"]["needs_review"], 1)
        self.assertEqual(snapshot(self.root)[1]["investigate_export:1"]["slug"], "g1")
        _, actions = snapshot(self.root)
        self.assertTrue(actions["retry_access:1"]["refresh"])
        self.assertEqual(actions["retry_access:1"]["slug"], "g0")
        folder = Path(result["csv"]).parent / "datos"
        (folder / "progreso.json").write_text("{}", encoding="utf-8")
        restored = workflow(self.path, self.runs)
        self.assertEqual(restored["status_counts"]["needs_review"], 1)

    def test_review_opens_by_name_and_without_codex(self):
        for typed in ("revisar", "aprobar"):
            portal = Portal(self.root, offline=True)
            with patch.object(portal, "review_results", return_value="Revisado") as review, \
                    patch("variants_research.portal.app.read_command", side_effect=[typed, "salir"]), patch("builtins.print"):
                portal.loop()
            review.assert_called_once_with(self.path)

    def test_only_two_options_and_explicit_scope(self):
        options = self.options()
        self.assertEqual(list(options), ["1", "2"])
        self.assertTrue(options["1"].actions[0]["local"])
        self.assertFalse(options["2"].actions[0]["local"])
        portal = Portal(self.root)
        with patch("variants_research.portal.app.read_command", return_value="1"):
            self.assertTrue(portal._batch_scope(options["1"].actions[0])["all_pending"])
        for typed, size in (("", 20), ("35", 35)):
            with patch("variants_research.portal.app.read_command", return_value="2"), patch("builtins.input", return_value=typed):
                selected = portal._batch_scope(options["2"].actions[0])
                self.assertEqual(selected["batch_size"], size)
                self.assertIn("--batch-size=" + str(size), command(selected, self.root))



class LocalReviewerTests(unittest.TestCase):
    def context(self, method):
        return {"facts": [{"id": str(i), "kind": "variant", "method": method} for i in range(2)]}

    def test_only_direct_evidence_is_confirmed(self):
        reply = LocalReviewer()(self.context("direct"))
        self.assertEqual((reply["action"], reply["evidence_ids"]), ("confirmed", ["0", "1"]))
        for context in (self.context("model"), {"facts": []}):
            with self.assertRaises(NeedsAI):
                LocalReviewer()(context)

    def test_unknown_brand_needs_codex(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(NeedsAI):
            saved_site("Marca", folder, flat=True)


@unittest.skipUnless(terminal.os.name == "nt", "Lectura de teclas de Windows")
class KeyTests(unittest.TestCase):
    def read(self, typed, *, pasted=False):
        pending = list(typed)
        with (patch("msvcrt.getwch", side_effect=lambda: pending.pop(0)),
              patch("msvcrt.kbhit", side_effect=lambda: pasted and bool(pending)),
              patch.object(terminal.sys, "stdin", Mock(isatty=lambda: True)),
              patch.object(terminal.sys, "stdout", Mock(isatty=lambda: True)), patch("builtins.print")):
            return terminal.read_command("", {"1", "0"}), pending

    def test_key_answers_without_enter_and_text_needs_it(self):
        self.assertEqual(self.read("1x"), ("1", ["x"]))
        self.assertEqual(self.read("holx\ba 1\r"), ("hola 1", []))
        self.assertEqual(self.read("12 productos\r", pasted=True), ("12 productos", []))
        with self.assertRaises(KeyboardInterrupt):
            self.read("a\x03")


if __name__ == "__main__":
    unittest.main()
