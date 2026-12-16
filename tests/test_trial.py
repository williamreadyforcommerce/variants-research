import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from openpyxl import Workbook

from variants_research.research.indexed import candidates
from variants_research.research.trial import Reader, read_one, research
from variants_research.review import decision, simulated, validate

HOST = "https://demo.invalid"
SITE = {"catalog": HOST + "/catalog", "example": HOST + "/example"}
ITEM = {"SKU": "001", "Brands": "Demo", "Part Numbers": "002", "Title": "Test"}


def anchor(slug):
    return f'<a class="product-item-link" href="/{slug}">{slug}</a>'


def detail(title, ref, color):
    obj = dict(brand="Demo", model="Series", sku=ref, color=color)
    obj["@type"] = "Product"
    return (f'<meta property="og:type" content="product"><h1>{title}</h1>'
            f'<script type="application/ld+json">{json.dumps(obj)}</script>')


class TrialTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.browser = Mock(site=SITE, urls=set())
        self.reader = Reader(self.browser, db)

    def test_book(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "one.xlsx"
            book = Workbook()
            book.active.append(list(ITEM))
            book.active.append(list(ITEM.values()))
            book.save(path)
            self.assertEqual(read_one(path), ITEM)
            book.active["A2"] = "=1"
            book.save(path)
            with self.assertRaises(ValueError):
                read_one(path)
            book.active.append(list(ITEM.values()))
            book.save(path)
            with self.assertRaisesRegex(ValueError, "exactamente"):
                read_one(path)

    def test_stop_cached(self):
        self.browser.read.return_value = {"status": "blocked"}
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "blocked"):
                self.reader.get(SITE["catalog"])
        self.browser.read.assert_called_once()

    def test_temporary_stop_expires_but_block_is_preserved(self):
        db = self.reader.db
        db.execute("INSERT INTO stops(url,status,stamp) VALUES(?, 'temporary', datetime('now','-5 minutes'))",
                   (SITE["catalog"],))
        db.commit()
        self.browser.read.return_value = {"status": "ok", "html": "<h1>Recovered</h1>"}
        self.assertEqual(self.reader.get(SITE["catalog"]).h1.text, "Recovered")
        self.assertIsNone(db.execute("SELECT 1 FROM stops WHERE url=?", (SITE["catalog"],)).fetchone())

    def test_compare_listings_and_resume(self):
        pages = [anchor("example") + '<meta property="og:site_name" content="Demo">'
                 '<form role="search" action="/search"><input type="search" name="q"></form>',
                 detail("example", "000", "White"), anchor("a"), detail("a", "002", "Red"),
                 anchor("a") + anchor("b"), detail("b", "003", "Blue")]
        self.browser.read.side_effect = [dict(status="ok", html=h) for h in pages]
        engine = Mock(version="test", side_effect=simulated)
        for _ in range(2):
            report = {}
            reader = Reader(self.browser, self.reader.db)
            rows = research(reader, SITE, ITEM, engine, report)
            self.assertEqual([r[2] for r in rows], ["002", "003"])
        self.assertEqual(self.browser.read.call_count, 6)
        engine.assert_called_once()

    def test_mixed_tables(self):
        data = {"excerpt": "002 | 4-port hub\n003 | 8-port hub"}
        self.assertEqual(len(candidates(data, "002")), 2)
        self.assertFalse(candidates(data, "010"))
        data["excerpt"] += "\n004 | 9-port kit"
        self.assertFalse(candidates(data, "002"))

    def test_persistent_gap_and_cooldown(self):
        from unittest.mock import patch

        from variants_research.research.pacing import paced
        with tempfile.TemporaryDirectory() as temp, patch("variants_research.research.pacing.time") as clock:
            clock.time.return_value = 100
            visit = Mock(side_effect=[dict(status="ok"), dict(status="blocked", retry_after="90000")])
            for _ in range(2):
                paced(HOST, 1, visit, Path(temp))
            clock.sleep.assert_called_with(10)
            self.assertEqual(paced(HOST, 6, visit, Path(temp))["until"], 90100)
            self.assertEqual(visit.call_count, 2)

    def test_redirect_scope(self):
        for location in ("https://other.invalid/a", "/catalog", "/detail?token=1"):
            self.browser.read.return_value = dict(status="redirect", http=302, location=location)
            with self.assertRaises(ValueError):
                self.reader.get(SITE["catalog"])
        self.assertEqual(self.browser.read.call_count, 3)

    def test_redirect_cache(self):
        self.browser.read.side_effect = [dict(status="redirect", http=302, location="/item/#1=2"),
                                         dict(status="ok", html="<h1>Demo</h1>")]
        for _ in range(2):
            self.assertEqual(self.reader.get(SITE["catalog"]).h1.text, "Demo")
            self.assertEqual(self.reader.final_url, HOST + "/item/")
        self.assertEqual(self.browser.read.call_count, 2)

    def test_explicit_selection(self):
        from bs4 import BeautifulSoup

        from variants_research.research.trial import analyze
        options = [{"id": "a", "label": "Blue", "products": ["1"]},
                   {"id": "b", "label": "Red", "products": ["2"]}]
        cfg = dict(attributes={"5": dict(id="5", label="Color", options=options)},
                   index={"1": {"5": "a"}, "2": {"5": "b"}}, sku={"1": "001", "2": "002"},
                   productId="10", salesChannelCode="demo")

        def extract():
            html = ('<meta property="og:type" content="product"><h1>Test</h1>'
                    '<main><select name="super_attribute[5]"></select></main>'
                    f'<script>init({json.dumps(cfg)})</script>')
            return analyze(BeautifulSoup(html, "html.parser"), "Demo", "demo.invalid")[1]
        self.assertEqual(extract()[1]["options"], [["Color", "Red"]])
        options[0]["label"] = "20 LP/MP"
        facts = [dict(row, id=str(i), source="0", kind="variant") for i, row in enumerate(extract())]
        context = dict(brand="Demo", model="Test", part="001", facts=facts, available=[], sources=[])
        reply = decision("confirmed", "Selector", ["0", "1"])
        self.assertEqual(validate(context, reply)[0], "confirmed")
        for fact in facts:
            del fact["format"]
        self.assertEqual(validate(context, reply)[0], "review")
        cfg["index"]["2"]["5"] = "a"
        with self.assertRaises(ValueError):
            extract()
        cfg["attributes"] = {str(i): dict(label=name) for i, name in enumerate("ABCDEFGHI")}
        with self.assertRaisesRegex(ValueError, "9 opciones"):
            extract()
