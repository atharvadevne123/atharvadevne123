# Questions and drafts

Names are left as placeholders because this repository is public. Roles are used
where the person matters more than the name.

---

## Questions, grouped by who answers them

### SCI report contact

1. Are there known issues with the SCI shipment history report? The requester
   saw differences against the Data Lake, full case for example.
2. Is ship date in SCI site local time? Is the lake's ship timestamp UTC?
3. Is the export cumulative for the date range (every shipment so far today),
   or can it miss rows (row caps, paging, shipments still being confirmed)?
4. Does it include oLPNs that were later cancelled or unshipped?
5. Can SCI schedule the report, by email or to a folder? If so, nobody has to
   upload anything.
6. Is the oLPN number in SCI the same identifier the lake holds?

### Requester

1. How do you assign EF 6100, B43, B44 (and any other container sizes) to wet
   ice, dry ice or ambient? Is there a full list of container sizes?
2. Do you need today's numbers during the day, or is yesterday, ready at the
   start of the shift, enough?
3. How do you tell reagents from ISP: an order ID prefix, an order type, or the
   item?
4. Is kit quantity per part line (so it adds up across an oLPN), or repeated on
   every line of the oLPN?
5. Which three to five days should we check together? Ideally a heavy Monday,
   one of the bad days you asked about, and an ordinary day.
6. Should Puerto Rico and other US territories count as domestic? The rule as
   agreed is ship to country US only.

### Manager

1. Who uploads the SCI file, and when? Only needed if the requester wants same
   day.
2. Agreement to the layered duplicate safe load, which uses all three options
   (newest version of each oLPN, lake days win, old files ignored).

### Data lake owner

1. Can the view in `sql/daily_shipping_package.sql` be created, and which schema
   should it live in?
2. The column names marked CONFIRM in that file.

---

## Draft A. To the SCI report contact

Purpose: get a straight answer on reliability, and offer evidence rather than
asking for an opinion.

> Subject: SCI shipment history report, quick check before we rely on it
>
> Hi \<SCI contact\>,
>
> I am building a daily shipping report for \<requester\>. History comes from the
> Data Lake, and for today's numbers we would use the SCI shipment history report,
> exported and saved to SharePoint during the day.
>
> Before we rely on it, could you tell me whether the report has any known
> issues? \<Requester\> noticed some differences against the lake, full case for
> example. A few specific things would help:
>
> 1. Is ship date in site local time?
> 2. Does the export include every shipment in the date range, or can it be
>    capped or miss rows still being confirmed?
> 3. Does it include oLPNs that were later cancelled or unshipped?
> 4. Is the oLPN number the same one the lake holds?
> 5. Can SCI send this report on a schedule, by email or to a folder? That
>    would remove the manual upload completely.
>
> I am also reconciling one day oLPN by oLPN between SCI and the lake, and I am
> happy to share what comes out of it if that is useful to you.
>
> Thanks,
> \<me\>

---

## Draft B. To the requester

Purpose: unblock the two mappings and the same day decision, and book the
validation together.

> Subject: Daily shipping report, a few questions before the draft
>
> Hi \<requester\>,
>
> The daily shipping report is underway and I am on track for a draft by
> 28 December. It splits domestic and international, shows packages, orders and
> kits by shipping condition and container size, and compares each day with the
> same weekday over the last six months.
>
> A few questions so I get it right:
>
> 1. How do you assign EF 6100, B43 and B44 to wet ice, dry ice or ambient? If
>    there are other container sizes, a full list would be great.
> 2. Do you need today's numbers during the day, or is yesterday, ready first
>    thing each morning, enough? Yesterday can be fully automatic. Same day
>    needs someone to export and save the SCI file during the day.
> 3. How do you tell reagents from ISP? Is it something in the order ID?
> 4. Is kit quantity per part line, or repeated on every line of the same oLPN?
> 5. Could we pick three to five days to check against your file together? A
>    heavy Monday, one of the bad days you mentioned, an ordinary day, and
>    6 July since you used it as an example.
>
> I am also checking my 2026 package total against the one in your file before
> I show you anything.
>
> Thanks,
> \<me\>

---

## Draft C. Update to the manager

> Quick update on the daily shipping report.
>
> * On track for a draft to \<requester\> on 28 December. You will see it first.
> * Separate report as agreed: Data Lake history, plus the SCI upload for today.
> * Duplicates: I used all three options together, so it does not rely on
>   anyone remembering. Each oLPN is counted once from the newest upload, any
>   day the lake already has is ignored, and old files or old dates are
>   ignored. Uploading twice, uploading a partial file or uploading last month
>   by mistake changes nothing. I have tested every one of those cases.
> * I have asked \<SCI contact\> about known SCI issues, and I am reconciling a
>   day oLPN by oLPN so we have evidence either way.
> * One decision for you: who uploads, if \<requester\> wants same day numbers.
>   If yesterday is enough, there is no upload at all. If SCI can send the report
>   on a schedule, there is no upload either. Otherwise I would suggest one owner
>   on the shipping team, with a backup.
