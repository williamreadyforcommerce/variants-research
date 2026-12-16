"""Visitas reales de Chromium contra un servidor local; nunca a Internet."""
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from variants_research.research.browser import Browser
from variants_research.research.pacing import MIN_GAP, paced

PAGES = {"/item": (200, "<h1>Pieza</h1><img src='/img'><iframe src='/other'></iframe><script src='/js'></script>"),
         "/error": (500, "<h1>Error</h1>"), "/denied": (403, "<h1>No</h1>"), "/move": (302, "")}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append((self.path, dict(self.headers)))
        status, body = PAGES.get(self.path, (200, "otra"))
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.send_header("Set-Cookie", "visita=1; Path=/")
        if status == 302:
            self.send_header("Location", "/item")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_):
        pass


class RealBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.seen = []
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.host = f"http://127.0.0.1:{cls.server.server_port}"
        cls.browser = Browser([], site={"catalog": cls.host}, parser=lambda page: {"status": "ok", "html": page.content()})

    @classmethod
    def tearDownClass(cls):
        cls.browser.__exit__()
        cls.server.shutdown()
        cls.server.server_close()

    def visit(self, path):
        self.server.seen.clear()
        return self.browser._visit(self.host + path)

    def test_the_request_leaves_from_chromium_and_loads_only_the_document(self):
        self.assertIn("Pieza", self.visit("/item")["html"])
        self.assertEqual([path for path, _ in self.server.seen], ["/item"])
        # Cabeceras que escribe la red del propio navegador, no un cliente HTTP auxiliar.
        self.assertEqual(self.server.seen[0][1]["Sec-Fetch-Mode"], "navigate")

    def test_redirect_is_reported_and_never_followed(self):
        self.assertEqual(self.visit("/move"), {"status": "redirect", "http": 302, "location": "/item"})
        self.assertEqual([path for path, _ in self.server.seen], ["/move"])

    def test_server_error_is_temporary_and_denial_is_a_block(self):
        self.assertEqual(self.visit("/error"), {"status": "temporary", "http": 500})
        self.assertEqual(self.visit("/denied")["status"], "blocked")

    def test_the_session_is_kept_between_pages(self):
        self.visit("/item")
        self.visit("/item")
        self.assertIn("visita=1", self.server.seen[0][1].get("Cookie", ""))


class PacingTests(unittest.TestCase):
    def waits(self, *results, seconds=1):
        """Esperas antes de cada visita, con un reloj simulado."""
        now, slept = [1000.0], []

        def sleep(value):
            slept.append(value)
            now[0] += value

        def visit():
            now[0] += seconds
            return {"status": queue.pop(0)}

        queue = list(results)
        with tempfile.TemporaryDirectory() as temp, patch("variants_research.research.pacing.time") as clock:
            clock.time.side_effect = lambda: now[0]
            clock.sleep.side_effect = sleep
            for _ in results:
                paced("https://demo.invalid/a", 0, visit, Path(temp))
        return slept[1:]

    def test_ten_seconds_between_visits(self):
        self.assertEqual(MIN_GAP, 10)
        self.assertEqual(self.waits("ok", "ok"), [10])

    def test_each_consecutive_failure_waits_longer_and_success_resets_it(self):
        self.assertEqual(self.waits(*["temporary"] * 4, "ok", "ok"), [30, 120, 300, 300, 10])

    def test_a_slow_site_gets_more_rest(self):
        self.assertEqual(self.waits("ok", "ok", seconds=20), [40])

    def test_previous_pacing_file_keeps_its_block(self):
        with tempfile.TemporaryDirectory() as temp:
            visit = Mock(return_value={"status": "blocked"})
            paced("https://demo.invalid/a", 0, visit, Path(temp))
            path = next(Path(temp).glob("*.db"))
            with closing(sqlite3.connect(path)) as db, db:
                last, until = db.execute("SELECT last,until FROM timing").fetchone()
                db.execute("DROP TABLE timing")
                db.execute("CREATE TABLE timing(last REAL, until REAL)")
                db.execute("INSERT INTO timing VALUES(?,?)", (last, until))
            self.assertEqual(paced("https://demo.invalid/a", 0, visit, Path(temp))["status"], "cooldown")
            visit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
