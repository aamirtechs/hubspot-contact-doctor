# Changelog

## 1.0.0 - 2026-12-16

Initial release.

* Offline audit of one HubSpot contacts CSV export, one
  contact per row. Only the email column is required; header
  matching is case-insensitive and accepts the HubSpot export
  labels (First Name, Email, Phone Number, Company Name,
  Contact owner, Lifecycle Stage, Lead Status, Create Date,
  Last Activity Date, Original Source) as well as snake_case.
  A file with no email column is rejected with exit 2. Absent
  optional columns switch their checks off. The subscription
  column can be a status or an opt-out flag; the header
  decides how values are read.
* Staleness is judged as of the newest date in the file by
  default, printed in every report, with `--as-of` to
  override, so the same export always audits the same way.
* Errors: missing email, invalid email syntax, duplicate
  email after case folding, customer or evangelist with a
  new, open, attempted, unqualified or bad-timing lead
  status, subscriber who has unsubscribed or opted out, rows
  with more cells than the header.
* Warnings: obvious domain typos from a small built-in list
  (gmial.com, gmail.con, hotmial.com and similar, with the
  likely correction), same inbox after plus-tag stripping,
  duplicate contacts by phone and by name plus company,
  missing or placeholder name, company, owner and phone,
  invalid phone shape with international formats accepted,
  missing or unknown lifecycle stage (MQL and SQL accepted),
  unknown or missing lead status, subscriber being actively
  worked by sales, unqualified contact in a working stage,
  subscriber with no email, opted-out contact in the export,
  unknown subscription values, never-engaged contacts (no
  activity ever, at least `--never-engaged-days` old,
  default 30), stale contacts (no activity for at least
  `--stale-days`, default 180), role addresses with their
  share of the export, disposable domains from a small
  built-in list, free-mail address on a contact that also
  has a company with the free-mail share in the summary,
  bulk import smell (same-day same-source block), missing,
  invalid, future or out-of-order dates.
* Thresholds are inclusive: exactly 180 days stale and
  exactly 30 days old with no activity both count. A contact
  created inside the never-engaged window is too new to
  judge and is never flagged. Opted-out contacts skip the
  silence checks. A customer or evangelist is never a
  cleanup candidate, however stale the record.
* Report: contacts, health score (100 minus (100 times
  errors plus 20 times warnings) divided by contacts,
  floored at 0), as-of date and source, with-email,
  mailable, opted-out and customer counts, never-engaged,
  stale and duplicate counts, role and free-mail shares,
  disposable count, company, owner and phone coverage,
  cleanup candidates and estimated mailable after cleaning,
  by-lifecycle, by-source and top-domains breakdowns, top
  five fix codes, findings grouped by code with row,
  contact, message and fix hint.
* Flags: `--format text|json|csv`, `--json`, `--check`,
  `--strict`, `--fail-on error|warning|never`,
  `--stale-days`, `--never-engaged-days`, `--bulk-threshold`,
  `--as-of`, `--cleanup-out` with `--suppress-out` as an
  alias (writes cleanup candidates for human review, sends
  nothing, customers never included), `--verbose`,
  `--max-examples`, `--out`. Exit codes 0 clean at the fail
  level, 1 findings at or above it, 2 file or usage error.
* Samples: `samples/clean.csv` (8 contacts, health 100,
  exit 0), `samples/warnings-only.csv` (8 contacts, 0
  errors, 10 warnings, health 75, exit 0 by default and 1
  with `--strict`), `samples/sample.csv` (24 contacts, 5
  errors, 22 warnings, health 61, exit 1, 8 cleanup
  candidates, estimated mailable falling to 14 after
  cleaning).
* Judgment calls: customers are never cleanup candidates;
  duplicates are reported three ways (exact email is an
  error, plus-tag, phone and name-plus-company are warnings
  because each can be deliberate); free-mail is only flagged
  when a company is attached, so consumer subscribers are
  never flagged for their domain; unknown lifecycle and
  lead status values warn rather than error because HubSpot
  allows custom values; typo, disposable and free-mail lists
  are small and built in so nothing leaves the machine.
* Zero dependencies, Python 3.9 or newer. 121 tests.
