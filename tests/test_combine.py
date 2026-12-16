"""Más de tres opciones oficiales: la IA elige cuáles se unen y Python garantiza que no se pierde nada."""
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_mixed_pilot
from tests.fixtures import report
from variants_research.exports import combine
from variants_research.exports.assistance import tasks
from variants_research.exports.audit import clarify_export
from variants_research.exports.evidence import evidence_reports
from variants_research.exports.summary import detail_lines, summary_lines
from variants_research.exports.tables import read_table
from variants_research.exports.workflow import prepare, workflow

NAMES = ("Size", "Chain", "Configuration", "Power")
VALUES = {"000": ("V1", "6mm", "Gypsy Only", "12V"), "001": ("V1", "6mm", "Gypsy Only", "24V"),
          "x1": ("V1", "8mm", "Gypsy Drum", "12V"), "x2": ("V2", "8mm", "Gypsy Drum", "None")}


class CombineTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)
        (self.root / "files").mkdir()
        self.path = self.root / "files" / "export.csv"
        self.write()
        data = report(tuple(VALUES), family="F")
        for fact in data["evidence"]["facts"]:
            fact.update(format="Magento", options=[list(pair) for pair in zip(NAMES, VALUES[fact["ref"]], strict=True)])
        folder = self.runs / "evidence" / "familia"
        folder.mkdir(parents=True)
        (folder / "informe.json").write_text(json.dumps(data), encoding="utf-8")

    def engine(self, options=("Configuration", "Power"), name="Configuration and Voltage", merges=None):
        def request(prompt, _schema):
            groups = json.loads(prompt.split("\nDATOS\n")[1])
            if "reduce_to" not in groups[0]:
                return {"groups": [{"id": g["id"], "options": [
                    {"current": o["name"], "name": o["name"], "reason": "Claro"} for o in g["options"]]} for g in groups]}
            return {"groups": [{"id": g["id"], "reason": "Se eligen juntas", "merges": merges if merges is not None
                                else [{"options": list(options), "name": name}]} for g in groups]}
        return Mock(request=Mock(side_effect=request))

    def family(self, result):
        table = read_table(Path(result["csv"]))
        return [row for row in table[table["Slug"] == "g0"].to_dict("records") if row["Part Numbers"]]

    def test_without_an_answer_the_family_waits_complete_and_explained(self):
        result = workflow(self.path, self.runs, slug="g0")
        table = read_table(Path(result["csv"]))
        first = table[table["Slug"] == "g0"].iloc[0]
        self.assertEqual((first["Status"], first["Action"]), ("needs_review", ""))
        self.assertIn("4 opciones", first["Status Detail"])
        self.assertEqual(result["option_merges"]["pending"], 1)
        self.assertIn("puede aclarar 1 caso", "\n".join(summary_lines(result)))
        _, info, folder = prepare(self.path, self.runs)
        frame = read_table(self.path)
        self.assertEqual([t["kind"] for t in tasks(frame, info, folder, evidence_reports(self.runs))], ["merges"])

    def test_one_family_with_three_options_keeps_every_variant_and_value(self):
        workflow(self.path, self.runs, slug="g0")
        result = clarify_export(self.path, self.runs, engine=self.engine())
        rows = self.family(result)
        self.assertEqual({row["Part Numbers"] for row in rows}, set(VALUES))
        for row in rows:
            values = [row[f"Option {slot} Value"] for slot in (1, 2, 3)]
            for value in VALUES[row["Part Numbers"]]:
                self.assertIn("No Power" if value == "None" else value, " | ".join(values))
            self.assertEqual([row[f"Option {slot} Name"] for slot in (1, 2, 3)],
                             ["Size", "Chain", "Configuration & Power"])
        self.assertEqual(result["option_merges"]["pending"], 0)
        self.assertIn("Configuration + Power", "\n".join(detail_lines(result)))
        self.assertEqual({row["Status"] for row in rows}, {"researched"})

    def test_the_proposed_name_is_used_when_it_is_safe(self):
        result = clarify_export(self.path, self.runs, engine=self.engine(name="Drive"))
        self.assertEqual(self.family(result)[0]["Option 3 Name"], "Drive")

    def test_an_answer_that_could_lose_data_is_not_used(self):
        unsafe = ([], [{"options": ["Power"], "name": "Drive"}], [{"options": ["Power", "Otra"], "name": "Drive"}],
                  [{"options": ["Size", "Chain", "Power"], "name": "Drive"}],
                  [{"options": ["Power", "Power"], "name": "Drive"}],
                  [{"options": ["Size", "Chain"], "name": "A1"}, {"options": ["Chain", "Power"], "name": "B1"}])
        for merges in unsafe:
            with self.subTest(merges=merges):
                result = clarify_export(self.path, self.runs, engine=self.engine(merges=merges))
                self.assertEqual(result["option_merges"]["pending"], 1)

    def test_an_ambiguous_union_is_rejected(self):
        variants = {"a": [("A", "x - y"), ("B", "z"), ("C", "1"), ("D", "1")],
                    "b": [("A", "x"), ("B", "y - z"), ("C", "1"), ("D", "1")]}
        self.assertIsNone(combine.merged(variants, [{"options": ["A", "B"], "name": "Both"}]))

    def test_new_official_variants_ask_again(self):
        clarify_export(self.path, self.runs, engine=self.engine())
        path = self.runs / "evidence" / "familia" / "informe.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["evidence"]["facts"][-1]["options"][0][1] = "V3"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(workflow(self.path, self.runs)["option_merges"]["pending"], 1)


class InheritTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)

    def test_new_rules_keep_progress_and_reopen_only_what_they_can_solve(self):
        from variants_research.exports.batch import next_group
        from variants_research.research.local import NOT_FOUND, LocalReviewer, NeedsAI
        four = "La familia oficial tiene 4 opciones (A, B, C, D); el catálogo admite 3."
        errors = [NeedsAI("No encontrado por part number o barcode", NOT_FOUND, "https://demo.invalid/a"), NeedsAI(four)]
        with patch("variants_research.exports.workflow.trial", side_effect=errors):
            for slug in ("g0", "g1"):
                workflow(self.path, self.runs, slug=slug, investigate=True, engine=LocalReviewer())
        _, _, old = prepare(self.path, self.runs)
        with patch("variants_research.exports.workflow.load_rules", return_value={"version": "nueva"}):
            _, info, folder = prepare(self.path, self.runs)
            self.assertNotEqual(folder, old)
            self.assertEqual(next_group(info, folder)["slug"], "g1")
            result = workflow(self.path, self.runs)
        self.assertEqual(result["status_counts"], {"not_found": 1, "pending": 11})
        # Lo reabierto está pendiente: no se presenta como una decisión para la persona.
        text = "\n".join(summary_lines({**result, "requested_slugs": ["g0", "g1"]}))
        self.assertNotIn("Por revisar", text)
        self.assertIn("1 producto", text)
        # La propuesta anterior se archiva entera; a la vista queda solo la vigente.
        archived = self.runs / "archive" / "exports" / old.parent.name / "datos" / "status.json"
        self.assertEqual(json.loads(archived.read_text(encoding="utf-8"))["products"]["g1"]["Status"], "needs_review")
        self.assertEqual([path.name for path in (self.runs / "exports").iterdir()], [folder.parent.name])

    def test_a_previous_folder_in_use_stays_and_progress_is_inherited(self):
        workflow(self.path, self.runs)
        with patch("variants_research.exports.workflow.load_rules", return_value={"version": "nueva"}), \
                patch("variants_research.exports.workflow.Path.rename", side_effect=PermissionError("abierta")):
            _, _, folder = prepare(self.path, self.runs)
        self.assertTrue((folder / "plan.json").exists())
        self.assertEqual(len(list((self.runs / "exports").iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
