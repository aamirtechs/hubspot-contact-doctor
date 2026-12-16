# hubspot-contact-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/hubspot-contact-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/hubspot-contact-doctor/issues)

A zero-dependency Python CLI that audits a HubSpot contacts
CSV export offline. HubSpot will happily store a contact with
a typo domain, no owner, no company, a customer still marked
as a new lead, and an unsubscribed subscriber, and nobody
notices until a sequence bounces, a rep works the wrong list,
or the marketing contacts bill arrives. Paid enrichment and
verification services check mailboxes online. This tool does
the offline half they skip: duplicates, ownership, lifecycle
hygiene, consent leakage and staleness, before the next send
or import.

It runs on your own machine, in CI, or inside an agency
script, with no account, no API key and no network.
No contact data leaves the machine, which matters when the
file is your whole CRM.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install hubspot-contact-doctor
```

Or run it straight from the source checkout:

```bash
python3 hubspot_contact_doctor.py samples/sample.csv
```

## Input

One contact per row. The only required column is `email`.
Optional columns the checks use when present: `first_name`,
`last_name`, `phone`, `company`, `owner`, `lifecycle_stage`,
`lead_status`, `create_date`, `last_activity_date`,
`email_subscription_status`, `original_source`.

Header matching is case-insensitive and accepts the HubSpot
export labels too, for example `First Name`, `Email`,
`Phone Number`, `Company Name`, `Contact owner`,
`Lifecycle Stage`, `Lead Status`, `Create Date`,
`Last Activity Date` and `Original Source`. The subscription
column can be a status (`Subscribed` or `Unsubscribed`) or an
opt-out flag (`Marketing emails opt out` with true or false);
the header decides how the values are read. An optional
column that is absent entirely switches its checks off
instead of flagging every row.

Staleness is judged as of the newest date in the file by
default, so the same export always audits the same way.
`--as-of YYYY-MM-DD` overrides it, and the report always
prints which date and source it used.

## Usage

```bash
# Audit a contacts export (exit 1 if any error is found)
python3 hubspot_contact_doctor.py contacts-export.csv

# CI gate: fail on warnings too
python3 hubspot_contact_doctor.py export.csv --strict

# A 90 day stale window instead of the default 180
python3 hubspot_contact_doctor.py export.csv --stale-days 90

# Write cleanup candidates for human review (sends nothing)
python3 hubspot_contact_doctor.py export.csv --cleanup-out cleanup.csv

# Machine-readable findings for a fixing spreadsheet
python3 hubspot_contact_doctor.py export.csv --format csv --out findings.csv
python3 hubspot_contact_doctor.py export.csv --json
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | HubSpot contacts CSV path |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--stale-days DAYS` | `180` | Days with no activity before a contact is stale; exactly this many counts |
| `--never-engaged-days DAYS` | `30` | Minimum contact age before no activity ever counts as never engaged, so a contact created yesterday is not judged yet |
| `--bulk-threshold N` | `10` | Same-day same-source contacts needed to flag a bulk import smell, when they are also at least 20 percent of the export |
| `--as-of YYYY-MM-DD` | newest date in file | Judge staleness as of this date |
| `--cleanup-out FILE` | none | Write cleanup candidates (email, row, reasons) to this CSV; nothing is sent anywhere and customers are never included. `--suppress-out` is accepted as an alias |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `3` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing file,
or no email column, so the file is not a HubSpot contacts
export).

## Example

Real output from the bundled messy sample
(`samples/sample.csv`, 24 contacts):

```text
hubspot-contact-doctor 1.0.0
Contacts: 24
Health score: 61/100
Errors: 5  Warnings: 22
As of: 2026-12-10 (newest date in file)  Stale window: 180 days  Never-engaged minimum age: 30 days

With email: 23  Mailable: 20  Opted out: 2  Customers: 2
Never engaged: 1  Stale: 1  Duplicate findings: 3
Role addresses: 1 (4.2 percent)  Disposable domains: 1  Free-mail addresses: 1 (4.2 percent)
With company: 23  With owner: 23  With phone: 23

Cleanup candidates: 8
Estimated mailable after cleaning: 14 (26.3 percent lower)
Customers and evangelists are never cleanup candidates, however stale the record.

By lifecycle stage:
  lead: 18
  subscriber: 3
  customer: 2
  (blank or unknown): 1

By source:
  Organic Search: 7
  Referrals: 4
  Social Media: 4
  Paid Search: 3
  Direct Traffic: 3
  Email Marketing: 3

Top domains:
  acme.example.com: 2
  (none): 2
  gamma.example.com: 2
  delta.example.com: 2
  gmial.com: 1

Top fixes:
  invalid_email x1
  domain_typo x1
  duplicate_email x1
  duplicate_plus_tag x1
  opted_out_contact x1
```

Every finding then prints with its row, the contact, what
is wrong, and a fix hint. The sample exits 1. Its 8 cleanup
candidates are the invalid address, the gmial.com typo, the
exact duplicate, the opted-out lead, the unsubscribed
subscriber, the never-engaged contact, the stale contact
and the disposable domain. The customer whose lead status
still says New is an error to fix in place, not a cleanup
candidate, and customers are never put on the cleanup list
however stale the record looks.

The other bundled samples:

* `samples/clean.csv`: 8 contacts, 0 errors, 0 warnings,
  health 100/100, exit 0. It covers a customer, an
  evangelist, an opportunity, MQL and SQL stages, a
  subscriber, and international phone numbers, all with
  owner, company and recent activity.
* `samples/warnings-only.csv`: 8 contacts, 0 errors,
  10 warnings (a missing phone, a gmail.con typo, a role
  address with no name, a disposable domain, a stale
  contact, a never-engaged contact, a free-mail address on
  a company contact, and a contact with no company or
  owner), health 75/100, exit 0 by default and exit 1 with
  `--strict`.

## What it checks

Errors:

* `missing_email`: a contact with no address, which cannot
  be mailed or matched to a company by domain.
* `invalid_email`: address syntax that cannot be a real
  mailbox (missing or doubled @, spaces, consecutive dots,
  implausible top level domain). Syntax only; this tool
  never claims a mailbox exists.
* `duplicate_email`: the same address again after case
  folding, so `CAROL@gamma.example.com` and
  `carol@gamma.example.com` are one person counted twice.
* `customer_lead_contradiction`: lifecycle stage customer
  or evangelist with lead status new, open, attempted to
  contact, unqualified or bad timing. A paying customer
  worked like a cold prospect, and counted wrong in
  pipeline reports.
* `subscriber_opted_out`: lifecycle stage subscriber but
  unsubscribed or opted out of email, in the mailable pool
  by stage and out of it by consent.
* `bad_row`: more cells than the header, the sign of an
  unquoted comma shifting the columns.

Warnings:

* `domain_typo`: an obvious typo of a common domain from
  a small built-in list, for example gmial.com, gmail.con
  and hotmial.com, with the likely correction named.
* `duplicate_plus_tag`: the same inbox once the plus tag
  is removed (`dave+shop@` and `dave@`). Reported as a
  warning, not an error, because plus addressing can be
  deliberate.
* `duplicate_phone`: the same phone number on another
  record under a different email, with formatting and a US
  country code normalised away before comparing.
* `probable_duplicate`: the same name at the same company
  under a different email.
* `missing_name`, `placeholder_name`: no name at all, or
  filler like Test or Unknown that leaks into personalised
  emails.
* `missing_company`, `placeholder_company`: no company to
  match to an account, or filler like Unknown polluting
  account reports.
* `missing_owner`: nobody owns the follow-up, so the
  contact falls out of every rep list view.
* `missing_phone`, `invalid_phone`: no number to call, or
  letters, fewer than 7 digits, or more than the 15 digit
  E.164 limit. International formats with a leading +,
  spaces, dashes and brackets pass.
* `missing_lifecycle`, `unknown_lifecycle`: no stage, or a
  stage that is not a HubSpot default (subscriber, lead,
  marketing qualified lead, sales qualified lead,
  opportunity, customer, evangelist, other; MQL and SQL
  abbreviations are accepted). Custom stages may be
  deliberate, so this is a warning to check, not an error.
* `unknown_lead_status`, `missing_lead_status`: a status
  outside the HubSpot defaults (new, open, in progress,
  open deal, unqualified, attempted to contact, connected,
  bad timing), or a worked lead with no status at all.
* `subscriber_active_lead`: stage subscriber but lead
  status connected, in progress or open deal, so one of
  the two fields is stale.
* `unqualified_working_lead`: a lead, MQL, SQL or
  opportunity still carrying an unqualified lead status.
* `subscriber_no_email`: a subscriber with no address to
  subscribe with.
* `opted_out_contact`: unsubscribed or opted out but still
  in the export, so exclude from campaigns and check
  whether they still count as a billed marketing contact.
* `unknown_subscription_value`: a subscription value that
  is not a plain subscribed or unsubscribed.
* `never_engaged`: no activity date ever, on a contact at
  least `--never-engaged-days` old (default 30). A contact
  created inside that window is too new to judge and is
  never flagged.
* `stale_contact`: last activity at least `--stale-days`
  ago (default 180, exactly 180 counts). Opted-out
  contacts are skipped here; they are already flagged.
* `role_address`: info, sales, support and similar local
  parts, with their share of the export in the summary.
  Shared inboxes rarely reply to a sequence.
* `disposable_domain`: a well known throwaway mailbox
  service from a small built-in list.
* `free_mail_company_contact`: a gmail.com style address
  on a contact that also has a company, which breaks
  domain-based company matching. A consumer subscriber on
  a free-mail domain is normal and not flagged; the
  summary still prints the free-mail share of the export.
* `bulk_import_smell`: at least `--bulk-threshold`
  contacts (default 10) created on one day from one source
  and at least 20 percent of the export, the shape of a
  purchased or migrated list. One finding per block.
* `missing_create_date`, `invalid_date`, `future_date`,
  `activity_before_create`: dates that stop staleness
  being judged, or that hide a stale contact.

The summary also prints with-email, mailable, opted-out and
customer counts, never-engaged, stale and duplicate counts,
role and free-mail shares, disposable count, company, owner
and phone coverage, by-lifecycle, by-source and top-domains
breakdowns, and the cleanup estimate: cleanup candidates
and estimated mailable contacts after cleaning. It is an
estimate from the export, not a HubSpot invoice.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // contacts)
```

One error per contact scores 0. A clean file scores 100.
The score is a triage number for comparing exports over
time, not a grade.

## Judgment calls

* A customer or evangelist is never a cleanup candidate,
  however stale the record. Deleting a customer to tidy a
  report is worse than a stale row. The contact can still
  be flagged stale for a human check-in.
* Duplicates are reported three ways. Exact email after
  case folding is an error. The same inbox after plus-tag
  stripping, the same phone under another email, and the
  same name at the same company are warnings, because each
  can occasionally be legitimate and the merge decision is
  a human one.
* Free-mail is only flagged with a company attached. The
  B2B mismatch is the problem, not gmail.com itself, so a
  consumer subscriber is never flagged for their domain.
  The summary share still shows how much of the export is
  free-mail, which is the number that tells a B2B team
  whether the list is really B2B.
* Thresholds are inclusive: exactly 180 days since last
  activity is stale, and a contact exactly 30 days old
  with no activity is never engaged. Both are
  configurable.
* Too new to judge: a contact created inside the
  never-engaged window with no activity is not flagged.
  New contacts get the full window to be touched.
* Opted-out contacts get one finding, not three. Silence
  checks skip them because they are already out of the
  pool; the finding that matters is excluding them from
  sends and billing.
* Unknown lifecycle stages and lead statuses are
  warnings, not errors. HubSpot allows custom values, so
  the tool asks you to confirm the value is deliberate
  rather than assuming a typo.
* The typo, disposable and free-mail lists are small and
  built in, on purpose. They catch the obvious cases
  offline with no network and no blocklist feed to go
  stale. They do not replace mailbox verification for the
  rest.
* `--cleanup-out` writes a review file and sends nothing.
  Role addresses, plus-tag duplicates and missing-field
  warnings are not candidates, because all can be fixed in
  place. Invalid, mistyped, disposable, exact-duplicate,
  opted-out, never-engaged and stale non-customers are.
* The as-of date defaults to the newest date in the file
  rather than today, so re-running last month's export
  next month gives the same answer. The report prints the
  date and where it came from, and `--as-of` overrides.
* Optional columns that are absent entirely switch their
  checks off: no owner column means no missing-owner
  findings, and likewise for company, phone, lifecycle,
  lead status, subscription, dates and source.

## Development

```bash
python3 -m unittest discover -s tests
```

121 tests, zero dependencies. Samples live in `samples/`
and are covered by the test suite, so the numbers in this
README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
