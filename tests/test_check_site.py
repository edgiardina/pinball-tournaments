import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_site  # noqa: E402


class DueTests(unittest.TestCase):
    CAT = [{"id": "a", "watch": []}, {"id": "b", "watch": ["https://b.org/"]},
           {"id": "c", "watch": []}, {"id": "d", "watch": []}]

    def test_due_lists_unsearched_and_stale_events_without_a_site(self):
        rec = {"c": {"at": "2026-12-01"}, "d": {"at": "2026-10-01"}}
        got = [e["id"] for e in check_site.due(self.CAT, rec, dt.date(2026, 12, 6))]
        self.assertEqual(got, ["a", "d"])


class RecordTests(unittest.TestCase):
    # Freshness is the nightly routine's gate (check_site.py due), not a test: a test that fails
    # as days pass would block every deploy. Here only the shape of the record is checked.
    def test_record_is_well_formed(self):
        if not check_site.RECORD.exists():
            self.skipTest("no record yet")
        ids = {e["id"] for e in check_site.load_catalog()}
        for eid, r in check_site.load_record().items():
            self.assertIn(eid, ids, f"site_search.json names an event that is not in the catalog: {eid}")
            dt.date.fromisoformat(r["at"])
            self.assertTrue(r.get("query", "").strip(), f"{eid}: a search must say what was searched")
            if r.get("found") is None:
                for u in r.get("tried", []):
                    self.assertTrue(u.startswith(("http://", "https://")), f"{eid}: {u}")
