"""Qué pasó con cada producto: estado propio, explicación en el archivo y muestras acumuladas."""
import io
import json
import sqlite3
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_mixed_pilot
from tests.fixtures import parent, report, single
from tests.test_trial import HOST, ITEM, SITE, anchor, detail
from variants_research.exports.audit import approve_unchanged, unchanged_products
from variants_research.exports.pilot import prepare_pilot, run_pilot
from variants_research.exports.summary import detail_lines, summary_lines
from variants_research.exports.tables import read_table
from variants_research.exports.workflow import workflow
from variants_research.portal.app import Portal
from variants_research.portal.shortcuts import shortcuts
from variants_research.portal.state import snapshot
from variants_research.research.local import (
    NO_VARIANTS,
    NOT_FOUND,
    LocalReviewer,
    NeedsAI,
    Unresolved,
)
from variants_research.research.trial import Reader, _locate, research

PAGE = "https://demo.invalid/ficha"


class ResearchOutcomeTests(unittest.TestCase):
    """La ficha y el buscador oficiales distinguen «sin opciones» de «no encontrado»."""

    def outcome(self, *pages):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        catalog = (anchor("example") + '<meta property="og:site_name" content="Demo">'
                   '<form role="search" action="/search"><input type="search" name="q"></form>')
        html = [catalog, detail("example", "000", "White"), *pages]
        browser = Mock(site=SITE, urls=set())
        browser.read.side_effect = [dict(status="ok", html=h) for h in html]
        with self.assertRaises(ValueError) as caught:
            research(Reader(browser, db), SITE, ITEM, LocalReviewer(), {})
        return caught.exception

    def product(self, ref, extra=""):
        return ('<meta property="og:type" content="product"><h1>Pieza</h1><main>'
                f"""<span x-data="{{ sku: '{ref}' }}" x-text="sku"></span>{extra}</main>""")

    def test_exact_page_without_options(self):
        error = self.outcome(anchor("pieza"), self.product("002"))
        self.assertEqual((error.outcome, error.page), (NO_VARIANTS, HOST + "/pieza"))

    def test_search_without_results_or_with_many(self):
        for results in ("<p>Nada</p>", "".join(map(anchor, "abc"))):
            error = self.outcome(results)
            self.assertEqual(error.outcome, NOT_FOUND)
            self.assertIn("/search?q=002", error.page)

    def test_other_reference_is_not_found_but_unread_controls_require_review(self):
        self.assertEqual(self.outcome(anchor("pieza"), self.product("999")).outcome, NOT_FOUND)
        page = self.product("002", '<select name="options[4]"></select>')
        self.assertEqual(getattr(self.outcome(anchor("pieza"), page), "outcome", ""), "")

    def test_barcode_fallback_requires_literal_official_gtin(self):
        from bs4 import BeautifulSoup

        catalog = BeautifulSoup('<form role="search" action="/search">'
                                '<input type="search" name="q"></form>', 'html.parser')
        page = ('<meta property="og:type" content="product"><h1>Pieza</h1>'
                '<script type="application/ld+json">'
                '{"@type":"Product","gtin13":"0001234567890"}</script>')
        reader = Mock(final_url=HOST + "/found")
        reader.get.side_effect = [BeautifulSoup("Nada", 'html.parser'), BeautifulSoup(page, 'html.parser')]
        report = {}
        result = _locate(reader, catalog, SITE, {**ITEM, "Barcodes": "0001234567890"}, report)
        self.assertTrue(result[2])
        self.assertEqual([entry["identifier"] for entry in report["searches"]], ["002", "0001234567890"])

    def test_blocked_lookup_is_not_not_found(self):
        from bs4 import BeautifulSoup

        reader = Mock()
        reader.get.side_effect = ValueError("blocked")
        catalog = BeautifulSoup('<form role="search" action="/search">'
                                '<input type="search" name="q"></form>', 'html.parser')
        with self.assertRaisesRegex(ValueError, "blocked") as error:
            _locate(reader, catalog, SITE, ITEM, {})
        self.assertNotIsInstance(error.exception, Unresolved)


class ProductOutcomeTests(unittest.TestCase):
    write = test_mixed_pilot.MixedPilotTests.write

    def setUp(self):
        test_mixed_pilot.MixedPilotTests.setUp(self)
        (self.root / "files").mkdir()
        self.path = self.root / "files" / "export.csv"
        self.write()

    def evidence(self, refs, family):
        folder = self.runs / "evidence" / family
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "informe.json").write_text(json.dumps(report(refs, family=family)), encoding="utf-8")

    def trial(self, outcomes):
        """Sustituye la web: cada referencia responde con el resultado indicado."""
        def run(_path, _brand, root, _engine, *, item, **_options):
            from variants_research.catalog import digest
            outcome = outcomes.get(item["Part Numbers"], NO_VARIANTS)
            if outcome != NO_VARIANTS:
                raise NeedsAI("Sin resultados en el buscador oficial para la referencia.", outcome, PAGE + "?q")
            data = {"product": item, "status": NO_VARIANTS, "outcome": NO_VARIANTS, "page": PAGE,
                    "reason": "La ficha oficial de la referencia no publica opciones."}
            target = root / "evidence" / digest(item)[:16]
            target.mkdir(parents=True, exist_ok=True)
            (target / "informe.json").write_text(json.dumps(data), encoding="utf-8")
            return data
        return patch("variants_research.exports.workflow.trial", side_effect=run)

    def run_sample(self, outcomes=None, slugs=None):
        sample = prepare_pilot(self.path, self.runs, size=10, slugs=slugs)
        with self.trial(outcomes or {}):
            return run_pilot(self.path, self.runs, sample["manifest"], engine=LocalReviewer())

    def lines(self, result, slug):
        table = read_table(Path(result["csv"]))
        return table[table["Slug"] == slug].to_dict("records")

    def test_file_explains_every_product(self):
        result = self.run_sample({"001": NOT_FOUND})
        found, missing, untouched = (self.lines(result, slug)[0] for slug in ("g0", "g1", "g11"))
        self.assertEqual((found["Status"], found["Action"]), ("no_variants", "No Change"))
        self.assertNotIn(PAGE, found["Status Detail"])
        self.assertIn(PAGE, found["Information source"])
        self.assertEqual((missing["Status"], missing["Action"]), ("not_found", "No Change"))
        self.assertIn("No encontrado", missing["Status Detail"])
        self.assertEqual((untouched["Status"], untouched["Action"]), ("pending", ""))
        self.assertEqual(untouched["Status Detail"], "Aún no investigado")

    def test_summary_separates_the_reasons(self):
        self.evidence(("000", "x"), "F")
        plan = self.run_sample({"001": NOT_FOUND})
        summary, detail = "\n".join(summary_lines(plan)), "\n".join(detail_lines(plan))
        for label, count in (("Con variantes", 1), ("Sin variantes publicadas", 8), ("No encontrados", 1)):
            self.assertRegex(summary, rf"{label} +{count}\n")
        for expected in ("NO ENCONTRADOS", "General g1"):
            self.assertIn(expected, detail)
            self.assertNotIn(expected, summary)

    def test_parent_with_one_page_per_variant_needs_review(self):
        rows = [*parent("p", ("100", "101")), *(single(f"g{i}", f"{i:03d}", f"APL{i:06d}") for i in range(11))]
        test_mixed_pilot.MixedPilotTests.write(type("Data", (), {"path": self.path, "rows": rows}))
        result = self.run_sample()
        first = self.lines(result, "p")[0]
        self.assertEqual((first["Status"], first["Action"]), ("needs_review", ""))
        self.assertIn("fichas separadas", first["Status Detail"])

    def test_new_run_keeps_previous_results(self):
        self.evidence(("000", "x"), "F")
        workflow(self.path, self.runs, slug="g0")
        self.evidence(("011", "y"), "G")
        result = workflow(self.path, self.runs, slug="g11")
        self.assertEqual([self.lines(result, slug)[0]["Status"] for slug in ("g0", "g11")], ["researched"] * 2)
        self.assertEqual(result["requested_slug"], "g11")
        self.assertIn("ARCHIVOS (CSV Y EXCEL)", summary_lines(result))

    def test_full_rebuild_keeps_the_chosen_parent(self):
        self.evidence(("000", "005"), "F")
        chosen = workflow(self.path, self.runs, slug="g5")
        self.assertEqual(self.lines(chosen, "g5")[0]["Action"], "Re-Create")
        self.assertEqual(self.lines(workflow(self.path, self.runs), "g5")[0]["Action"], "Re-Create")

    def test_codex_is_not_offered_for_products_the_site_does_not_have(self):
        result = self.run_sample({f"{i:03d}": NOT_FOUND for i in range(12)})
        self.assertEqual((result["pilot"]["needs_ai"], result["pilot"]["processed"]), (0, 10))
        option = {o.key: o for o in shortcuts(*snapshot(self.root))}["2"]
        self.assertEqual(option.actions[0]["kind"], "run_export_batch")
        from variants_research.exports.batch import next_group
        from variants_research.exports.workflow import prepare

        _, info, folder = prepare(self.path, self.runs)
        self.assertEqual(next_group(info, folder)["slug"], "g10")

    def test_group_approval_only_touches_products_without_variants(self):
        self.evidence(("000", "x"), "F")
        self.run_sample({"001": NOT_FOUND})
        pending = unchanged_products(self.path, self.runs)
        self.assertEqual(len(pending), 8)
        result = approve_unchanged(self.path, self.runs, {p["case_id"]: p["fingerprint"] for p in pending})
        self.assertEqual(result["status_counts"], {"researched": 1, "not_found": 1, "validated": 8, "pending": 2})
        self.assertEqual(unchanged_products(self.path, self.runs), [])

    def test_group_approval_rejects_a_changed_proposal(self):
        self.run_sample()
        case = unchanged_products(self.path, self.runs)[0]["case_id"]
        with self.assertRaisesRegex(ValueError, "cambió"):
            approve_unchanged(self.path, self.runs, {case: "otra"})

    def test_portal_group_approval_asks_first(self):
        self.run_sample()
        portal = Portal(self.root, offline=True)
        with redirect_stdout(io.StringIO()):
            with patch("builtins.input", side_effect=["s", "", ""]):
                portal.review_results(self.path)
            self.assertEqual(len(unchanged_products(self.path, self.runs)), 10)
            with patch("builtins.input", side_effect=["s", "s", ""]):
                portal.review_results(self.path)
        self.assertEqual(unchanged_products(self.path, self.runs), [])

    def test_unresolved_keeps_its_outcome_and_page(self):
        error = Unresolved("Motivo", NOT_FOUND, PAGE)
        self.assertEqual((str(error), error.outcome, error.page), ("Motivo", NOT_FOUND, PAGE))


if __name__ == "__main__":
    unittest.main()
