import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from variants_research.catalog import Product
from variants_research.research.browser import Browser
from variants_research.research.demo import DEMO_SITE, DETAIL, FIXTURES, demo_sources
from variants_research.research.pipeline import run
from variants_research.research.sources import Source
from variants_research.review import simulated


class BrandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.product = Product("0001", "Marca Demo", "M-01", "")

    def blocked(self, b, reason, planner=demo_sources):
        ai = Mock()
        with self.assertRaisesRegex(ValueError, reason):
            run([self.product], planner, b, ai, self.root, "brand")
        ai.assert_not_called()
        self.assertFalse(list(self.root.rglob("*.csv")))
        with closing(sqlite3.connect(next(self.root.rglob("estado.sqlite3")))) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 0)
            report = json.loads(db.execute("SELECT report FROM brand_validation").fetchone()[0])
            self.assertEqual(report["status"], "review")
            self.assertRegex(report["reason"], reason)

    def test_requires_site(self):
        with Browser([], fixtures={}) as browser:
            self.blocked(browser, "Falta configurar")
            self.assertEqual(browser.calls, 0)

    def test_wrong_domain(self):
        with Browser(FIXTURES, fixtures=FIXTURES) as browser:
            self.blocked(browser, "origen HTTPS", lambda p: [Source("https://otro.invalid/ficha")])
            self.assertEqual(browser.calls, 0)

    def test_brand_identity(self):
        self.product = Product("0001", "Otra marca", "M-01", "")
        with Browser(FIXTURES, fixtures=FIXTURES, pause=0) as browser:
            self.blocked(browser, "brand_mismatch")
            self.assertEqual(browser.calls, 1)

    def test_empty_catalog(self):
        site = dict(DEMO_SITE, product_selector="a.inexistente")
        with Browser(FIXTURES, fixtures=FIXTURES, pause=0, site=site) as browser:
            self.blocked(browser, "enlaces de producto")

    def test_unrecognized_layout(self):
        fixtures = {**FIXTURES, DETAIL: "search.html"}
        with Browser(fixtures, fixtures=fixtures, pause=0, site=DEMO_SITE) as browser:
            self.blocked(browser, "estructura de producto")

    def test_retry_then_resume_with_no_duplicate_reads(self):
        fixtures = {**FIXTURES, DEMO_SITE["catalog"]: "blocked.html"}
        with Browser(fixtures, fixtures=fixtures, pause=0, site=DEMO_SITE) as browser:
            self.blocked(browser, "challenge")
            fixtures.update(FIXTURES)
            result = run([self.product], demo_sources, browser, simulated, self.root, "brand")
            self.assertEqual(result["rows"], 2)
            self.assertEqual(browser.calls, 5)
            with closing(sqlite3.connect(result["db"])) as db:
                self.assertEqual(db.execute("SELECT status FROM brand_validation ORDER BY id").fetchall(),
                                 [("review",), ("approved",)])
            run([self.product], demo_sources, browser, simulated, self.root, "brand")
            self.assertEqual(browser.calls, 5)
