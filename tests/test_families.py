import tempfile
import unittest
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

from variants_research.exports.families import apply_evidence, export_family
from variants_research.exports.tables import COLUMNS
from variants_research.review import decision


class FamilyTests(unittest.TestCase):
    def setUp(self):
        single = dict.fromkeys(COLUMNS, "")
        single.update(Slug="demo", Title="General", Brands="Demo", SKU="APL000001",
                      Barcodes="000009", Price="0", Description="NA")
        single["Part Numbers"] = "002"
        self.frame = pd.DataFrame([single], dtype=str)
        self.variants = [("003", [("Color", "Silver")]), ("002", [("Color", "White")])]

    def project(self, frame=None):
        """Aplica al archivo las filas propuestas, como si el PIM ya las hubiera importado."""
        rows = self.plan(frame)
        return pd.DataFrame([{**row, "Action": ""} for row in rows if row["Action"] != "Delete"],
                            columns=self.frame.columns, dtype=str)

    def plan(self, frame=None):
        frame = self.frame if frame is None else frame
        roles = {"Price": "retail", "Description": "parent"}
        _, rows, _, _ = apply_evidence(frame, roles, {"brand": "Demo", "model": "A"}, self.variants, "informe")
        return rows

    def test_single(self):
        self.assertEqual([row["Action"] for row in self.plan()], ["Re-Create", "New Product", "New Product"])
        result = self.project()
        self.assertEqual(result.Slug.tolist(), ["demo"] * 3)
        self.assertEqual(result.Brands.tolist(), ["Demo", "", ""])
        self.assertEqual(result.Title.tolist(), ["General", "White", "Silver"])
        self.assertEqual(result.SKU.tolist(), ["", "APL000001-V1", "APL000001-V2"])
        self.assertEqual(result.Barcodes.tolist(), ["", "000009", ""])
        self.assertEqual(result.Price.tolist(), ["", "0", ""])
        self.assertEqual(result.Description.tolist(), ["NA", "", ""])
        self.assertEqual(self.frame.iloc[0].SKU, "APL000001")

    def test_add_and_repeat(self):
        existing = self.project()
        existing.loc[2, "SKU"] = "APL000001-V8"
        self.variants.append(("004", [("Color", "Grey")]))
        self.assertEqual([row["Action"] for row in self.plan(existing)], ["No Change"] * 3 + ["New Product"])
        result = self.project(existing)
        self.assertTrue(existing.equals(result.iloc[:3]))
        self.assertEqual({row["Action"] for row in self.plan(result)}, {"No Change"})
        self.assertTrue(result.equals(self.project(result)))

    def test_reject_conflicts(self):
        existing = self.project()
        for item in [("004", [("Color", "white")]), ("004", [("Size", "XL")])]:
            self.variants.append(item)
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.plan(existing)
            self.variants.pop()

    def test_three_dimensions_and_fourth_rejected(self):
        for _, options in self.variants:
            options.extend([("Size", "M"), ("Material", "Steel")])
        self.assertEqual(self.project().iloc[1].Title, "White / M / Steel")
        for _, options in self.variants:
            options.append(("Finish", "Gloss"))
        with self.assertRaises(ValueError):
            self.plan()

    def test_export(self):
        facts = [dict(kind="variant", brand="Demo", model="A", ref=ref, options=pairs,
                      method="direct", id=ref, source="s") for ref, pairs in self.variants]
        report = dict(status="confirmed", decision=decision("confirmed", "Test", ["002", "003"]),
                      evidence=dict(brand="Demo", part="002", facts=facts, model="A", sources=[]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.xlsx"
            csv = path.with_suffix(".csv")
            mapping = path.with_suffix(".json")
            book = Workbook()
            book.active.append(list(self.frame.columns))
            book.active.append(list(self.frame.iloc[0]))
            book.save(path)
            with self.assertRaises(ValueError):
                export_family(path, report, csv)
            mapping.write_text('{"Price":"retail","Description":"parent"}')
            self.assertEqual(export_family(path, report, csv, mapping), 3)
            exported = pd.read_csv(csv, dtype=str, keep_default_na=False)
            self.assertEqual(exported.iloc[0].Action, "Re-Create")
            self.assertEqual(exported.iloc[0].SKU, "")
            self.assertEqual(list(exported.Action), ["Re-Create", "New Product", "New Product"])
            self.assertEqual(exported.iloc[1].Price, "0")
            self.assertEqual(exported.iloc[0].Description, "NA")
            self.assertEqual(export_family(path, {"status": "review"}, csv, mapping), 0)
