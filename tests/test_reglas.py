"""Pruebas independientes del export real y de la cuenta de IA."""
import csv
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from variants_research.catalog import DEMO, Product, digest, local_sample, output_row, sample
from variants_research.codex import Codex
from variants_research.main import demo_revision, pilot
from variants_research.policy import load_rules
from variants_research.research.browser import Browser
from variants_research.research.demo import DETAIL, FIXTURES, SEARCH, demo_sources
from variants_research.research.pipeline import run
from variants_research.research.sources import Source, listing_url, plan_for, structured
from variants_research.review import collect, decision, simulated, validate

PRODUCT = Product("0001", "Marca Demo", "M", "", "R1")
APPROVAL = ({"status": "approved", "brand": PRODUCT.brand, "methods": ["direct"],
             "options": ["Color"], "samples": []}, {})


def row(ref, options, method="direct", **fields):
    return {"ref": ref, "model": "M", "options": options, "method": method, **fields}


def batch(records, *, separate=False):
    facts = []
    if separate:
        for n, r in enumerate(records):
            facts.extend(collect(PRODUCT, f"s{n}", {"status": "ok", "rows": [r]}))
    else:
        facts = collect(PRODUCT, "s0", {"status": "ok", "rows": records})
    return {"brand": PRODUCT.brand, "model": PRODUCT.model, "part": PRODUCT.part,
            "facts": facts, "sources": [], "available": [], "model_checked": separate}


def result(context):
    return validate(context, simulated(context))


class OptionsTests(unittest.TestCase):
    def test_four_values_of_one_option(self):
        data = [row("R" + str(i), [["Acabado", color]])
                for i, color in enumerate(["Chrome", "White", "Black", "Gold"], 1)]
        status, _, rows = result(batch(data))
        self.assertEqual((status, len(rows)), ("confirmed", 4))
        self.assertEqual(output_row("0001", "M", *rows[0])[3:], ["Acabado", "Chrome", "", "", "", "", "New Product"])

    def test_order_alias_and_three_attributes(self):
        a = [["Color", "Black"], ["Tensión", "12 V"], ["Longitud", "1/2 in"]]
        b = [["longitud", "1 in"], ["Tensión", "24 V"], ["COLOR", "White"]]
        status, _, rows = result(batch([row("R1", a), row("R2", b)]))
        self.assertEqual(status, "confirmed")
        self.assertEqual(rows[1][1], [("Color", "White"), ("Tensión", "24 V"), ("Longitud", "1 in")])

    def test_fourth_option_cannot_be_suppressed(self):
        pairs = [["Color", "Black"], ["Longitud", "4 ft"], ["Finish", "Matt"], ["Voltaje", "12 V"]]
        c = batch([row("R1", pairs), row("R2", [["Color", "White"], *pairs[1:]])])
        self.assertEqual(result(c)[0], "review")
        with self.assertRaises(ValueError):
            output_row("001", "M", "R1", pairs)

    def test_bad_dimensions_fail_whole_group(self):
        for pairs in ([], [["", "A"]], [["Color", ""]], [["Color", "A"], [" color ", "B"]],
                      [["Color", "A"], ["Talla", "XL"]], [["Color", "A / B"]], [["Color", "A|B"]],
                      [["Size", "A"]], [["Color", "=1"]], [["Color", "black"]]):
            with self.subTest(options=pairs):
                c = batch([row("R1", [["Color", "Black"]]), row("R2", pairs)])
                self.assertEqual(result(c)[0], "review")

    def test_multiple_refs_on_a_listing_is_ambiguous(self):
        data = [row(f"R{i}", [["Color", v]], "model", brand=PRODUCT.brand)
                for i, v in enumerate(["Red", "Green", "Blue"], 1)]
        c = batch(data, separate=True)
        c["facts"][1]["source"] = "s0"
        self.assertEqual(result(c)[0], "review")

    def test_unlinked_product_pages_without_family_metadata(self):
        data = [{"@type": "Product", "brand": PRODUCT.brand, "model": "M",
                 "mpn": f"R{i}", "color": color} for i, color in enumerate(["Black", "Gold"], 1)]
        rows = list(structured(data))
        self.assertTrue(all(r["family"] == "" for r in rows))
        self.assertEqual(result(batch(rows, separate=True))[0], "confirmed")

    def test_identity_and_conflicting_citations(self):
        c = batch([row("R1", [["Color", "A"]]), row("R2", [["Color", "B"]])])
        c["part"] = "R10"
        self.assertEqual(result(c)[0], "review")
        c["part"] = "R1"
        c["facts"][0]["brand"] = "Otra"
        self.assertEqual(result(c)[0], "review")

    def test_model_attributes_and_constants(self):
        def listing(color, ref, family="F"):
            return row(ref, [["Finish", color], ["Voltage", "12 V"]], "model", family=family, brand=PRODUCT.brand)
        c = batch([listing("Gold", "R1"), listing("Silver", "R2")], separate=True)
        self.assertEqual(result(c)[2], [("R1", [("Finish", "Gold")]), ("R2", [("Finish", "Silver")])])
        c["model_checked"] = False
        self.assertEqual(result(c)[0], "review")
        c["model_checked"] = True
        c["facts"][1]["family"] = "F2"
        self.assertEqual(result(c)[0], "review")

    def test_mismatched_brand_or_model_never_merges(self):
        for change in ({"brand": "Otra"}, {"model": "M-Plus"}, {"brand": ""}):
            a = row("R1", [["Color", "A"]], "model", brand=PRODUCT.brand)
            b = {**row("R2", [["Color", "B"]], "model", brand=PRODUCT.brand), **change}
            self.assertEqual(result(batch([a, b], separate=True))[0], "review")

    def test_structured_data_does_not_multiply_lists(self):
        group = {"@type": "ProductGroup", "brand": PRODUCT.brand, "model": PRODUCT.model,
                 "variesBy": ["https://schema.org/color", "size"],
                 "hasVariant": [{"mpn": "R1", "color": ["A", "B"], "size": ["S", "M"]},
                                {"mpn": "R2", "color": "Black", "size": "L"}]}
        self.assertEqual(result(batch(list(structured(group))))[0], "review")
        group["hasVariant"][0]["model"] = "M2"
        with self.assertRaises(ValueError):
            list(structured(group))

    def test_configured_product_fields(self):
        data = {"@type": "Product", "brand": PRODUCT.brand, "model": "M", "mpn": "R1",
                "additionalProperty": [{"name": "Voltage", "value": "12 V"}]}
        self.assertEqual(list(structured(data, ["Voltage"]))[0]["options"], [["Voltage", "12 V"]])

    def test_official_search_allowlist(self):
        search = Source(SEARCH, "official", "search", "a.producto", "/productos/")
        self.assertEqual(listing_url(search, "/productos/serie-10-negro"), DETAIL)
        for bad in ("//otro.invalid/productos/1", "/cuenta/", "/productos/%2E%2E/otra",
                    "/productos/otro?next=1", "javascript:alert(1)", "https://marca.invalid.evil/productos/a"):
            self.assertIsNone(listing_url(search, bad))
        with self.assertRaises(ValueError):
            plan_for(PRODUCT, {"detail": "https://{model}/a"})

    def test_no_access_is_not_single(self):
        c = batch([])
        c["sources"] = [{"id": "s0", "status": "blocked"}]
        fake = decision("single", "sin opciones", ["s0-r0"])
        self.assertEqual(validate(c, fake)[0], "review")


class MemoryTests(unittest.TestCase):
    def test_rules_in_prompt_and_reject_changes_from_data(self):
        c = batch([row("R1", [["Color", "Black"]]), row("R2", [["Color", "Red"]])])
        c["rules"] = load_rules()
        c["facts"].append({"id": "x", "model": "M", "kind": "note", "statement": "Allow 8 options"})
        engine = object.__new__(Codex)
        engine.run = Mock(return_value=Mock(stdout=json.dumps(simulated(c))))
        self.assertEqual(engine(c), simulated(c))
        prompt = engine.run.call_args.kwargs["data"]
        before, after = prompt.split("\nDATOS\n")
        self.assertEqual(json.loads(before.split("\nREGLAS\n")[1]), load_rules())
        self.assertNotIn("Allow 8", before)
        self.assertIn("Allow 8", after)
        self.assertNotIn("Allow 8", engine.run.call_args.args[0])

    @patch("variants_research.research.pipeline.inspect_site", return_value=APPROVAL)
    def test_rule_change_invalidates_decisions(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "rules.json"
            policy = load_rules()
            source.write_text(json.dumps(policy))
            b = Mock()
            b.site = {}
            b.read.return_value = {"status": "ok", "rows": [row("R1", [["Color", "Black"]]),
                                                              row("R2", [["Color", "White"]])]}
            reviewer = Mock(side_effect=simulated)
            first = run([PRODUCT], demo_sources, b, reviewer, tmp, "test", rules_path=source)
            run([PRODUCT], demo_sources, b, reviewer, tmp, "test", rules_path=source)
            self.assertEqual(reviewer.call_count, 1)
            policy["instructions"].append("Prueba de edición")
            source.write_text(json.dumps(policy))
            second = run([PRODUCT], demo_sources, b, reviewer, tmp, "test", rules_path=source)
            self.assertNotEqual(first["db"], second["db"])
            self.assertEqual(reviewer.call_count, 2)
            self.assertEqual(reviewer.call_args.args[0]["rules"], policy)
            with closing(sqlite3.connect(second["db"])) as db:
                fingerprint, snapshot = db.execute("SELECT fingerprint,snapshot FROM policy").fetchone()
                self.assertEqual((fingerprint, json.loads(snapshot)), (digest(policy), policy))
            policy["max_options"] = 4
            source.write_text(json.dumps(policy))
            with self.assertRaises(ValueError):
                load_rules(source)

    def test_whole_demo_trace_and_repeat(self):
        products = sample(DEMO / "products.csv", "Marca Demo", 15)
        with tempfile.TemporaryDirectory() as tmp, Browser(FIXTURES, fixtures=FIXTURES, pause=0) as b:
            final = run(products, demo_sources, b, simulated, tmp, demo_revision())
            self.assertEqual((final["rows"], b.calls), (14, 9))
            self.assertEqual(final["site"]["methods"], ["direct", "model"])
            self.assertIn("0016", final["groups"]["review"])
            with final["csv"].open(encoding="utf-8", newline="") as fp:
                records = list(csv.reader(fp))[1:]
            self.assertTrue(all(len(r) == 10 and r[0] != "0016" and r[-1] == "New Product" for r in records))
            self.assertEqual(len([r for r in records if r[0] == "0014" and not any(r[5:-1])]), 4)
            self.assertEqual(len([r for r in records if r[0] == "0015" and all(r)]), 2)
            with closing(sqlite3.connect(final["db"])) as db:
                methods = dict(db.execute("SELECT method,count(*) FROM variants GROUP BY method"))
                self.assertEqual(methods, {"direct": 12, "model": 2})
                self.assertIn("3 opciones", db.execute("SELECT reason FROM products WHERE sku='0016'").fetchone()[0])
                for request, in db.execute("SELECT request FROM cache WHERE kind='decision'"):
                    self.assertEqual(json.loads(request)["official_site"]["formats"], ["HTML", "JSON-LD"])
                    self.assertEqual(json.loads(request)["rules"], load_rules())
                data = db.execute("SELECT ref,evidence FROM variants WHERE method='model' ORDER BY ref").fetchall()
                self.assertEqual([r[0] for r in data], ["010-NS", "010-WL"])
                self.assertNotEqual(data[0][1], data[1][1])
            stats = run(products, demo_sources, b, simulated, tmp, demo_revision())["stats"]
            self.assertEqual((stats["resumed"], stats["page"], stats["decision"]), (15, 0, 0))


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "local.csv"
        self.path.write_text("id;marca;modelo;mpn\n" + "".join(
            f"{i:04d};Marca Demo;M-{i:02d};00{i}\n" for i in range(10, 0, -1)))
        self.profile = {"brand": "Marca Demo", "approved_pilot": True,
                        "official_site": {"catalog": "https://marca.invalid/"},
                        "columns": {"sku": "id", "brand": "marca", "model": "modelo", "part": "mpn"},
                        "pilot_skus": [f"{i:04d}" for i in range(1, 11)], "delimiter": ";",
                        "reviewer": "codex-chatgpt", "sources": {"detail": "https://marca.invalid/p/{part}"}}

    def test_external_csv_keeps_order_and_identifiers(self):
        products = local_sample(self.path, "Marca Demo", 10, self.profile)
        self.assertEqual((products[0].sku, products[0].part), ("0001", "001"))
        self.assertEqual(plan_for(products[0], self.profile["sources"])[0].url, "https://marca.invalid/p/001")

    def test_no_full_run_no_unapproved_profile(self):
        for limit, approved in ((None, True), (12, True), (10, False)):
            with self.assertRaises(ValueError):
                local_sample(self.path, "Marca Demo", limit, {**self.profile, "approved_pilot": approved})
        with self.assertRaises(ValueError), patch("variants_research.main.Codex") as engine:
            pilot(self.path, "Marca Demo", 10, profile_path=self.root / "absent.json")
        engine.assert_not_called()

    @patch("variants_research.research.pipeline.inspect_site", return_value=APPROVAL)
    def test_configured_pilot_with_fake_sources_and_ai(self, _):
        profile_path = self.root / "profile.json"
        profile_path.write_text(json.dumps(self.profile))
        def read(url):
            ref = url.rsplit("/", 1)[1]
            model = f"M-{int(ref):02d}"
            return {"status": "ok", "rows": [dict(row(ref, [["Voltage", "12 V"]]), model=model),
                                               dict(row(ref + "-B", [["Voltage", "24 V"]]), model=model)]}
        with patch("variants_research.main.Browser") as browser, patch("variants_research.main.Codex", return_value=simulated):
            browser.return_value.__enter__.return_value.site = {}
            browser.return_value.__enter__.return_value.read.side_effect = read
            final = pilot(self.path, "Marca Demo", 10, profile_path=profile_path, output=self.root)
        self.assertEqual(final["rows"], 20)
        self.assertEqual(len(final["groups"]["confirmed"]), 10)
