import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from openpyxl import Workbook

from indexed import candidates
from review import simulated
from trial import Reader, read_one, research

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
