# Design

## Why the report exists

Supervisors cannot see what they shipped each day, so nobody can explain a
miss. The requester wants to see what was different on a bad day (more wet ice,
more dry ice, a heavy Monday) and whether the cause was shipping or upstream
(picking, packing, replenishment). The requester builds this by hand today in four to five
hours. This report automates it.

## Sources

| Data | Source | Refresh | Notes |
|---|---|---|---|
| History | Data Lake, WMS gold layer in Databricks | Nightly at midnight | Always ends yesterday. System of record |
| Today | SCI shipment history report, exported and dropped into a SharePoint folder | Whenever someone uploads | Partial day. Fills only what the lake does not have yet |

SCI fields available: oLPN, container size, kit quantity, item number, order ID
(reagents or ISP), ship to country, shipping condition, RFID, transport mode,
full case flag, plus ship date.

It is a separate report, not more pages on the shipment history report, to keep
it fast and simple. Full line detail stays in the shipment history report.

## Grain: one row per oLPN

An oLPN repeats on one line per part. Every measure in this report is about
boxes, orders and kits per day, so the lines are rolled up to one row per oLPN
before anything else. That is the same idea as the requester's lean file, which
cut the data by about half, with one improvement: that file kept packages, orders and
kits in three separate tables, so kits could not be broken down by container
and orders could not be broken down by condition. One package table can do all
of it, at roughly 2,000 rows a day.

| Column | Rule |
|---|---|
| ShipDate | Earliest line date |
| OrderID | The order on the lines |
| KitQty | Sum of kit quantity across the lines |
| LineCount | Number of part lines |
| ShipToCountry, ShippingConditionRaw, ContainerSize, TransportMode | The value the lines share |
| RFID, FullCase | True when any line is |
| ConflictFlag | The lines disagree on order, country, condition or container. Counted on the data quality page |

The rule is written three times, once per engine, and the three must agree:
[`sql/daily_shipping_package.sql`](../../sql/daily_shipping_package.sql) for the
lake, [`03_fnLinesToPackages.m`](../../model/daily-shipping/03_fnLinesToPackages.m)
for SCI files, and [`tools/daily_shipping.py`](../../tools/daily_shipping.py)
where it is tested.

## Classification

Applied to both sources by [`04_fnEnrich.m`](../../model/daily-shipping/04_fnEnrich.m).

| Column | Rule |
|---|---|
| Region | **Domestic** when ship to country is US (also accepts USA and United States). **International** for every other country. **Unknown** when blank, so a gap is visible rather than silently counted as international |
| ShippingCondition | Wet Ice, Dry Ice or Ambient. The condition in the data wins. When it is blank, the container size map supplies a default. Otherwise Unknown. Unexpected spellings are kept as written so they show up |
| ConditionSource | Data, Container map or Unknown. Shows how much rests on the mapping |
| ContainerFamily | From the container size map (Box, Cooler). Unmapped otherwise |
| ProductType | Reagents or ISP from order prefix rules. Unmapped until the rule is confirmed |

The two mappings are CSV files in a SharePoint folder, not code. When the
requester confirms that EF 6100 is a wet ice cooler, someone edits a row and
the next refresh picks it up.

**Open:** how the requester assigns EF 6100, B43 and B44 to a condition, and how
reagents and ISP are told apart from the order ID. See
[`03-questions-and-drafts.md`](03-questions-and-drafts.md).

## The duplicate safe load

The risk: someone uploads the SCI file twice in a day and the same shipments
are counted twice. The fix has to be systematic, not a rule people remember.
All three options discussed are used, layered, in
[`09_SciUploads.m`](../../model/daily-shipping/09_SciUploads.m):

| Step | What it does | What it protects against |
|---|---|---|
| 1 | Read only files modified in the last 7 days (parameter) | The folder growing forever, slow refreshes |
| 2 | Keep each oLPN once, from the newest file that contains it | Uploading twice. Same file saved twice. A second upload replaces the first instead of adding |
| 3 | Keep only ship dates in the same 7 day window | Last month exported by mistake, stacking on the history |
| 4 | Drop every day the lake already has | Double counting yesterday once the nightly load lands |
| 5 | Drop any oLPN the lake already has, under any date | A time zone or midnight difference between the two systems putting one box on two days |

Why "newest version of each oLPN" and not "newest file only": if a later upload
is partial (someone filters to wet ice before exporting), newest file only would
lose the rest of the day. Keeping each box from the newest file that has it
cannot lose data and cannot double count. The one thing it can keep is a box
that was in a morning file and later reversed, which is rare and is gone the
next morning when the lake takes over that day.

Why step 4 compares days rather than "anything after the last lake date": if a
nightly load fails, the lake has a hole. Comparing days lets SCI fill the hole
until the lake catches up.

An empty folder is not an error. The report then shows the lake alone.

Every case above has a test in
[`tools/test_daily_shipping.py`](../../tools/test_daily_shipping.py), and
`python tools/daily_shipping.py folder <dir> --history <lake extract>` shows
exactly what the load would keep from a real folder before anyone publishes.

## Who uploads and when

Not decided. In order of preference:

1. **Nobody, if the answer is previous day.** Lake only. Zero manual steps.
2. **Nobody, if SCI can schedule the report.** Have SCI email the export on a
   schedule, and a Power Automate flow save the attachment to the folder and
   refresh the dataset. Ask the SCI report contact whether scheduled delivery is
   available.
3. **One named owner on the shipping team, with a backup.** For example once mid
   shift and once at end of shift. A Power Automate flow, "when a file is
   created in a folder" then "refresh a dataset", removes the refresh step, so
   the whole job is export, save, done.

Refresh schedule: once early morning after the nightly lake load, then at the
upload times. On a Pro workspace, scheduled and flow triggered refreshes share a
limit of 8 a day.

File names do not matter to the logic (it uses the time SharePoint recorded the
save), but a convention like `SCI_Shipments_20261221_1400.xlsx` makes the folder
readable.

## Model

```
DimDate[Date]  1 ──── *  FactPackage[ShipDate]
_Measures (measures only)
```

One fact table, one date table, single direction. Everything else is a column on
FactPackage. Parameters, functions, LakeView, History, HistoryRecent,
SciUploads and the two mapping queries are "Enable load" off.

## Measures

Full list in [`measures.dax`](../../model/daily-shipping/measures.dax).

| Measure | Definition |
|---|---|
| Packages | Distinct oLPNs |
| Orders | Distinct orders |
| Kits | Sum of kit quantity |
| *Measure* Same Weekday Avg | Average for the same weekday over the previous 26 weeks. Holidays with no shipments are skipped |
| *Measure* vs Same Weekday % | Today against that average |
| Packages Same Weekday Rank | "3 of 27": where the day sits among the last 26 same weekdays |
| *Measure* Prior Week, WoW % | Same days one week earlier. A partial current week is compared with the same days of the last one |
| *Measure* Prior Month, MoM % | Same, one month earlier. Respects a weekday slicer: this month's Mondays against last month's |
| Data Status | "History through Fri 18 Dec. Latest day from SCI file saved Mon 2:05 PM (partial day)." |
| Data quality | Duplicate oLPN rows (must be 0), unknown region, unknown condition, condition from map, unmapped container, unmapped type, conflicts, packages from SCI |

Every comparison respects every other slicer, so "wet ice, international,
Mondays" works without extra measures.

## Pages

**1. Today.** Header: Data Status. Slicer: Ship Day Pick, saved on "Latest ship
day" so it always opens on the newest day. Two rows of cards, Domestic and
International, each with Packages, Orders and Kits and the vs same weekday %
underneath. Matrix: shipping condition by region with all three measures.
Bar chart: packages by container size. Small multiples or a table for reagents
and ISP, RFID, and air and ocean. Card: Packages Same Weekday Rank.

**2. Daily trend.** Last six months (relative date filter). Stacked columns of
packages by day with shipping condition as the legend. Slicers: weekday, region,
condition, container. Underneath, a weekly and a monthly matrix with WoW % and
MoM %.

**3. Weekday comparison.** Single select weekday slicer, default Monday. Columns:
packages for every Monday over 26 weeks, with the average as a line. A 100%
stacked column of the same days by condition shows whether a bad Monday was a
mix problem (more wet ice) or a volume problem. This is the page for "what was
different on that day".

**4. Detail.** One row per oLPN for the selected day: date, oLPN, order, region,
country, condition, container, kits, lines, product type, RFID, mode, full case,
source. Export to Excel from the visual menu.

**5. Data quality** (builders only, hidden before sharing). The data quality
cards, packages by source, the latest SCI files with their save time and package
count, and Duplicate oLPN Rows in large type.

## What this does not answer yet

Whether a miss came from shipping or upstream needs picking, packing and
replenishment data next to shipping. That is roadmap items two and three (labor
hours per process, replenishment, putaway, picking, receiving). The package view
and the date table are the join points for them.
