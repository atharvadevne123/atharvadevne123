# Daily shipping report

A separate Power BI report that shows what shipped each day, domestic and
international, by shipping condition and container size, compared like for
like with the same weekday over the last six months. It replaces a report the
requester (operations) builds by hand from the shipping schedule, which takes
four to five hours each time.

**Due: draft by Monday 28 December.** Daily inbound version due 5 January.

Sanitised for a public repository: no connection strings, internal hostnames,
catalog names, colleague names, email addresses or internal volumes. Those stay
in the .pbix and in internal notes.

## Contents

| Document | Purpose |
|---|---|
| [`01-design.md`](01-design.md) | Sources, the one row per oLPN rule, the duplicate safe load, the model, the measures and the pages |
| [`02-build-runbook.md`](02-build-runbook.md) | Step by step build to 28 December, the validation plan, and what done looks like |
| [`03-questions-and-drafts.md`](03-questions-and-drafts.md) | Open questions grouped by who answers them, and draft messages ready to send |

| Code | Purpose |
|---|---|
| [`model/daily-shipping/*.m`](../../model/daily-shipping) | Power Query: parameters, SharePoint folder, SCI file reader, oLPN roll up, classification, lake history, the duplicate safe SCI load, date table |
| [`model/daily-shipping/measures.dax`](../../model/daily-shipping/measures.dax) | Packages, orders, kits; domestic and international; same weekday average and rank; week and month over month; freshness; data quality |
| [`model/daily-shipping/mappings/`](../../model/daily-shipping/mappings) | Container size map and order type rules, maintained by the business in SharePoint |
| [`sql/daily_shipping_package.sql`](../../sql/daily_shipping_package.sql) | Databricks view: one row per shipped oLPN from the gold layer |
| [`tools/daily_shipping.py`](../../tools/daily_shipping.py) | The same rules in Python. Benchmark check, oLPN level reconciliation of two sources, and a dry run of the SharePoint load |
| [`tools/test_daily_shipping.py`](../../tools/test_daily_shipping.py) | 26 tests, including every duplicate upload case. `python -m pytest tools -q` |

## The short version

**Count boxes once, classify them once, and let the system decide what is new.**

1. **One row per oLPN.** An oLPN repeats on one line per part. Rolling lines up
   to one row per box before anything else happens is the same thing the
   requester did by hand to cut the data in half, except it keeps order, kits,
   condition and container on the same row, so every breakdown works with
   every measure.
2. **One set of rules for both sources.** The Data Lake history and the SCI
   upload go through the same classification step (domestic, condition,
   container, reagents or ISP), so a Monday from the lake and today from SCI
   are comparable.
3. **A load that cannot double count.** Each oLPN is kept once, from the newest
   upload; anything the lake already has is dropped; old files and old ship
   dates are ignored. Uploading twice, uploading a partial file, or uploading
   last month by mistake changes nothing. Nobody has to remember a rule.

## Decisions needed

1. **Same day or previous day?** *(requester)* If seeing yesterday at the start
   of the shift is enough, the report runs from the lake alone with no manual
   step at all, and the SCI upload is an optional extra. The requester's roadmap item
   one is "updated daily so managers see the previous day", which suggests it is.
2. **Who uploads, and when?** *(manager)* Only matters if the answer above is
   same day. Recommendation: no person at all if SCI can schedule the export,
   otherwise one named owner on the shipping team with a backup. See
   [`01-design.md`](01-design.md#who-uploads-and-when).
3. **Container to condition mapping and the reagents or ISP rule.**
   *(requester or shipping team)* Both are CSV files in SharePoint, so the
   answer goes straight in without a report change.
4. **Is the SCI shipment history report reliable?** *(SCI report contact)* The
   reconciliation command answers this with evidence, oLPN by oLPN, for any day
   both sources cover.

## Later

The roadmap after this report: labor hours per process, replenishment,
putaway, picking and receiving, the daily inbound version (5 January), and
eventually work done against hours taken for staffing. The package level view
and the classification step are built to be reused for those.
