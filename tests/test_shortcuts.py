"""Opciones de una tecla y continuidad cuando Codex no está disponible."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_mixed_pilot
from variants_research.codex import CodexUnavailable
from variants_research.exports.pilot import prepare_pilot, run_pilot
from variants_research.portal import terminal
from variants_research.portal.app import Portal
from variants_research.portal.commands import command
from variants_research.portal.shortcuts import describe, shortcuts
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

    def test_first_option_resumes_the_sample_until_it_is_finished(self):
        self.assertEqual(self.options()["2"].actions[0]["kind"], "investigate_export")
        sample = prepare_pilot(self.path, self.runs, size=10)
        self.assertIn("muestra de 10 productos, faltan 10 (usa cuota", describe(self.options()["2"]))
        progress = {slug: {"state": "completed"} for slug in sample["slugs"][:4]}
        target = Path(sample["manifest"]).with_suffix(".progress.json")
        target.write_text(json.dumps(progress), encoding="utf-8")
        self.assertIn("faltan 6", describe(self.options()["2"]))
        target.write_text(json.dumps(dict.fromkeys(sample["slugs"], {"state": "needs_review"})), encoding="utf-8")
        self.assertEqual(self.options()["2"].actions[0]["kind"], "investigate_export")

    def test_without_files_only_general_options_remain(self):
        self.path.unlink()
        self.assertEqual(list(self.options()), ["6", "7", "0"])

    def test_one_key_runs_the_action_and_several_files_ask_which(self):
        portal = Portal(self.root, offline=True)
        with redirect_stdout(io.StringIO()), patch.object(portal, "execute", return_value="hecho") as execute:
            with patch("builtins.input", side_effect=["5", "0"]):
                portal.loop()
            self.assertEqual(execute.call_args.args[0]["kind"], "metrics")
            self.path = self.root / "files" / "otro.csv"
            self.write()
            with patch("builtins.input", side_effect=["5", "2", "0"]):
                portal.loop()
        self.assertEqual(execute.call_args.args[0]["input"], "files/otro.csv")
        self.assertEqual(portal.history[-2]["text"], "Ver tiempos y consumo")

    def test_unavailable_codex_keeps_the_product_pending_and_resumes_it(self):
        sample = prepare_pilot(self.path, self.runs, size=10)
        with patch("variants_research.exports.workflow.trial", side_effect=CodexUnavailable("cuota")) as research:
            with self.assertRaises(CodexUnavailable):
                run_pilot(self.path, self.runs, sample["manifest"], engine=Mock())
            self.assertEqual(research.call_count, 1)
        folder = Path(sample["manifest"]).parent
        self.assertEqual(json.loads((folder / "status.json").read_text(encoding="utf-8"))["counts"], {"pending": 12})
        self.assertIn("faltan 10", describe(self.options()["2"]))
        with patch("variants_research.exports.workflow.trial", return_value={"status": "review", "reason": "x"}) as research:
            run_pilot(self.path, self.runs, sample["manifest"], engine=Mock())
        self.assertEqual(research.call_count, 10)

    def test_local_run_never_calls_codex_and_leaves_the_rest_for_it(self):
        sample = prepare_pilot(self.path, self.runs, size=10)
        option = self.options()["1"]
        self.assertIn("faltan 10 (no usa cuota)", describe(option))
        self.assertIn("--local", command(option.actions[0], self.root))
        with patch("variants_research.exports.workflow.trial", side_effect=NeedsAI("sin demostrar")) as research, \
                patch("variants_research.exports.workflow.Codex") as engine:
            for _ in range(2):
                result = run_pilot(self.path, self.runs, sample["manifest"], engine=LocalReviewer())
            engine.assert_not_called()
        self.assertEqual(research.call_count, 10)
        self.assertEqual((result["pilot"]["processed"], result["pilot"]["needs_ai"]), (0, 10))
        self.assertEqual(result["status_counts"], {"pending": 12})
        options = self.options()
        self.assertEqual(options["1"].actions[0]["slug"], "g10")
        self.assertIn("faltan 10 (usa cuota)", describe(options["2"]))
        with patch("variants_research.exports.workflow.trial", return_value={"status": "review", "reason": "x"}) as research:
            run_pilot(self.path, self.runs, sample["manifest"], engine=Mock())
        self.assertEqual(research.call_count, 10)

    def test_local_action_works_without_a_session_but_not_offline(self):
        prepare_pilot(self.path, self.runs, size=10)
        action = self.options()["1"].actions[0]
        portal = Portal(self.root)
        with redirect_stdout(io.StringIO()), patch("subprocess.run", return_value=Mock(returncode=4)) as process:
            self.assertIn("sin usar cuota", portal.execute(action))
            process.assert_called_once()
            with self.assertRaisesRegex(ValueError, "sesión"):
                portal.execute(self.options()["2"].actions[0])
            with self.assertRaisesRegex(ValueError, "modo local"):
                Portal(self.root, offline=True).execute(action)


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
