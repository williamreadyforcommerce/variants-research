"""Contrato de SKU: numeración, colisiones, conservación y familias ambiguas."""
import unittest

import pandas as pd

from tests.fixtures import parent, single
from variants_research.exports.actions import plan_actions, validate_plan
from variants_research.exports.inventory import inventory


def plan(rows, refs):
    frame = pd.DataFrame(rows)
    info = {**inventory(frame), "field_roles": {}}
    report = {"brand": "Marca", "model": "General", "key": "family",
              "variants": {ref: [["Color", "Old-" + ref]] for ref in refs}, "report": "proof"}
    return info, plan_actions(frame, info, [report])


class SKUTests(unittest.TestCase):
    def test_single_uses_base_and_records_previous_sku(self):
        source = [single(sku="APL123456")]
        info, (rows, lineage, _) = plan(source, ["001", "002", "003"])
        self.assertEqual([row["SKU"] for row in rows],
                         ["", "APL123456-V1", "APL123456-V2", "APL123456-V3"])
        self.assertEqual(lineage[0]["before"]["SKU"], "APL123456")
        self.assertEqual(rows[1]["Barcodes"], source[0]["Barcodes"])
        rows[1]["SKU"] = "APL999999-V1"
        with self.assertRaisesRegex(ValueError, "datos core"):
            validate_plan(source, rows, lineage, info)

    def test_parent_follows_both_styles_and_highest_number(self):
        for separator in ("-", "-V"):
            source = parent()
            source[1]["SKU"], source[2]["SKU"] = f"APL123456{separator}2", f"APL123456{separator}8"
            _, (rows, _, _) = plan(source, ["001", "002", "003", "004"])
            self.assertEqual([row["SKU"] for row in rows[1:]],
                             [f"APL123456{separator}{number}" for number in (2, 8, 9, 10)])

    def test_collision_in_other_product_is_reserved_and_repeat_is_identical(self):
        source = [single(), single("other", "999", "APL000001-V2")]
        _, first = plan(source, ["001", "002"])
        _, second = plan(source, ["001", "002"])
        self.assertEqual(first, second)
        self.assertEqual([row["SKU"] for row in first[0]][:3], ["", "APL000001-V1", "APL000001-V3"])

    def test_ambiguous_parent_remains_intact(self):
        for sku in ("APL999999-V2", "APL000001-2", "CUSTOM", ""):
            source = parent()
            source[2]["SKU"] = sku
            _, (rows, _, operations) = plan(source, ["001", "002", "003"])
            self.assertEqual(rows, source)
            self.assertEqual(operations[0]["status"], "review")

    def test_invalid_single_base_requires_review(self):
        for sku in ("APL12345", "APL1234567", "APL123456-V1", ""):
            source = [single(sku=sku)]
            _, (rows, _, operations) = plan(source, ["001", "002"])
            self.assertEqual(rows, source)
            self.assertEqual(operations[0]["status"], "review")


class TransferredSKUTests(unittest.TestCase):
    """Lo trasladado toma el SKU de su parent de destino; solo lo que no cambia de parent conserva el suyo."""

    def test_single_moved_to_an_existing_parent_continues_its_sequence(self):
        for separator in ("-", "-V"):
            with self.subTest(separator=separator):
                source = [*parent(), single("other", "003", "APL999999", Barcodes="000777")]
                source[1]["SKU"], source[2]["SKU"] = f"APL123456{separator}1", f"APL123456{separator}4"
                _, (rows, _, _) = plan(source, ("001", "002", "003"))
                moved = {row["Action"]: row for row in rows if row["Part Numbers"] == "003"}
                self.assertEqual(moved["Delete"], {**source[3], "Action": "Delete"})
                self.assertEqual((moved["New Product"]["SKU"], moved["New Product"]["Barcodes"]),
                                 (f"APL123456{separator}5", "000777"))
                self.assertEqual([row["SKU"] for row in rows[1:3]], [source[1]["SKU"], source[2]["SKU"]])

    def test_singles_joined_into_a_converted_one_follow_its_base_in_row_order(self):
        source = [single(sku="APL123456"), single("z", "009", "APL888888"), single("y", "003", "APL999999")]
        _, (rows, _, _) = plan(source, ("001", "003", "009", "002"))
        self.assertEqual([(row["Part Numbers"], row["SKU"]) for row in rows if row["Action"] == "New Product"],
                         [("001", "APL123456-V1"), ("009", "APL123456-V2"), ("003", "APL123456-V3"), ("002", "APL123456-V4")])

    def test_the_plan_is_rejected_if_a_moved_variant_keeps_another_sku(self):
        source = [*parent(), single("other", "003", "APL999999")]
        info, (rows, lineage, _) = plan(source, ("001", "002", "003"))
        next(row for row in rows if row["Part Numbers"] == "003" and row["Action"] == "New Product")["SKU"] = "APL999999"
        with self.assertRaisesRegex(ValueError, "parent de destino"):
            validate_plan(source, rows, lineage, info)

    def test_a_parent_without_a_clear_pattern_waits_for_review(self):
        source = [*parent(), single("other", "003", "APL999999")]
        source[1]["SKU"] = "CUSTOM"
        _, (rows, _, operations) = plan(source, ("001", "002", "003"))
        self.assertEqual([row["Action"] for row in rows], [""] * 4)
        self.assertIn("formato APL", operations[0]["reason"])
