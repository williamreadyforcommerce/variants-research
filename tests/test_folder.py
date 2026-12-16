"""La carpeta del export solo muestra las tres hojas; lo interno queda en «datos»."""
import json
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from tests import test_mixed_pilot
from variants_research.exports.assistance import connect
from variants_research.exports.tables import read_table
from variants_research.exports.workflow import prepare, workflow

SHEETS = {f"{name}.{kind}" for name in ("catalogo_propuesto", "resultados_completos", "requieren_revision")
          for kind in ("csv", "xlsx")}


class FolderTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)

    def test_only_six_sheets_are_visible_and_excel_matches_csv(self):
        result = workflow(self.path, self.runs, slug="g0")
        folder = Path(result["csv"]).parent
        self.assertEqual({path.name for path in folder.iterdir()}, SHEETS | {"datos"})
        for name in {Path(sheet).stem for sheet in SHEETS}:
            csv, excel = (read_table(folder / f"{name}.{kind}") for kind in ("csv", "xlsx"))
            self.assertTrue(excel.equals(csv), name)
        self.assertTrue({"plan.json", "status.json", "original.csv"} <= {p.name for p in (folder / "datos").iterdir()})
        self.assertFalse([p.name for p in (folder / "datos").iterdir() if ".tmp" in p.name])

    def test_a_sheet_open_in_excel_does_not_stop_the_run(self):
        result = workflow(self.path, self.runs)
        target, replace = Path(result["csv"]).parent / "resultados_completos.xlsx", Path.replace

        def locked(source, destination):
            if Path(destination) == target:
                raise PermissionError("abierto en Excel")
            return replace(source, destination)
        with patch.object(Path, "replace", locked), self.assertLogs("variants_research", "WARNING") as logs:
            workflow(self.path, self.runs, slug="g0")
        self.assertIn("resultados_completos.xlsx", logs.output[0])
        self.assertFalse([p.name for p in (target.parent / "datos").iterdir() if ".tmp" in p.name])

    def test_a_previous_folder_with_everything_mixed_is_inherited_with_its_ai_jobs(self):
        _, _, data = prepare(self.path, self.runs)
        old = data.parent.parent / "export-anterior"
        old.mkdir()
        for path in list(data.iterdir()):
            path.rename(old / path.name)
        status = json.loads((old / "status.json").read_text(encoding="utf-8"))
        status["products"]["g0"]["Status"] = "not_found"
        (old / "status.json").write_text(json.dumps(status), encoding="utf-8")
        job = self.runs / "state" / "assistance" / "jobs" / "uno"
        job.mkdir(parents=True)
        task = {"kind": "options", "key": "x", "facts": "f", "scope": str(old.resolve())}
        (job / "request.json").write_text(json.dumps({"source": str(old.resolve()), "tasks": [task]}), encoding="utf-8")
        with closing(connect(self.runs)) as db, db:
            db.execute("INSERT INTO jobs(id,folder,state,tasks) VALUES('uno',?,'done',?)", (str(job), json.dumps([task])))
        _, _, data = prepare(self.path, self.runs)
        inherited = json.loads((data / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(inherited["products"]["g0"]["Status"], "not_found")
        self.assertEqual(json.loads((job / "request.json").read_text(encoding="utf-8"))["source"], str(data.resolve()))
        with closing(connect(self.runs)) as db:
            self.assertEqual(json.loads(db.execute("SELECT tasks FROM jobs").fetchone()[0])[0]["scope"], str(data.resolve()))


if __name__ == "__main__":
    unittest.main()
