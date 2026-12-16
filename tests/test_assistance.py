"""Asistencia aislada: sin esperas del modelo, duplicados ni aplicación de datos obsoletos."""
import json
import os
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_options
from variants_research.codex import CodexUnavailable
from variants_research.exports import assistance
from variants_research.exports.evidence import evidence_reports
from variants_research.exports.workflow import prepare, workflow
from variants_research.storage import read_json


class AssistanceTests(unittest.TestCase):
    evidence = test_options.OptionNameTests.evidence
    engine = test_options.OptionNameTests.engine
    write = test_options.OptionNameTests.write

    def setUp(self):
        test_options.OptionNameTests.setUp(self)
        self.rows[0]["Title"] = "Marca - Modelo"
        self.write()
        workflow(self.path, self.runs)
        self.frame, self.info, self.folder = prepare(self.path, self.runs)

    def enqueue(self):
        return assistance.enqueue(self.frame, self.info, self.folder, evidence_reports(self.runs), self.runs, launch=False)

    def work(self, engine):
        token = "test-worker"
        with closing(assistance.connect(self.runs)) as db, db:
            db.execute("UPDATE worker SET token=?,until=?", (token, time.time() + 900))
        assistance.worker(self.runs, token, engine)

    def test_queue_deduplicates_and_worker_does_not_touch_live_proposal(self):
        before = (self.folder / "catalogo_propuesto.csv").read_bytes()
        self.enqueue()
        self.assertEqual(self.enqueue()["jobs"], {"queued": 1})
        engine = self.engine()
        self.work(engine)
        engine.request.assert_called_once()
        self.assertEqual((self.folder / "catalogo_propuesto.csv").read_bytes(), before)
        result = workflow(self.path, self.runs)
        self.assertEqual(result["option_names"]["pending"], 0)
        self.assertIn('"Buttons"', Path(result["csv"]).read_text(encoding="utf-8-sig"))

    def test_changed_facts_discard_late_answer(self):
        self.enqueue()
        path = self.runs / "evidence" / "a" / "informe.json"
        data = read_json(path)
        data["evidence"]["facts"][1]["options"] = [["Variant", "9 Button"]]
        path.write_text(json.dumps(data), encoding="utf-8")
        self.work(self.engine())
        result = workflow(self.path, self.runs)
        self.assertEqual(result["option_names"]["pending"], 1)
        self.assertFalse((self.folder / "opciones.json").exists())

    def test_quota_pauses_assistance_and_reconstruction_continues(self):
        self.enqueue()
        self.work(Mock(request=Mock(side_effect=CodexUnavailable("cuota"))))
        self.assertTrue(assistance.summary(self.runs)["paused"])
        result = workflow(self.path, self.runs, assist=True)
        self.assertTrue(Path(result["csv"]).exists())
        self.assertTrue(result["assistance"]["paused"])

    def test_invalid_reply_does_not_repeat_automatically(self):
        self.enqueue()
        self.work(Mock(request=Mock(return_value=None)))
        workflow(self.path, self.runs)
        self.assertEqual(self.enqueue()["jobs"], {"blocked": 1})

    def test_background_launch_is_single_and_never_waits(self):
        with patch.dict(os.environ, {"VARIANTS_ASSISTANCE_AUTOSTART": "1"}), \
                patch("variants_research.exports.assistance.subprocess.Popen") as process:
            assistance.enqueue(self.frame, self.info, self.folder, evidence_reports(self.runs), self.runs)
            assistance.enqueue(self.frame, self.info, self.folder, evidence_reports(self.runs), self.runs)
        process.assert_called_once()
        process.return_value.wait.assert_not_called()
        process.return_value.communicate.assert_not_called()

    def test_request_budget_is_enforced_without_search(self):
        engine = Mock()
        budget = assistance.Budget(engine)
        for _ in range(assistance.MAX_CALLS):
            budget.request("prompt", {})
        with self.assertRaises(CodexUnavailable):
            budget.request("prompt", {})
        self.assertEqual(engine.request.call_count, assistance.MAX_CALLS)
        self.assertTrue(all(not call.kwargs for call in engine.request.call_args_list))

    def test_parent_title_is_constrained_to_official_family(self):
        self.rows[0]["Title"] = "General"
        self.write()
        proof = self.runs / "evidence" / "a" / "informe.json"
        data = read_json(proof)
        for fact in data["evidence"]["facts"]:
            fact["options"][0][0] = "Color"
        proof.write_text(json.dumps(data), encoding="utf-8")
        workflow(self.path, self.runs)
        self.frame, self.info, self.folder = prepare(self.path, self.runs)
        self.enqueue()
        engine = Mock(request=Mock(return_value={"groups": [
            {"id": "g0", "title": "Marca - Modelo", "reason": "Describe todas las variantes"}]}))
        self.work(engine)
        result = workflow(self.path, self.runs)
        from variants_research.exports.tables import read_table

        root = read_table(Path(result["csv"])).iloc[0]
        self.assertEqual((root["Title"], root["Action"]), ("Marca - Modelo", "Re-Create"))
