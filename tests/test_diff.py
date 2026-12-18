import contextlib
import io
import json
import os
import tempfile
import unittest

import hubspot_contact_doctor as doctor

HEADER = "Email,First Name,Contact owner,Company Name,Phone Number,Lifecycle Stage\n"


class DiffModeTest(unittest.TestCase):
    def test_diff_reports_added_removed_and_changed(self):
        old_csv = HEADER + (
            "alice@example.com,Alice,Ann,Acme,555-0100,lead\n"
            "bob@example.com,Bob,Ann,Acme,555-0101,lead\n"
        )
        new_csv = HEADER + (
            "alice@example.com,Alice,Ben,Acme,555-0100,lead\n"
            "carol@example.com,Carol,Ben,Acme,555-0102,lead\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            old_path = os.path.join(tmp, "old.csv")
            new_path = os.path.join(tmp, "new.csv")
            with open(old_path, "w", encoding="utf-8") as fh:
                fh.write(old_csv)
            with open(new_path, "w", encoding="utf-8") as fh:
                fh.write(new_csv)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = doctor.main([new_path, "--diff", old_path, "--json", "--today", "2026-12-17"])
        self.assertEqual(code, 0)
        diff = json.loads(out.getvalue())["diff"]
        self.assertEqual(diff["added"], ["carol@example.com"])
        self.assertEqual(diff["removed"], ["bob@example.com"])
        self.assertEqual(len(diff["changed"]), 1)
        self.assertEqual(diff["changed"][0]["contact"], "alice@example.com")
        self.assertIn(
            {"field": "owner", "from": "Ann", "to": "Ben"},
            diff["changed"][0]["changes"],
        )
        self.assertIsInstance(diff["health"]["delta"], int)


if __name__ == "__main__":
    unittest.main()
