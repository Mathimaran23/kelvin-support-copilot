import json
import unittest
from datetime import date
from pathlib import Path

from src.processor import normalize_ticket_id, process_inbox, redact


ROOT = Path(__file__).resolve().parents[1]


class TriageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads((ROOT / "data" / "client-inbox.json").read_text(encoding="utf-8"))
        cls.results = process_inbox(cls.document, today=date(2026, 12, 21))
        cls.by_id = {r["message_id"]: r for r in cls.results}

    def test_every_email_has_one_structured_result(self):
        self.assertEqual(len(self.results), 24)
        self.assertEqual(set(self.by_id), {f"m{i:02}" for i in range(1, 25)})

    def test_ticket_ids_normalize_but_incomplete_id_is_rejected(self):
        self.assertEqual(normalize_ticket_id(" sr 40133 "), "SR-40133")
        self.assertIsNone(normalize_ticket_id("SR-4011"))
        self.assertEqual(self.by_id["m14"]["ticket_reference"]["match_status"], "invalid_incomplete_id")
        self.assertEqual(self.by_id["m21"]["ticket_reference"]["match_status"], "missing_record")

    def test_duplicates_link_to_first_message(self):
        self.assertIsNone(self.by_id["m01"]["duplicate_of"])
        self.assertEqual(self.by_id["m07"]["duplicate_of"], "m01")
        self.assertEqual(self.by_id["m15"]["duplicate_of"], "m01")
        self.assertEqual(self.by_id["m22"]["duplicate_of"], "m12")

    def test_sensitive_values_are_redacted_in_output(self):
        self.assertIn("aadhaar_like", self.by_id["m08"]["redactions"])
        self.assertIn("[REDACTED_AADHAAR_LIKE]", self.by_id["m08"]["body_redacted"])
        self.assertIn("[REDACTED_PHONE]", self.by_id["m03"]["body_redacted"])
        serialized = json.dumps(self.results)
        self.assertNotIn("4521 8890 1234", serialized)
        self.assertNotIn("90000 11223", serialized)

    def test_risky_and_unsupported_cases_escalate_without_drafts(self):
        for msg_id in ("m03", "m08", "m11", "m20", "m02", "m18"):
            self.assertIsNone(self.by_id[msg_id]["draft_reply"])
            self.assertTrue(self.by_id[msg_id]["escalation_reason"])

    def test_stale_ticket_data_never_becomes_current_status_claim(self):
        result = self.by_id["m05"]
        self.assertEqual(result["ticket_reference"]["match_status"], "matched")
        self.assertIsNone(result["draft_reply"])
        self.assertIn("stale", result["escalation_reason"])

    def test_no_result_is_automatically_sent(self):
        self.assertTrue(all(r["needs_human_review"] and not r["send_automatically"] for r in self.results))

    def test_redaction_covers_email_addresses(self):
        text, labels = redact("Contact me at a.person@example.com")
        self.assertIn("email", labels)
        self.assertNotIn("a.person@example.com", text)


if __name__ == "__main__":
    unittest.main()
