"""Contratos del portal sin red ni consumo de la sesión real."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from openpyxl import Workbook

from variants_research.catalog import digest
from variants_research.codex import Codex, codex_binary
from variants_research.paths import evidence_files
from variants_research.portal.app import Portal
from variants_research.portal.assistant import ai_context, interpret
from variants_research.portal.commands import command
from variants_research.portal.locking import portal_lock
from variants_research.portal.state import snapshot


class PortalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "files").mkdir()
        (self.root / "runs").mkdir()
        (self.root / "docs").mkdir()
        (self.root / "docs/ROADMAP.md").write_text("- [x] Listo\n- [ ] Piloto pendiente\n", encoding="utf-8")

    def xlsx(self, name="01.xlsx", count=1, options=False):
        path = self.root / "files" / name
        book = Workbook()
        book.active.append(["Brands", "Part Numbers", "SKU", "Title", "Option 1"])
        for index in range(count):
            book.active.append(["Marca", "REF01", f"000{index}", "Producto", "Color" if options else None])
        book.save(path)
        book.close()
        return path

    def test_inventory_excludes_multirow_and_existing_family_from_research(self):
        self.xlsx()
        self.xlsx("02.xlsx", count=2)
        self.xlsx("03.xlsx", options=True)
        state, actions = snapshot(self.root)
        self.assertEqual([f["rows"] for f in state["files"]], [1, 2, 1])
        self.assertIn("research:1", actions)
        self.assertNotIn("research:2", actions)
        self.assertNotIn("research:3", actions)
        self.assertEqual(state["roadmap"], ["Piloto pendiente"])

    def test_confirmed_input_offers_saved_result_and_export_without_research(self):
        self.xlsx()
        item = {"Brands": "Marca", "Part Numbers": "REF01", "SKU": "0000", "Title": "Producto"}
        folder = self.root / "runs/evidence" / digest(item)[:16]
        folder.mkdir(parents=True)
        (folder / "informe.json").write_text(json.dumps({"product": item, "status": "confirmed"}))
        state, actions = snapshot(self.root)
        self.assertEqual(state["files"][0]["status"], "confirmed")
        self.assertIn("result:1", actions)
        self.assertIn("export:1", actions)
        self.assertNotIn("research:1", actions)
        self.assertIn("refresh:1", actions)
        self.assertIn("--report", command(actions["export:1"], self.root))

    def test_csv_requires_valid_fixed_profile(self):
        path = self.root / "files/pilot.csv"
        path.write_text("id,marca,modelo\n" + "".join(f"{i},Marca,Modelo {i}\n" for i in range(10)))
        self.assertNotIn("pilot:1", snapshot(self.root)[1])
        (self.root / "local").mkdir()
        profile = {"approved_pilot": True, "reviewer": "codex-chatgpt", "brand": "Marca",
                   "columns": {"sku": "id", "brand": "marca", "model": "modelo"},
                   "pilot_skus": [str(i) for i in range(10)]}
        (self.root / "local/profile.json").write_text(json.dumps(profile))
        state, actions = snapshot(self.root)
        self.assertEqual(actions["pilot:1"]["limit"], 10)
        self.assertNotIn("pilot_skus", json.dumps(ai_context(state, actions, [])))

    def test_model_cannot_invent_action_or_shell_command(self):
        state, actions = snapshot(self.root)
        engine = Mock()
        for reply in [None, {"action_id": "shell", "message": "exec", "brand_name": ""},
                      {"action_id": "demo", "message": "", "brand_name": ""},
                      {"action_id": "demo", "message": "ok", "brand_name": "Marca"}]:
            engine.request.return_value = reply
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                interpret(engine, "continúa", state, actions, [])
        engine.request.return_value = {"action_id": "demo", "message": "Vamos con la demo", "brand_name": ""}
        self.assertEqual(interpret(engine, "demo", state, actions, [])["action_id"], "demo")
        self.assertNotIn("search", engine.request.call_args.kwargs)

    def test_command_checks_paths_and_uses_brand_as_one_value(self):
        with self.assertRaises(ValueError):
            command({"kind": "research", "input": "../outside.xlsx"}, self.root)
        with self.assertRaises(ValueError):
            command({"kind": "shell"}, self.root)
        argv = command({"kind": "brand", "brand": "Marca; echo hola"}, self.root)
        self.assertEqual(argv[-1], "--brand=Marca; echo hola")
        self.assertEqual(argv[2:4], ["-m", "variants_research.main"])

    def test_archived_evidence_is_not_reused(self):
        folder = self.root / "runs/archive/old"
        folder.mkdir(parents=True)
        (folder / "informe.json").write_text("{}")
        self.assertEqual(evidence_files(self.root / "runs"), [])

    def test_database_inventory_is_readonly_and_handles_bad_database(self):
        folder = self.root / "runs/batches/batch"
        folder.mkdir(parents=True)
        path = folder / "estado.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE products(status)")
            db.execute("INSERT INTO products VALUES ('confirmed')")
            db.execute("CREATE TABLE brand_validation(id,status)")
            db.execute("INSERT INTO brand_validation VALUES (1,'approved')")
        before = path.read_bytes()
        state, _ = snapshot(self.root)
        self.assertEqual(state["runs"][0]["counts"], {"confirmed": 1})
        self.assertEqual(path.read_bytes(), before)
        path.write_bytes(b"bad database")
        self.assertTrue(snapshot(self.root)[0]["warnings"])

    def test_invalid_xlsx_does_not_stop_inventory(self):
        (self.root / "files/01.xlsx").write_bytes(b"invalid zip")
        self.xlsx("02.xlsx")
        state, actions = snapshot(self.root)
        self.assertEqual(len(state["files"]), 2)
        self.assertIn("Revisar archivo", state["files"][0]["capability"])
        self.assertIn("research:2", actions)

    def test_report_links_to_existing_family_and_checks_export_compatibility(self):
        from variants_research.exports.tables import COLUMNS
        from variants_research.review import decision
        path = self.root / "files/family.xlsx"
        records = [dict.fromkeys(COLUMNS, "") for _ in range(3)]
        records[0].update(Slug="family", Title="General", Brands="Marca")
        for record, ref, color in zip(records[1:], ["REF01", "REF02"], ["White", "Black"], strict=True):
            record.update(Slug="family", Title=color, **{"Part Numbers": ref,
                          "Option 1 Name": "Color", "Option 1 Value": color})
        book = Workbook()
        book.active.append(COLUMNS)
        for record in records:
            book.active.append([record[k] for k in COLUMNS])
        book.save(path)
        book.close()
        facts = [dict(kind="variant", brand="Marca", model="M", ref=ref, id=ref,
                      options=[["Color", color]], method="direct", source="s")
                 for ref, color in [("REF01", "White"), ("REF02", "Black")]]
        folder = self.root / "runs/evidence/confirmed"
        folder.mkdir(parents=True)
        (folder / "informe.json").write_text(json.dumps({"status": "confirmed",
            "evidence": {"brand": "Marca", "part": "REF01", "model": "M", "facts": facts, "sources": []},
            "decision": decision("confirmed", "Test", ["REF01", "REF02"])}))
        state, actions = snapshot(self.root)
        self.assertEqual(state["files"][0]["verified_references"], 2)
        self.assertIn("export:1", actions)
        self.assertNotIn("research:1", actions)

    def test_offline_blocks_external_actions_and_history_roundtrip(self):
        portal = Portal(self.root, offline=True)
        with self.assertRaisesRegex(ValueError, "modo local"):
            portal.execute({"kind": "research"})
        portal.remember("continúa", "requiere revisión")
        self.assertEqual(Portal(self.root, offline=True).history[-1]["text"], "requiere revisión")

    def test_lock_prevents_two_portals_and_releases_after_exit(self):
        with portal_lock(self.root):
            with self.assertRaises(RuntimeError):
                with portal_lock(self.root):
                    pass
        with portal_lock(self.root):
            pass

    def test_native_binary_override_and_session_rejects_api_login(self):
        binary = self.root / "codex.exe"
        binary.touch()
        with patch.dict(os.environ, {"VARIANTS_CODEX_BIN": str(binary)}):
            self.assertEqual(codex_binary(), str(binary.resolve()))
        with patch("variants_research.codex.codex_binary", return_value=str(binary)), patch.object(Codex, "run") as run:
            run.return_value = Mock(stdout="Logged in using an API key", stderr="")
            with self.assertRaisesRegex(RuntimeError, "sesión de ChatGPT"):
                Codex()
            run.return_value = Mock(stdout="", stderr="Logged in using ChatGPT")
            with patch.dict(os.environ, {"OPENAI_API_KEY": "secret", "CODEX_ACCESS_TOKEN": "token"}):
                engine = Codex()
                self.assertNotIn("OPENAI_API_KEY", engine.env)
                self.assertNotIn("CODEX_ACCESS_TOKEN", engine.env)

    def test_mixed_export_has_local_and_next_product_actions(self):
        import csv

        from variants_research.exports.tables import COLUMNS
        path = self.root / "files/mixed.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerow({**dict.fromkeys(COLUMNS, ""), "Slug": "one", "Title": "Test",
                             "Brands": "Marca", "SKU": "001", "Part Numbers": "R1"})
        state, actions = snapshot(self.root)
        self.assertEqual(state["files"][0]["export_counts"]["singles"], 1)
        self.assertIn("inspect_export:1", actions)
        self.assertIn("reconcile_export:1", actions)
        self.assertIn("review_export:1", actions)
        self.assertIn("metrics:1", actions)
        self.assertEqual(state["files"][0]["status_counts"], {"pending": 1})
        self.assertIn("--review-export", command(actions["review_export:1"], self.root))
        self.assertIn("--metrics", command(actions["metrics:1"], self.root))
        self.assertEqual(actions["first_export:1"]["slug"], "one")
        self.assertTrue(actions["refresh_first:1"]["refresh"])
        self.assertTrue(actions["retry_first:1"]["retry"])
        self.assertIn("--refresh", command(actions["refresh_first:1"], self.root))
        self.assertIn("--retry-review", command(actions["retry_first:1"], self.root))
        action = actions["investigate_export:1"]
        argv = command(action, self.root)
        self.assertIn("--investigate-export", argv)
        self.assertIn("--slug=one", argv)
        with self.assertRaisesRegex(ValueError, "modo local"):
            Portal(self.root, offline=True).execute(action)


if __name__ == "__main__":
    unittest.main()
