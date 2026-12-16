"""Entregas disjuntas sin romper families/traslados y enlaces separados por referencia."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from tests.fixtures import parent, single
from variants_research.exports.delivery import prepare_deliveries
from variants_research.exports.information import annotate_sources, links, without_links
from variants_research.exports.inventory import inventory
from variants_research.exports.tables import REPORTED, proposal_table, read_table


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def deliver(self, case_status="researched", *, outcome="", complete=True, blocked=(), missing_url=False, unchanged=False):
        source = parent()
        source.append(single("pending", "999", "APL999999"))
        frame = pd.DataFrame(source)
        info = inventory(frame)
        rows = [{**row, "Status": case_status if i < 3 else "pending", "Status Detail": "Una nota",
                 "Information source": "" if missing_url else "https://official.invalid/product"}
                for i, row in enumerate(source)]
        # Una fila original Delete y su alta de destino pertenecen al mismo caso.
        lineage = [{"source_index": i, "role": "original"} for i in range(4)]
        if unchanged:
            for row in rows[:3]:
                row["Action"] = "No Change"
        else:
            rows[1]["Action"] = "Delete"
            rows.append({**rows[1], "Action": "New Product"})
            lineage.append({"source_index": None, "copied_from_index": 1, "role": "new_child"})
        cases = {"family": {"slugs": ["family"], "Status": case_status, "can_validate": complete,
                            "outcome": outcome},
                 "pending": {"slugs": ["pending"], "Status": "pending", "can_validate": False,
                             "outcome": ""}}
        ledger = {"products": {"family": {"case_id": "family"}, "pending": {"case_id": "pending"}}}
        staged, summary = prepare_deliveries(proposal_table(rows, frame.columns), lineage, info, ledger,
                                            cases, self.folder, blocked=blocked)
        for temporary, path in staged:
            temporary.replace(path)
        return summary, read_table(self.folder / "resultados_completos.csv"), read_table(self.folder / "requieren_revision.csv")

    def test_direct_result_includes_all_actions_and_excludes_unresearched(self):
        summary, complete, review = self.deliver()
        self.assertEqual((len(complete), len(review), summary["unresearched_rows_excluded"]), (4, 0, 1))
        self.assertIn("Delete", complete["Action"].tolist())
        self.assertIn("New Product", complete["Action"].tolist())
        self.assertNotIn("Status", complete.columns)
        self.assertNotIn("Status Detail", complete.columns)
        self.assertIn("Information source", complete.columns)
        self.assertIn("Status Detail", review.columns)

    def test_incomplete_not_found_rejected_and_missing_url_stay_in_review(self):
        for options in ({"complete": False}, {"case_status": "not_found"},
                        {"case_status": "rejected"}, {"missing_url": True}, {"blocked": ["family"]}):
            with self.subTest(options=options):
                _, complete, review = self.deliver(**options)
                self.assertEqual((len(complete), len(review)), (0, 4))

    def test_group_confirmed_by_the_ai_is_complete_without_approval(self):
        _, complete, review = self.deliver(outcome="grouping_reviewed", unchanged=True)
        self.assertEqual((len(complete), len(review)), (3, 0))

    def test_split_proposed_by_the_ai_requires_a_decision(self):
        _, complete, review = self.deliver(outcome="grouping_reviewed")
        self.assertEqual((len(complete), len(review)), (0, 4))
        self.assertIn("revisar", review.iloc[0]["Status Detail"])
        _, complete, review = self.deliver(case_status="validated", outcome="grouping_reviewed")
        self.assertEqual((len(complete), len(review)), (4, 0))

    def test_donor_and_destination_are_not_separated_when_one_requires_review(self):
        source = [*parent(), single("donor", "003", "APL999999")]
        info = inventory(pd.DataFrame(source))
        rows = [{**row, "Status": "researched", "Status Detail": "",
                 "Information source": "https://official.invalid/product"} for row in source]
        rows[3]["Action"] = "Delete"
        rows.append({**rows[3], "Slug": "family", "Brands": "", "Action": "New Product"})
        lineage = [{"source_index": i, "role": "original"} for i in range(4)]
        lineage.append({"source_index": None, "copied_from_index": 3, "role": "new_child"})
        case = {"slugs": ["family", "donor"], "Status": "researched", "can_validate": True, "outcome": ""}
        ledger = {"products": {slug: {"case_id": "transfer"} for slug in case["slugs"]}}
        _, summary = prepare_deliveries(proposal_table(rows, source[0].keys()), lineage, info, ledger,
                                        {"transfer": case}, self.folder, blocked=["donor"])
        self.assertEqual((summary["complete"]["rows"], summary["review"]["rows"]), (0, 5))

    def test_sources_follow_variant_evidence_and_parent_collects_child_links(self):
        source = parent()
        output = [dict(row) for row in source]
        evidence = {"sources": [{"id": "a", "url": "https://official.invalid/one"},
                                {"id": "b", "url": "https://official.invalid/two"}],
                    "facts": [{"ref": "001", "source": "a"}, {"ref": "002", "source": "b"}]}
        proof = self.folder / "proof.json"
        proof.write_text(json.dumps({"evidence": evidence}), encoding="utf-8")
        annotate_sources(output, source, inventory(pd.DataFrame(source)), self.folder,
                         [{"brand": "Marca", "report": str(proof)}])
        self.assertEqual(output[1]["Information source"], "https://official.invalid/one")
        self.assertEqual(output[2]["Information source"], "https://official.invalid/two")
        self.assertEqual(output[0]["Information source"].splitlines(),
                         ["https://official.invalid/one", "https://official.invalid/two"])

    def test_not_found_keeps_search_url_and_note_has_no_url(self):
        source = [single()]
        (self.folder / "pendientes_ia.json").write_text(json.dumps({"0": {
            "slug": "one", "page": "https://official.invalid/search?q=001", "outcome": "not_found"}}))
        annotate_sources(source, source, inventory(pd.DataFrame(source)), self.folder, [])
        self.assertEqual(source[0]["Information source"], "https://official.invalid/search?q=001")
        self.assertEqual(without_links("Pendiente. https://official.invalid/search?q=001"), "Pendiente.")
        self.assertIn("Information source", REPORTED)
        self.assertEqual(links("https://[invalid"), [])
        proof = self.folder / "blocked.json"
        proof.write_text(json.dumps({"visits": [{"url": "https://official.invalid/blocked"}]}))
        (self.folder / "pendientes_ia.json").write_text(json.dumps({"0": {
            "slug": "one", "report": str(proof), "reason": "blocked"}}))
        annotate_sources(source, source, inventory(pd.DataFrame(source)), self.folder, [])
        self.assertEqual(source[0]["Information source"], "https://official.invalid/blocked")
