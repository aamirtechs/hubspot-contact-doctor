import csv
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import hubspot_contact_doctor as doc

HEADER = ["First Name", "Last Name", "Email", "Phone Number",
          "Company Name", "Contact owner", "Lifecycle Stage",
          "Lead Status", "Create Date", "Last Activity Date",
          "Email subscription status", "Original Source"]
SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")
AS_OF = date(2026, 12, 10)


def base_row(**over):
    row = {h: "" for h in HEADER}
    row.update({
        "First Name": "Alice", "Last Name": "Anderson",
        "Email": "alice@acme.example.com",
        "Phone Number": "+1 415 555 0132",
        "Company Name": "Acme Ltd", "Contact owner": "Sarah Khan",
        "Lifecycle Stage": "Lead", "Lead Status": "Connected",
        "Create Date": "2026-06-01",
        "Last Activity Date": "2026-12-05",
        "Email subscription status": "Subscribed",
        "Original Source": "Organic Search",
    })
    row.update(over)
    return row


def write_csv(rows, header=HEADER):
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for r in rows:
            if isinstance(r, dict):
                writer.writerow([r.get(h, "") for h in header])
            else:
                writer.writerow(r)
    return path


def audit_rows(rows, header=HEADER, **opts):
    path = write_csv(rows, header)
    try:
        loaded, _, col_for, header_for = doc.load_rows(path)
    finally:
        os.unlink(path)
    full = {"as_of": AS_OF,
            "subscription_optout_flag":
                header_for.get("subscription")
                in doc.OPT_OUT_FLAG_HEADERS}
    for field in doc.FIELD_HEADERS:
        if field != "email":
            full["has_" + field + "_column"] = field in col_for
    full.update(opts)
    findings = doc.audit(loaded, full)
    return loaded, findings, full


def codes(findings):
    return [f.code for f in findings]


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = doc.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestEmailSyntax(unittest.TestCase):
    def test_valid_plain(self):
        self.assertIsNone(doc.email_problem("alice@example.com"))

    def test_valid_plus_addressing(self):
        self.assertIsNone(
            doc.email_problem("alice+shop@example.co.uk"))

    def test_missing_at(self):
        self.assertIsNotNone(doc.email_problem("not-an-email"))

    def test_two_ats(self):
        self.assertIsNotNone(doc.email_problem("a@b@example.com"))

    def test_blank(self):
        self.assertEqual(doc.email_problem(""), "blank")

    def test_consecutive_dots(self):
        self.assertIsNotNone(doc.email_problem("a..b@example.com"))

    def test_local_starts_with_dot(self):
        self.assertIsNotNone(doc.email_problem(".alice@example.com"))

    def test_no_tld(self):
        self.assertIsNotNone(doc.email_problem("alice@localhost"))

    def test_numeric_tld(self):
        self.assertIsNotNone(doc.email_problem("alice@example.123"))

    def test_too_long(self):
        self.assertIsNotNone(
            doc.email_problem("a" * 250 + "@example.com"))

    def test_normalized_strips_plus_and_case(self):
        self.assertEqual(
            doc.normalized_email("Alice+Shop@Example.COM"),
            "alice@example.com")

    def test_normalized_keeps_plus_when_asked(self):
        self.assertEqual(
            doc.normalized_email("Alice+Shop@Example.COM",
                                 strip_plus=False),
            "alice+shop@example.com")


class TestPhone(unittest.TestCase):
    def test_us_format(self):
        self.assertIsNone(doc.phone_problem("+1 (415) 555-0132"))

    def test_uk_format(self):
        self.assertIsNone(doc.phone_problem("+44 20 7946 0958"))

    def test_too_short(self):
        self.assertIn("3 digits", doc.phone_problem("123"))

    def test_too_long(self):
        self.assertIsNotNone(doc.phone_problem("+" + "1" * 16))

    def test_letters_rejected(self):
        self.assertIsNotNone(doc.phone_problem("call-me-maybe"))

    def test_blank_is_not_a_problem(self):
        self.assertIsNone(doc.phone_problem(""))

    def test_normalized_strips_us_country_code(self):
        self.assertEqual(
            doc.normalized_phone("+1 (415) 555-0132"),
            doc.normalized_phone("415.555.0132"))


class TestParsing(unittest.TestCase):
    def test_iso_date(self):
        self.assertEqual(doc.parse_date("2026-12-10"),
                         date(2026, 12, 10))

    def test_iso_datetime_with_z(self):
        self.assertEqual(doc.parse_date("2026-12-10T09:30:00Z"),
                         date(2026, 12, 10))

    def test_us_date(self):
        self.assertEqual(doc.parse_date("12/10/2026"),
                         date(2026, 12, 10))

    def test_long_date(self):
        self.assertEqual(doc.parse_date("Dec 10, 2026"),
                         date(2026, 12, 10))

    def test_epoch_seconds(self):
        self.assertEqual(doc.parse_date("1765411200"),
                         date(2025, 12, 11))

    def test_epoch_milliseconds(self):
        self.assertEqual(doc.parse_date("1765411200000"),
                         date(2025, 12, 11))

    def test_garbage_date(self):
        self.assertIsNone(doc.parse_date("not-a-date"))

    def test_blank_date(self):
        self.assertIsNone(doc.parse_date(""))

    def test_subscription_status_values(self):
        self.assertEqual(doc.parse_subscription("Subscribed"), "in")
        self.assertEqual(doc.parse_subscription("Unsubscribed"),
                         "out")
        self.assertEqual(doc.parse_subscription("Opted out"), "out")

    def test_subscription_optout_flag_true_means_out(self):
        self.assertEqual(
            doc.parse_subscription("true", opt_out_flag=True), "out")
        self.assertEqual(
            doc.parse_subscription("false", opt_out_flag=True), "in")

    def test_subscription_unknown(self):
        self.assertIsNone(doc.parse_subscription("maybe"))

    def test_normalize_value_folds_separators(self):
        self.assertEqual(
            doc.normalize_value("Marketing-Qualified_Lead"),
            "marketing qualified lead")


class TestCleanRow(unittest.TestCase):
    def test_base_row_is_clean(self):
        _, findings, _ = audit_rows([base_row()])
        self.assertEqual(findings, [])


class TestEmailChecks(unittest.TestCase):
    def test_missing_email_is_error(self):
        _, findings, _ = audit_rows([base_row(Email="")])
        self.assertIn("missing_email", codes(findings))
        self.assertEqual(findings[0].severity, "error")

    def test_invalid_email_is_error(self):
        _, findings, _ = audit_rows([base_row(Email="nope")])
        self.assertIn("invalid_email", codes(findings))

    def test_domain_typo_warns_with_correction(self):
        _, findings, _ = audit_rows(
            [base_row(Email="bob@gmail.con")])
        typo = [f for f in findings if f.code == "domain_typo"]
        self.assertEqual(len(typo), 1)
        self.assertIn("gmail.com", typo[0].message)

    def test_gmial_typo(self):
        _, findings, _ = audit_rows(
            [base_row(Email="bob@gmial.com")])
        self.assertIn("domain_typo", codes(findings))

    def test_disposable_domain(self):
        _, findings, _ = audit_rows(
            [base_row(Email="judy@mailinator.com")])
        self.assertIn("disposable_domain", codes(findings))

    def test_role_address(self):
        _, findings, _ = audit_rows(
            [base_row(Email="info@acme.example.com")])
        self.assertIn("role_address", codes(findings))

    def test_sales_role_address(self):
        _, findings, _ = audit_rows(
            [base_row(Email="sales@acme.example.com")])
        self.assertIn("role_address", codes(findings))

    def test_free_mail_with_company_warns(self):
        _, findings, _ = audit_rows(
            [base_row(Email="mia@gmail.com")])
        self.assertIn("free_mail_company_contact", codes(findings))

    def test_free_mail_without_company_is_fine(self):
        _, findings, _ = audit_rows(
            [base_row(Email="mia@gmail.com",
                      **{"Company Name": ""})])
        self.assertNotIn("free_mail_company_contact",
                         codes(findings))
        self.assertIn("missing_company", codes(findings))

    def test_subscriber_no_email(self):
        _, findings, _ = audit_rows(
            [base_row(Email="", **{"Lifecycle Stage": "Subscriber",
                                   "Lead Status": "New"})])
        self.assertIn("subscriber_no_email", codes(findings))


class TestDuplicates(unittest.TestCase):
    def test_exact_duplicate_is_error(self):
        rows = [base_row(),
                base_row(Email="ALICE@acme.example.com",
                         **{"Phone Number": "+1 415 555 9999"})]
        _, findings, _ = audit_rows(rows)
        dup = [f for f in findings if f.code == "duplicate_email"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0].severity, "error")
        self.assertEqual(dup[0].row, 3)

    def test_plus_tag_duplicate_is_warning(self):
        rows = [base_row(Email="dave+shop@delta.example.com",
                         **{"First Name": "Dave",
                            "Last Name": "Shop",
                            "Company Name": "Delta Co"}),
                base_row(Email="dave@delta.example.com",
                         **{"First Name": "Dave",
                            "Last Name": "Doe",
                            "Company Name": "Delta Co",
                            "Phone Number": "+1 415 555 9999"})]
        _, findings, _ = audit_rows(rows)
        self.assertIn("duplicate_plus_tag", codes(findings))
        self.assertNotIn("duplicate_email", codes(findings))

    def test_duplicate_phone(self):
        rows = [base_row(),
                base_row(Email="peter@acme.example.com",
                         **{"First Name": "Peter",
                            "Last Name": "Park",
                            "Phone Number": "+1 (415) 555-0132"})]
        _, findings, _ = audit_rows(rows)
        self.assertIn("duplicate_phone", codes(findings))

    def test_same_email_same_phone_is_not_phone_duplicate(self):
        rows = [base_row(), base_row()]
        _, findings, _ = audit_rows(rows)
        self.assertIn("duplicate_email", codes(findings))
        self.assertNotIn("duplicate_phone", codes(findings))

    def test_short_phones_do_not_collide(self):
        rows = [base_row(**{"Phone Number": "123"}),
                base_row(Email="bob@beta.example.com",
                         **{"First Name": "Bob",
                            "Last Name": "Brown",
                            "Company Name": "Beta Ltd",
                            "Phone Number": "123"})]
        _, findings, _ = audit_rows(rows)
        self.assertNotIn("duplicate_phone", codes(findings))
        self.assertEqual(codes(findings).count("invalid_phone"), 2)

    def test_probable_duplicate_name_company(self):
        rows = [base_row(),
                base_row(Email="a.anderson@acme.example.com",
                         **{"Phone Number": "+1 415 555 9999"})]
        _, findings, _ = audit_rows(rows)
        self.assertIn("probable_duplicate", codes(findings))

    def test_same_name_different_company_is_fine(self):
        rows = [base_row(),
                base_row(Email="alice@beta.example.com",
                         **{"Company Name": "Beta Ltd",
                            "Phone Number": "+1 415 555 9999"})]
        _, findings, _ = audit_rows(rows)
        self.assertEqual(findings, [])


class TestMissingFields(unittest.TestCase):
    def test_missing_name(self):
        _, findings, _ = audit_rows(
            [base_row(**{"First Name": "", "Last Name": ""})])
        self.assertIn("missing_name", codes(findings))

    def test_first_name_only_is_a_name(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Last Name": ""})])
        self.assertNotIn("missing_name", codes(findings))

    def test_placeholder_name(self):
        _, findings, _ = audit_rows(
            [base_row(**{"First Name": "Test", "Last Name": ""})])
        self.assertIn("placeholder_name", codes(findings))

    def test_missing_company(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Company Name": ""})])
        self.assertIn("missing_company", codes(findings))

    def test_placeholder_company(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Company Name": "Unknown"})])
        self.assertIn("placeholder_company", codes(findings))

    def test_missing_owner(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Contact owner": ""})])
        self.assertIn("missing_owner", codes(findings))

    def test_missing_phone(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Phone Number": ""})])
        self.assertIn("missing_phone", codes(findings))

    def test_invalid_phone(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Phone Number": "123"})])
        self.assertIn("invalid_phone", codes(findings))

    def test_absent_columns_switch_checks_off(self):
        header = ["Email"]
        _, findings, _ = audit_rows(
            [{"Email": "alice@acme.example.com"}], header=header)
        self.assertEqual(findings, [])


class TestLifecycleAndLeadStatus(unittest.TestCase):
    def test_customer_with_new_lead_status_is_error(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Customer",
                         "Lead Status": "New"})])
        found = [f for f in findings
                 if f.code == "customer_lead_contradiction"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "error")

    def test_evangelist_unqualified_is_error(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Evangelist",
                         "Lead Status": "Unqualified"})])
        self.assertIn("customer_lead_contradiction",
                      codes(findings))

    def test_customer_connected_is_fine(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Customer"})])
        self.assertEqual(findings, [])

    def test_customer_blank_lead_status_is_fine(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Customer",
                         "Lead Status": ""})])
        self.assertEqual(findings, [])

    def test_subscriber_actively_worked_warns(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Subscriber"})])
        self.assertIn("subscriber_active_lead", codes(findings))

    def test_subscriber_new_is_fine(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Subscriber",
                         "Lead Status": "New"})])
        self.assertEqual(findings, [])

    def test_unqualified_working_lead_warns(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lead Status": "Unqualified"})])
        self.assertIn("unqualified_working_lead", codes(findings))

    def test_missing_lifecycle(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": ""})])
        self.assertIn("missing_lifecycle", codes(findings))

    def test_unknown_lifecycle(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Partner"})])
        self.assertIn("unknown_lifecycle", codes(findings))

    def test_mql_abbreviation_accepted(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "MQL"})])
        self.assertEqual(findings, [])

    def test_sql_abbreviation_accepted(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "SQL",
                         "Lead Status": "In Progress"})])
        self.assertEqual(findings, [])

    def test_unknown_lead_status(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lead Status": "Hot"})])
        self.assertIn("unknown_lead_status", codes(findings))

    def test_missing_lead_status_for_lead(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lead Status": ""})])
        self.assertIn("missing_lead_status", codes(findings))

    def test_missing_lead_status_for_subscriber_is_fine(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Subscriber",
                         "Lead Status": ""})])
        self.assertEqual(findings, [])


class TestSubscription(unittest.TestCase):
    def test_opted_out_lead_warns(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Email subscription status":
                         "Unsubscribed"})])
        self.assertIn("opted_out_contact", codes(findings))

    def test_subscriber_opted_out_is_error(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Lifecycle Stage": "Subscriber",
                         "Lead Status": "New",
                         "Email subscription status":
                         "Unsubscribed"})])
        found = [f for f in findings
                 if f.code == "subscriber_opted_out"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "error")

    def test_unknown_subscription_value(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Email subscription status": "maybe"})])
        self.assertIn("unknown_subscription_value", codes(findings))

    def test_optout_flag_column(self):
        header = ["Email", "Marketing emails opt out"]
        rows = [{"Email": "alice@acme.example.com",
                 "Marketing emails opt out": "true"}]
        _, findings, _ = audit_rows(rows, header=header)
        self.assertIn("opted_out_contact", codes(findings))

    def test_optout_flag_false_is_clean(self):
        header = ["Email", "Marketing emails opt out"]
        rows = [{"Email": "alice@acme.example.com",
                 "Marketing emails opt out": "false"}]
        _, findings, _ = audit_rows(rows, header=header)
        self.assertEqual(findings, [])


class TestDatesAndEngagement(unittest.TestCase):
    def test_never_engaged_old_contact(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": "2026-01-15",
                         "Last Activity Date": ""})])
        self.assertIn("never_engaged", codes(findings))

    def test_new_contact_no_activity_not_judged(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": "2026-12-01",
                         "Last Activity Date": ""})])
        self.assertNotIn("never_engaged", codes(findings))

    def test_never_engaged_exact_threshold_counts(self):
        # Created exactly 30 days before the as-of date.
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": "2026-11-10",
                         "Last Activity Date": ""})])
        self.assertIn("never_engaged", codes(findings))

    def test_never_engaged_days_flag(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": "2026-11-20",
                         "Last Activity Date": ""})],
            never_engaged_days=10)
        self.assertIn("never_engaged", codes(findings))

    def test_stale_contact(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Last Activity Date": "2026-04-01"})])
        self.assertIn("stale_contact", codes(findings))

    def test_stale_exact_threshold_counts(self):
        # Exactly 180 days before 2026-12-10.
        _, findings, _ = audit_rows(
            [base_row(**{"Last Activity Date": "2026-06-13"})])
        self.assertIn("stale_contact", codes(findings))

    def test_just_inside_stale_window_is_fine(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Last Activity Date": "2026-06-14"})])
        self.assertNotIn("stale_contact", codes(findings))

    def test_stale_days_flag(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Last Activity Date": "2026-11-01"})],
            stale_days=30)
        self.assertIn("stale_contact", codes(findings))

    def test_opted_out_not_also_stale(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Last Activity Date": "2026-01-01",
                         "Email subscription status":
                         "Unsubscribed"})])
        self.assertIn("opted_out_contact", codes(findings))
        self.assertNotIn("stale_contact", codes(findings))

    def test_invalid_date(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": "not-a-date"})])
        self.assertIn("invalid_date", codes(findings))

    def test_future_date(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Last Activity Date": "2027-01-05"})])
        self.assertIn("future_date", codes(findings))

    def test_missing_create_date(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": ""})])
        self.assertIn("missing_create_date", codes(findings))

    def test_activity_before_create(self):
        _, findings, _ = audit_rows(
            [base_row(**{"Create Date": "2026-06-01",
                         "Last Activity Date": "2026-05-01"})])
        self.assertIn("activity_before_create", codes(findings))

    def test_as_of_defaults_to_newest_date(self):
        rows = [base_row(**{"Last Activity Date": "2026-12-10"})]
        loaded, findings, _ = audit_rows(rows, as_of=None)
        self.assertEqual(loaded[0]["_as_of"], date(2026, 12, 10))
        self.assertEqual(loaded[0]["_as_of_source"],
                         "newest date in file")


class TestBulkImport(unittest.TestCase):
    def test_bulk_block_flagged_once(self):
        rows = []
        for i in range(12):
            rows.append(base_row(
                Email="user%d@co%d.example.com" % (i, i),
                **{"First Name": "User%d" % i,
                   "Last Name": "Test%d" % i,
                   "Company Name": "Co %d" % i,
                   "Phone Number": "+1 415 555 01%02d" % i,
                   "Create Date": "2026-08-01",
                   "Original Source": "Import"}))
        _, findings, _ = audit_rows(rows)
        self.assertEqual(codes(findings).count("bulk_import_smell"),
                         1)

    def test_small_block_not_flagged(self):
        rows = [base_row(),
                base_row(Email="bob@beta.example.com",
                         **{"First Name": "Bob",
                            "Last Name": "Brown",
                            "Company Name": "Beta Ltd",
                            "Phone Number": "+1 415 555 9999"})]
        _, findings, _ = audit_rows(rows)
        self.assertNotIn("bulk_import_smell", codes(findings))


class TestCleanupCandidates(unittest.TestCase):
    def test_customer_never_a_candidate(self):
        rows = [base_row(**{"Lifecycle Stage": "Customer",
                            "Last Activity Date": "2025-01-01"})]
        loaded, findings, _ = audit_rows(rows)
        self.assertIn("stale_contact", codes(findings))
        self.assertEqual(doc.cleanup_candidates(loaded, findings),
                         [])

    def test_stale_lead_is_a_candidate(self):
        rows = [base_row(**{"Last Activity Date": "2025-01-01"})]
        loaded, findings, _ = audit_rows(rows)
        candidates = doc.cleanup_candidates(loaded, findings)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["codes"], ["stale_contact"])

    def test_missing_email_not_a_candidate(self):
        rows = [base_row(Email="")]
        loaded, findings, _ = audit_rows(rows)
        self.assertEqual(doc.cleanup_candidates(loaded, findings),
                         [])


class TestLoadRows(unittest.TestCase):
    def test_hubspot_headers_recognised(self):
        path = write_csv([base_row()])
        try:
            rows, header, col_for, header_for = doc.load_rows(path)
        finally:
            os.unlink(path)
        for field in ("email", "first_name", "company", "owner",
                      "lifecycle", "lead_status", "created",
                      "last_activity", "subscription", "source"):
            self.assertIn(field, col_for)

    def test_snake_case_headers_recognised(self):
        header = ["email", "first_name", "last_name", "phone",
                  "company_name", "contact_owner",
                  "lifecycle_stage", "lead_status", "create_date",
                  "last_activity_date"]
        rows = [{"email": "alice@acme.example.com",
                 "first_name": "Alice", "last_name": "Anderson",
                 "phone": "+1 415 555 0132",
                 "company_name": "Acme Ltd",
                 "contact_owner": "Sarah Khan",
                 "lifecycle_stage": "Lead",
                 "lead_status": "Connected",
                 "create_date": "2026-06-01",
                 "last_activity_date": "2026-12-05"}]
        _, findings, _ = audit_rows(rows, header=header)
        self.assertEqual(findings, [])

    def test_missing_email_column_rejected(self):
        path = write_csv([{"Name": "Alice"}], header=["Name"])
        try:
            with self.assertRaises(doc.UsageError):
                doc.load_rows(path)
        finally:
            os.unlink(path)

    def test_empty_file_rejected(self):
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            with self.assertRaises(doc.UsageError):
                doc.load_rows(path)
        finally:
            os.unlink(path)

    def test_blank_rows_skipped(self):
        path = write_csv([base_row(), [""] * len(HEADER),
                          base_row(
                              Email="bob@beta.example.com",
                              **{"First Name": "Bob",
                                 "Last Name": "Brown",
                                 "Company Name": "Beta Ltd",
                                 "Phone Number":
                                 "+1 415 555 9999"})])
        try:
            rows, _, _, _ = doc.load_rows(path)
        finally:
            os.unlink(path)
        self.assertEqual(len(rows), 2)

    def test_extra_cells_flagged(self):
        path = write_csv(
            [["alice@acme.example.com", "extra", "cells"]],
            header=["Email"])
        try:
            rows, _, col_for, header_for = doc.load_rows(path)
        finally:
            os.unlink(path)
        findings = doc.audit(rows, {"as_of": AS_OF})
        self.assertIn("bad_row", codes(findings))


class TestSummaryAndCli(unittest.TestCase):
    def test_clean_sample(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "clean.csv")])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)
        self.assertIn("Contacts: 8", out)

    def test_warnings_only_sample(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "warnings-only.csv")])
        self.assertEqual(code, 0)
        self.assertIn("Errors: 0  Warnings: 10", out)
        self.assertIn("Health score: 75/100", out)

    def test_warnings_only_strict_fails(self):
        code, _, _ = run_main(
            [os.path.join(SAMPLES, "warnings-only.csv"),
             "--strict"])
        self.assertEqual(code, 1)

    def test_sample_counts(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv")])
        self.assertEqual(code, 1)
        self.assertIn("Contacts: 24", out)
        self.assertIn("Errors: 5  Warnings: 22", out)
        self.assertIn("Health score: 61/100", out)
        self.assertIn("Cleanup candidates: 8", out)

    def test_json_output(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv"), "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "hubspot-contact-doctor")
        self.assertEqual(payload["summary"]["contacts"], 24)
        self.assertEqual(len(payload["findings"]), 27)

    def test_csv_format(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv"),
             "--format", "csv"])
        self.assertEqual(code, 1)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0],
                         "severity,code,row,contact,message,fix")
        self.assertEqual(len(lines), 28)

    def test_fail_on_never(self):
        code, _, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv"),
             "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_fail_on_warning(self):
        code, _, _ = run_main(
            [os.path.join(SAMPLES, "warnings-only.csv"),
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_check_flag(self):
        code, _, _ = run_main(
            [os.path.join(SAMPLES, "clean.csv"), "--check"])
        self.assertEqual(code, 0)
        code, _, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv"), "--check"])
        self.assertEqual(code, 1)

    def test_missing_file_exit_2(self):
        code, _, err = run_main(["/nonexistent/contacts.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_not_a_hubspot_export_exit_2(self):
        path = write_csv([{"Name": "Alice"}], header=["Name"])
        try:
            code, _, err = run_main([path])
        finally:
            os.unlink(path)
        self.assertEqual(code, 2)
        self.assertIn("HubSpot", err)

    def test_cleanup_out_written(self):
        fd, out_path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            code, _, _ = run_main(
                [os.path.join(SAMPLES, "sample.csv"),
                 "--cleanup-out", out_path])
            self.assertEqual(code, 1)
            with open(out_path, encoding="utf-8") as fh:
                content = fh.read()
        finally:
            os.unlink(out_path)
        self.assertIn("email,row,reasons", content)
        self.assertIn("bob@gmial.com", content)
        self.assertNotIn("alice@acme.example.com", content)

    def test_suppress_out_alias(self):
        fd, out_path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            code, _, _ = run_main(
                [os.path.join(SAMPLES, "sample.csv"),
                 "--suppress-out", out_path])
            self.assertEqual(code, 1)
            with open(out_path, encoding="utf-8") as fh:
                self.assertIn("frank@zeta.example.com", fh.read())
        finally:
            os.unlink(out_path)

    def test_out_file_written(self):
        fd, out_path = tempfile.mkstemp(suffix=".txt")
        os.close(fd)
        try:
            code, out, _ = run_main(
                [os.path.join(SAMPLES, "clean.csv"),
                 "--out", out_path])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            with open(out_path, encoding="utf-8") as fh:
                self.assertIn("Health score: 100/100", fh.read())
        finally:
            os.unlink(out_path)

    def test_as_of_flag_changes_staleness(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "clean.csv"),
             "--as-of", "2027-12-31"])
        self.assertIn("As of: 2027-12-31 (--as-of flag)", out)
        self.assertIn("Stale: 8", out)

    def test_stale_days_flag_via_cli(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "clean.csv"),
             "--stale-days", "3"])
        self.assertIn("Stale window: 3 days", out)

    def test_max_examples_limits_findings(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv"),
             "--max-examples", "0"])
        self.assertIn("and 1 more", out)

    def test_verbose_shows_all(self):
        code, out, _ = run_main(
            [os.path.join(SAMPLES, "sample.csv"), "--verbose"])
        self.assertNotIn("use --verbose", out)

    def test_health_score_formula(self):
        rows = [base_row(), base_row(Email="bad",
                                     **{"First Name": "Bad",
                                        "Last Name": "Row",
                                        "Company Name": "Bad Co",
                                        "Phone Number":
                                        "+1 415 555 9999"})]
        loaded, findings, opts = audit_rows(rows)
        summary = doc.summarize(loaded, findings, opts)
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["health_score"], 50)


if __name__ == "__main__":
    unittest.main()
