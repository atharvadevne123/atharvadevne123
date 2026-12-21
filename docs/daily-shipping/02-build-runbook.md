# Build runbook

Step by step, with what done looks like at each step. Dates assume today is
Monday 21 December and the draft goes to the requester on Monday 28 December.
If the office is closed on 24 and 25 December, the plan still fits: the build
is done by Wednesday 23 and the days after are buffer.

| Day | Work | Done when |
|---|---|---|
| Mon 21 | Send the questions (phase 0). Create the SharePoint folders. Ask for the lake view | Messages sent, folders exist |
| Tue 22 | Lake history into Power BI, measures, benchmark check (phases 1 and 2) | 2026 oLPN total within 0.5% of the requester's file |
| Wed 23 | SCI upload path, duplicate tests, pages (phases 3 to 5). Draft to manager | Duplicate oLPN Rows is 0 after every test upload |
| Thu 24 to Sun 27 | Buffer. Fold in answers to the questions as they arrive | |
| Mon 28 | Day by day validation, share the draft with the requester (phase 6) | Three to five days match the requester's file, or every difference is explained |

---

## Phase 0. Questions and setup (Monday)

1. Send the drafts in [`03-questions-and-drafts.md`](03-questions-and-drafts.md):
   SCI reliability to the SCI report contact, mapping and same day questions to
   the requester.
2. In SharePoint, on a site the report's audience can read:
   - `Daily Shipping/SCI uploads`, with an `Archive` subfolder inside it
   - `Daily Shipping/Mappings`, holding the two CSV files from
     [`model/daily-shipping/mappings/`](../../model/daily-shipping/mappings)
3. Ask the lake owner to create the view in
   [`sql/daily_shipping_package.sql`](../../sql/daily_shipping_package.sql),
   or get the column names to adjust it. The three confirmations at the top of
   that file (oLPN identifier, time zone, kit quantity) matter more than
   anything else in this project.

**Done when** the messages are sent and both folders exist.

## Phase 1. Lake history (Tuesday)

1. New Power BI Desktop file, saved as `Daily Shipping.pbix`.
2. Create the parameters from
   [`00_Parameters.m`](../../model/daily-shipping/00_Parameters.m), one blank
   query each, with the real site URL and paths.
3. Create the queries in file order, each as a blank query with the name shown
   in its header comment: `fnSharePointFolder`, `fnSciFileToLines`,
   `fnLinesToPackages`, `fnEnrich`, `ContainerSizeMap`, `OrderTypeRules`,
   `LakeView`, `History`, `HistoryRecent`, `SciUploads`, `FactPackage`,
   `DimDate`.
4. In `LakeView`, replace Source and the navigation with the steps from the
   existing shipment history report, then point the last step at the view.
5. Untick "Enable load" on everything except `FactPackage` and `DimDate`.
6. Close and apply. Relate `FactPackage[ShipDate]` to `DimDate[Date]`, many to
   one, single direction. Mark `DimDate` as the date table. Sort `WeekdayName`
   by `WeekdayNumber` and `MonthLabel` by `MonthSort`.

**Done when** FactPackage loads with one row per oLPN and the SCI folder is
still empty (which must not be an error).

## Phase 2. Measures and the benchmark (Tuesday)

1. Create `_Measures` and paste the measures from
   [`measures.dax`](../../model/daily-shipping/measures.dax). Add the two
   calculated columns on DimDate. Sort `Ship Day Pick` by `Date`.
2. Card: `Duplicate oLPN Rows`. It must read 0.
3. **Benchmark.** A card with `Packages` filtered to 2026. Compare with the
   2026 distinct oLPN total in the requester's file. Within 0.5% is a pass.
   The same check without Power BI, from any export:

   ```
   python tools/daily_shipping.py summary <export.xlsx> --year 2026 --expect-olpns <requester's total>
   ```

4. If it is off, the cause is almost always one of the three confirmations:
   - **Too high:** cancelled or unshipped oLPNs included (status filter), or a
     surrogate key counting the same box twice.
   - **Too low:** a status value missing from the filter, or the year boundary
     cut differently.
   - **Right total, wrong days:** time zone. Compare a few evening shipments.

**Done when** the 2026 total is within 0.5%, or the difference is explained and
written down.

## Phase 3. SCI upload and duplicate tests (Wednesday)

1. Export the SCI shipment history report for today, save it to `SCI uploads`,
   refresh.
2. If the refresh fails with "Required column(s) not found", the message lists
   every header in the file. Add the real names to `ColumnMap` in
   [`02_fnSciFileToLines.m`](../../model/daily-shipping/02_fnSciFileToLines.m)
   and to [`tools/daily_shipping_columns.json`](../../tools/daily_shipping_columns.json).
3. Run the tests below. Write down Packages for today before each one.

| Test | Expected |
|---|---|
| Upload the same file again under a new name, refresh | Packages unchanged. Duplicate oLPN Rows 0 |
| Export again an hour later, upload, refresh | Packages up by only the new shipments |
| Upload a file filtered to one condition, refresh | Packages unchanged (nothing lost) |
| Upload an export for a day last month, refresh | Packages for that day unchanged |
| Upload a file that includes yesterday, refresh | Yesterday unchanged (lake wins) |
| Move every file to Archive, refresh | Today disappears, nothing errors |

4. Before relying on the same day numbers, dry run a real folder with the lake
   extract for the last few days:

   ```
   python tools/daily_shipping.py folder <local copy of SCI uploads> --history <lake extract.csv>
   ```

**Done when** every test gives the expected result.

## Phase 4. Is SCI reliable? (Wednesday, in parallel)

The requester noticed the lake and SCI disagree (full case, for example). Do not
argue it; measure it. Export SCI for yesterday, extract the lake for yesterday,
and reconcile oLPN by oLPN:

```
python tools/daily_shipping.py compare <lake yesterday> <sci yesterday> --out issues.csv
```

It reports oLPNs only in one source, ship date differences (time zone), and how
many oLPNs differ on each attribute (full case, condition, container, kits).
Take the output to the SCI report contact. Three outcomes:

- **Few or no differences:** SCI is fit for the same day view.
- **Differences in one attribute only** (likely full case): use SCI for counts,
  the lake for that attribute, and say so on the page.
- **oLPNs missing or extra:** do not show same day numbers until it is
  understood. The lake alone still gives previous day.

## Phase 5. Pages (Wednesday)

Build the five pages described in [`01-design.md`](01-design.md#pages): Today,
Daily trend, Weekday comparison, Detail, Data quality. Notes:

- Save the Today page with `Ship Day Pick` on "Latest ship day".
- Put `Data Status` at the top of every page.
- Format the `%` measures as percentages with one decimal, and colour the
  vs same weekday cards (below 0 amber, below minus 15% red is a reasonable
  start; agree the thresholds with the requester).
- Hide the Data quality page before sharing, keep it for yourself.

**Done when** the manager has seen the draft.

## Phase 6. Validate day by day and share (Monday 28)

1. Pick three to five days from the requester's file: a heavy Monday, a bad day
   the requester has already asked about, an ordinary day, and 6 July, the
   requester's own example.
2. For each, compare Domestic and International by shipping condition for
   packages, orders and kits. From an export, the same numbers come from:

   ```
   python tools/daily_shipping.py summary <export> --dates 2026-07-06 2026-12-14 --out daily.csv
   ```

3. Every difference is either fixed or explained in one sentence.
4. Publish to the workspace. Scheduled refresh early morning after the nightly
   lake load, plus the agreed upload times if same day is wanted. Set up the
   Power Automate refresh flow if someone uploads.
5. Share with the requester, with a short note on what to check first.

**Done when** the requester has the link and the validation notes.

## After go live

- Switch `History` to the rolling 13 month window in its header comment once
  the 2026 benchmark is no longer needed.
- If the condition from map count stays high, ask for shipping condition to be
  fixed at the source rather than growing the map.
- Reuse `daily_shipping_package`, `fnEnrich` and `DimDate` for the daily
  inbound version due 5 January.
