"""Pruebas sin red del descubrimiento por nombre y sus límites."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from variants_research.catalog import Product
from variants_research.main import pilot
from variants_research.research.brand import inspect_brand, inspect_site
from variants_research.research.browser import Browser
from variants_research.research.demo import DETAIL, FIXTURES, SIBLING
from variants_research.research.discovery import discover, product_plan, verify
from variants_research.research.sources import public_url
from variants_research.review import simulated


def candidate():
    return dict(brand="Marca Demo", status="official", homepage="https://marca.invalid/",
                catalog="https://marca.invalid/", example=DETAIL,
                corroboration="https://industry.invalid/marca", reason="Referencia al fabricante")


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.engine = Mock(version="test")
        self.engine.request.return_value = candidate()

    def test_web_search_only_receives_brand_and_reuses_candidate(self):
        first = discover("Marca Demo", self.engine, self.root)
        second = discover("Marca Demo", self.engine, self.root)
        self.assertEqual(first, second)
        self.assertTrue(first["automatic"])
        self.engine.request.assert_called_once()
        self.assertTrue(self.engine.request.call_args.kwargs["search"])
        self.assertTrue(self.engine.request.call_args.args[0].endswith('"Marca Demo"'))

    def test_homonyms_stop_before_navigation(self):
        self.engine.request.return_value.update(status="review", reason="Homónimos")
        with patch("variants_research.research.brand.Browser") as browser, self.assertRaisesRegex(ValueError, "Homónimos"):
            inspect_brand("Marca Demo", self.engine, self.root)
        browser.assert_not_called()
        with closing(sqlite3.connect(self.root / "cache" / "discovery.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT status FROM discoveries").fetchone()[0], "review")

    def test_invalid_candidates(self):
        for change in [{"brand": "Otra"}, {"status": "reseller"}, {"reason": ""},
                       {"catalog": "https://otra.invalid/products"}, {"example": "http://marca.invalid/x"},
                       {"homepage": "https://127.0.0.1"}, {"corroboration": "https://news.marca.invalid"},
                       {"corroboration": ""}, {"example": "https://marca.invalid/"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify("Marca Demo", {**candidate(), **change})

    def test_private_addresses_denied(self):
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
            self.assertFalse(public_url("https://marca.invalid"))

    @patch("variants_research.research.brand.public_url", return_value=True)
    def test_verified_product_links_only(self, _):
        site = verify("Marca Demo", candidate())
        site["example"] = "https://marca.invalid/productos/inventado"
        with Browser(FIXTURES, fixtures=FIXTURES, pause=0, site=site) as b:
            report, _ = inspect_site(b, "Marca Demo", [])
            self.assertEqual(report["status"], "review")
            self.assertEqual(report["catalog_status"], "example_not_linked")
            self.assertEqual(b.calls, 1)

    def test_no_external_product_links(self):
        product = Product("0001", "Marca Demo", "Serie 10", "")
        links = [DETAIL, SIBLING, "https://otro.invalid/productos/serie-10"]
        plan = product_plan(product, verify(product.brand, candidate()), links)
        self.assertEqual([s.url for s in plan], [DETAIL, SIBLING])

    @patch("variants_research.research.brand.public_url", return_value=True)
    def test_full_brand_discovery_without_profile(self, _):
        def offline(urls, site):
            return Browser(urls, site=site, fixtures=FIXTURES, pause=0)
        with patch("variants_research.research.brand.Browser", side_effect=offline):
            report = inspect_brand("Marca Demo", self.engine, self.root)
        self.assertEqual(report["status"], "approved")
        self.assertEqual(report["methods"], ["direct", "model"])

    @patch("variants_research.research.brand.public_url", return_value=True)
    def test_pilot_without_domain(self, _):
        import json
        data = self.root / "csv.csv"
        data.write_text("id,marca,modelo\n" + "".join(
            f"{i},Marca Demo,M-{i:02d}\n" for i in range(1, 11)))
        profile = self.root / "profile.json"
        profile.write_text(json.dumps({"approved_pilot": True, "brand": "Marca Demo",
            "reviewer": "codex-chatgpt", "pilot_skus": [str(i) for i in range(1, 11)],
            "columns": {"brand": "marca", "sku": "id", "model": "modelo"}}))
        def offline(urls, site):
            return Browser(urls, site=site, fixtures={**FIXTURES, site["catalog"]: "search.html"}, pause=0)
        self.engine.side_effect = simulated
        with patch("variants_research.main.Codex", return_value=self.engine), patch("variants_research.main.Browser", side_effect=offline):
            result = pilot(data, "Marca Demo", 10, profile_path=profile, output=self.root)
        self.assertEqual(result["site"]["status"], "approved")
        self.assertEqual(result["groups"]["confirmed"], ["10"])
        self.assertEqual(result["rows"], 2)
        self.engine.request.assert_called_once()
