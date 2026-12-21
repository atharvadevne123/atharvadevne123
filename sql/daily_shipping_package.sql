-- ---------------------------------------------------------------------------
-- daily_shipping_package: one row per shipped oLPN
-- ---------------------------------------------------------------------------
-- Target: the WMS gold layer in Databricks. Dialect is Databricks SQL.
-- Feeds the daily shipping report through model/daily-shipping/06_LakeView.m.
--
-- WHY A VIEW AT PACKAGE GRAIN
-- The report counts packages, orders and kits per day. An oLPN repeats on one
-- line per part, so line level data would make every package count a distinct
-- count over millions of rows. Rolling up here keeps the Power BI model to
-- roughly one row per box and puts the rule in one place that other reports
-- (the daily inbound version, labor hours) can reuse.
--
-- RULES, identical to model/daily-shipping/03_fnLinesToPackages.m and
-- tools/daily_shipping.py, so the lake and the SCI upload are comparable:
--   ShipDate   earliest line date          KitQty     sum across lines
--   OrderID    the order on the lines      LineCount  number of part lines
--   Country, condition, container, mode: the value the lines share
--   RFID, FullCase: true when any line is
--   ConflictFlag: the lines disagree on order, country, condition or container
--
-- ASSUMED COLUMN NAMES
-- Table names match sql/velocity_observed.sql. Column names are assumed and
-- must be checked against the catalogue before this is run. Every assumption
-- is in the `lines` CTE so it is a five minute job, not a debugging session.
--
-- THREE THINGS TO CONFIRM BEFORE ANYBODY SEES A NUMBER
--  1. oLPN identifier. Use the oLPN number people see and SCI exports, not a
--     surrogate key, or the cross checks against SCI will never match.
--  2. Time zone of the ship timestamp. If it is UTC, an evening shipment lands
--     on the next day and every day boundary is shifted. Convert to site time
--     (see the commented line) and compare a few late shipments with SCI.
--  3. Kit quantity. Is quantity on the detail line kits, or eaches that need a
--     unit of measure conversion? Compare one day's total with the
--     requester's file before going further.
-- ---------------------------------------------------------------------------

create or replace view <schema>.daily_shipping_package as

with lines as (
    select
        cast(ol.shipped_date as date)                      as ship_date,
        -- cast(from_utc_timestamp(ol.shipped_ts, '<site time zone>') as date) as ship_date,
        ol.lpn_id                                          as olpn,               -- CONFIRM: external oLPN number
        l.order_id                                         as order_id,
        d.item_id                                          as item_number,
        d.quantity                                         as kit_qty,            -- CONFIRM: kits
        o.ship_to_country                                  as ship_to_country,    -- CONFIRM column and table
        coalesce(ol.shipping_condition, o.shipping_condition) as shipping_condition, -- CONFIRM
        ol.container_size                                  as container_size,     -- CONFIRM: B43, B44, EF 6100
        d.rfid_flag                                        as rfid_flag,          -- CONFIRM
        o.transport_mode                                   as transport_mode,     -- CONFIRM: air, ocean
        d.full_case_flag                                   as full_case_flag      -- CONFIRM, see note below
    from outbound_lpn ol
    join outbound_lpn_detail d
        on d.lpn_id = ol.lpn_id
    left join order_line l
        on l.order_line_id = d.order_line_id
    left join orders o                                                            -- CONFIRM order header table
        on o.order_id = l.order_id
    -- Shipped only. Cancelled and unshipped oLPNs never left the building.
    where ol.status in ('SHIPPED', 'CLOSED')                                      -- CONFIRM status values
)

select
    olpn                                                      as OLPN,
    min(ship_date)                                            as ShipDate,
    max(order_id)                                             as OrderID,
    count(distinct order_id)                                  as OrderCount,
    sum(kit_qty)                                              as KitQty,
    count(*)                                                  as LineCount,
    max(ship_to_country)                                      as ShipToCountry,
    max(shipping_condition)                                   as ShippingConditionRaw,
    max(container_size)                                       as ContainerSize,
    max(transport_mode)                                       as TransportMode,
    max(case when upper(trim(cast(rfid_flag as string)))
             in ('Y', 'YES', 'TRUE', 'T', '1', 'X') then 1 else 0 end) = 1      as RFID,
    -- The requester saw full case disagree between the lake and SCI. Keep the
    -- raw rule simple here and let tools/daily_shipping.py compare measure it.
    max(case when upper(trim(cast(full_case_flag as string)))
             in ('Y', 'YES', 'TRUE', 'T', '1', 'X') then 1 else 0 end) = 1  as FullCase,
    (   count(distinct order_id) > 1
     or count(distinct ship_to_country) > 1
     or count(distinct shipping_condition) > 1
     or count(distinct container_size) > 1)                   as ConflictFlag
from lines
group by olpn;

-- ---------------------------------------------------------------------------
-- IF A VIEW CANNOT BE CREATED
-- Paste the select above (from `with lines` to `group by olpn`) into Power
-- Query as a native query instead of navigating to the view:
--
--   Value.NativeQuery(
--       Source{[Name = "<catalog>", Kind = "Database"]}[Data],
--       "<the select>",
--       null,
--       [EnableFolding = true])
--
-- EnableFolding lets the ShipDate filters in History and HistoryRecent still
-- run in Databricks. Ask the lake owner for the view anyway: it is the version
-- the daily inbound report and the labor hours work will want to reuse.
-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- BENCHMARK CHECK. The requester's file has a distinct oLPN total for 2026.
-- This should match it within a fraction of a percent; if it does not, the
-- three confirmations above are where the difference will be.
-- ---------------------------------------------------------------------------
-- select year(ShipDate) as ship_year, count(*) as packages, count(distinct OLPN) as distinct_olpns
-- from <schema>.daily_shipping_package
-- where ShipDate >= date'2026-01-01'
-- group by year(ShipDate);
