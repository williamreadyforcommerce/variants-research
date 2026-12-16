"""Nombres de opción revisados por la IA: solo cambian nombres, nunca valores ni referencias."""
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_mixed_pilot
from tests.fixtures import business_records, report
from variants_research import main
from variants_research.codex import CodexUnavailable
from variants_research.exports.audit import clarify_export, decide, review_case
from variants_research.exports.summary import detail_lines, summary_lines
from variants_research.exports.workflow import workflow
from variants_research.portal.commands import command
from variants_research.portal.shortcuts import shortcuts
from variants_research.portal.state import snapshot


class OptionNameTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)
        (self.root / "files").mkdir()
        self.path = self.root / "files" / "export.csv"
        self.write()
        self.evidence("a", ("000", "x1"), "F", "Variant", {"000": "3 Button", "x1": "5 Button"})

    def evidence(self, name, refs, family, option, values):
        data = report(refs, family=family)
        for fact in data["evidence"]["facts"]:
            fact["options"] = [[option, values[fact["ref"]]]]
        folder = self.runs / "evidence" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "informe.json").write_text(json.dumps(data), encoding="utf-8")

    def engine(self, name="Buttons", **changes):
        """Responde a cada grupo recibido con el mismo nombre propuesto."""
        def request(prompt, _schema):
            groups = json.loads(prompt.split("\nDATOS\n")[1])
            return {"groups": [{"id": g["id"], "options": [
                {"current": o["name"], "name": name, "reason": "Describe los valores"} for o in g["options"]],
                **changes} for g in groups]}
        return Mock(request=Mock(side_effect=request))

    def options(self, result):
        return {(r["Option 1 Name"], r["Option 1 Value"]) for r in business_records(Path(result["csv"]))
                if r["Option 1 Name"]}

    def test_unclear_name_is_replaced_and_values_are_kept(self):
        result = clarify_export(self.path, self.runs, engine=self.engine())
        self.assertEqual(self.options(result), {("Buttons", "3 Button"), ("Buttons", "5 Button")})
        self.assertEqual(result["option_names"]["pending"], 0)
        self.assertIn("Variant → Buttons", "\n".join(detail_lines(result)))

    def test_reviewed_names_survive_reconstruction_without_asking_again(self):
        clarify_export(self.path, self.runs, engine=self.engine())
        engine = self.engine("Otro")
        clarify_export(self.path, self.runs, engine=engine)
        engine.request.assert_not_called()
        self.assertIn(("Buttons", "3 Button"), self.options(workflow(self.path, self.runs)))

    def test_all_groups_share_one_request(self):
        self.evidence("b", ("001", "x2"), "G", "Type", {"001": "Left", "x2": "Right"})
        engine = self.engine("Side")
        clarify_export(self.path, self.runs, engine=engine)
        self.assertEqual(engine.request.call_count, 1)

    def test_unsafe_names_keep_the_official_one(self):
        for name in ("Type", "3 Button", "=SUM(A1)", "A;B", "", "x" * 60):
            with self.subTest(name=name):
                for path in self.runs.rglob("opciones.json"):
                    path.unlink()
                result = clarify_export(self.path, self.runs, engine=self.engine(name))
                self.assertEqual(self.options(result), {("Variant", "3 Button"), ("Variant", "5 Button")})

    def test_malformed_reply_stays_pending(self):
        for reply in (None, {"groups": [{"id": "desconocido", "options": []}]}):
            with self.subTest(reply=reply):
                result = clarify_export(self.path, self.runs, engine=Mock(request=Mock(return_value=reply)))
                self.assertEqual(result["option_names"]["pending"], 1)

    def test_unavailable_codex_changes_nothing(self):
        with self.assertRaises(CodexUnavailable):
            clarify_export(self.path, self.runs, engine=Mock(request=Mock(side_effect=CodexUnavailable("cuota"))))
        self.assertEqual(workflow(self.path, self.runs)["option_names"]["pending"], 1)

    def test_approved_groups_are_not_reopened(self):
        workflow(self.path, self.runs)
        case = review_case(self.path, self.runs, slug="g0")
        decide(self.path, self.runs, slug="g0", decision="validated", fingerprint=case["fingerprint"])
        engine = self.engine()
        clarify_export(self.path, self.runs, engine=engine)
        engine.request.assert_not_called()

    def test_codex_key_prioritizes_research_without_waiting_for_names(self):
        result = workflow(self.path, self.runs)
        self.assertIn("puede aclarar 1 caso", "\n".join(summary_lines(result)))
        option = {o.key: o for o in shortcuts(*snapshot(self.root))}["2"]
        self.assertEqual(option.actions[0]["kind"], "run_export_batch")
        self.assertIn("--run-export-batch", command(option.actions[0], self.root))
        clarify_export(self.path, self.runs, engine=self.engine())
        option = {o.key: o for o in shortcuts(*snapshot(self.root))}["2"]
        self.assertEqual(option.actions[0]["kind"], "run_export_batch")

    def test_answer_saved_before_fingerprints_is_kept_while_the_options_match(self):
        result = workflow(self.path, self.runs)
        clarify_export(self.path, self.runs, engine=self.engine())
        saved = Path(result["csv"]).parent / "datos" / "opciones.json"
        data = json.loads(saved.read_text(encoding="utf-8"))
        for entry in data.values():
            del entry["facts"]
        saved.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(workflow(self.path, self.runs)["option_names"]["changed"][0]["to"], "Buttons")
        for entry in data.values():
            entry["names"] = {"Otra": "Buttons"}
        saved.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(workflow(self.path, self.runs)["option_names"]["changed"], [])

    def test_cli_mode(self):
        with (patch("variants_research.main.ROOT", self.root), patch("builtins.print"),
              patch("variants_research.exports.options.Codex", return_value=self.engine()) as codex):
            self.assertEqual(main.main(["--input", str(self.path), "--clarify-options"]), 0)
            codex.assert_not_called()


if __name__ == "__main__":
    unittest.main()
