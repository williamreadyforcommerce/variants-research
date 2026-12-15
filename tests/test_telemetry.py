"""Contadores observados y fallos/interrupciones, sin consultas a red ni estimar tokens."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from variants_research.codex import Codex
from variants_research.research.browser import Browser
from variants_research.telemetry import Run, count, event, latest


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_nested_counters_aggregate_once_and_record_duration(self):
        with Run(self.root, "pilot") as outer:
            with Run(self.root / "child", "product") as child:
                count("references_reused")
                with event("ai_request", search=True):
                    pass
        data = json.loads(outer.path.read_text(encoding="utf-8"))
        self.assertEqual(data["counts"]["ai_request_started"], 1)
        self.assertEqual(data["counts"]["ai_web_search_requests"], 1)
        self.assertEqual(data["counts"]["references_reused"], 1)
        self.assertEqual(data["children"], [str(child.path)])
        self.assertGreaterEqual(data["elapsed_seconds"], 0)
        self.assertIsNone(data["tokens"])

    def test_real_codex_adapter_counts_request_without_recording_prompt(self):
        engine = object.__new__(Codex)
        engine.run = Mock(return_value=SimpleNamespace(stdout="{}"))
        with Run(self.root, "test") as run:
            self.assertEqual(engine.request("SECRET PROMPT", {}), {})
        text = run.path.read_text(encoding="utf-8")
        self.assertNotIn("SECRET", text)
        self.assertEqual(json.loads(text)["counts"]["ai_request_completed"], 1)

    def test_failure_and_interruption_remain_persisted(self):
        with self.assertRaises(KeyboardInterrupt):
            with Run(self.root, "test") as run:
                with event("ai_request"):
                    raise KeyboardInterrupt()
        data = json.loads(run.path.read_text(encoding="utf-8"))
        self.assertEqual(data["state"], "interrupted")
        self.assertEqual(data["counts"]["ai_request_failed"], 1)
        self.assertNotIn("ai_request_completed", data["counts"])

    def test_page_attempt_block_and_rate_limit_are_observed_separately(self):
        browser = Browser([])
        with patch.object(browser, "_visit", return_value={"status": "blocked", "http": 429}):
            with Run(self.root, "test") as run:
                browser._attempt("https://example.invalid/product")
        counts = json.loads(run.path.read_text(encoding="utf-8"))["counts"]
        self.assertEqual(counts["page_visit_started"], 1)
        self.assertEqual(counts["blocks"], 1)
        self.assertEqual(counts["rate_limits"], 1)

    def test_latest_filters_file_without_summing_parent_and_child(self):
        with Run(self.root, "one", file="one.xlsx"):
            pass
        with Run(self.root, "two", file="two.xlsx"):
            pass
        data = latest(self.root, file="one.xlsx")
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["kind"], "one")
