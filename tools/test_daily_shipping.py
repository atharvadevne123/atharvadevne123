"""Tests for the daily shipping report rules. Run: python -m pytest tools -q"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

import daily_shipping as ds

NOW = datetime(2026, 12, 21, 15, 0)
HEADER = ["Ship Date", "OLPN", "Order ID", "Item Number", "Kit Quantity", "Ship To Country",
          "Shipping Condition", "Container Size", "RFID", "Transport Mode", "Full Case"]


def line(day, olpn, order="R100", item="P1", kits=1, country="US", cond="Wet Ice",
         box="B43", rfid="N", mode="Air", full="N"):
    return [day, olpn, order, item, kits, country, cond, box, rfid, mode, full]


def write_csv(path, rows, modified, title_rows=0):
    frame = pd.DataFrame(rows, columns=HEADER)
    with open(path, "w", encoding="utf-8") as fh:
        for i in range(title_rows):
            fh.write(f"SCI Shipment History report line {i}\n")
        frame.to_csv(fh, index=False)
    stamp = modified.timestamp()
    os.utime(path, (stamp, stamp))
    return path


def packages(rows):
    lines = ds.clean_lines(pd.DataFrame(rows, columns=list(ds.CANONICAL)))
    return ds.lines_to_packages(lines)


# ---------------------------------------------------------------------------
# One row per oLPN
# ---------------------------------------------------------------------------

def test_several_part_lines_count_as_one_package():
    pk = packages([
        ["2026-12-21", "L1", "R100", "P1", 2, "US", "Wet Ice", "B43", "N", "Air", "N"],
        ["2026-12-21", "L1", "R100", "P2", 3, "US", "Wet Ice", "B43", "Y", "Air", "N"],
        ["2026-12-21", "L1", "R100", "P3", 1, "US", "Wet Ice", "B43", "N", "Air", "N"],
        ["2026-12-21", "L2", "R100", "P1", 4, "US", "Wet Ice", "B44", "N", "Air", "N"],
    ])
    assert len(pk) == 2
    l1 = pk.set_index("OLPN").loc["L1"]
    assert l1["KitQty"] == 6
    assert l1["LineCount"] == 3
    assert bool(l1["RFID"]) is True
    assert bool(l1["ConflictFlag"]) is False
    daily = ds.daily_summary(pk)
    assert daily.loc[0, ["Packages", "Orders", "Kits"]].tolist() == [2, 1, 10]


def test_lines_that_disagree_are_flagged_not_double_counted():
    pk = packages([
        ["2026-12-21", "L1", "R100", "P1", 1, "US", "Wet Ice", "B43", "N", "Air", "N"],
        ["2026-12-21", "L1", "R100", "P2", 1, "US", "Ambient", "B43", "N", "Air", "N"],
    ])
    assert len(pk) == 1
    assert bool(pk.loc[0, "ConflictFlag"]) is True


def test_excel_style_ids_and_flags_are_normalised():
    pk = packages([["12/21/2026", "12345.0", "R100", "P1", "2", "us", "WET ICE", "b43", "yes", "Air", "1"]])
    row = pk.iloc[0]
    assert row["OLPN"] == "12345"
    assert row["ShipDate"] == pd.Timestamp("2026-12-21")
    assert bool(row["RFID"]) and bool(row["FullCase"])


# ---------------------------------------------------------------------------
# Domestic, condition, container fallback, product type
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("country,expected", [
    ("US", "Domestic"), ("usa", "Domestic"), ("United States", "Domestic"),
    ("CA", "International"), ("PR", "International"), ("", "Unknown"), (None, "Unknown"),
])
def test_region(country, expected):
    assert ds.region(country) == expected


def test_condition_from_data_wins_and_container_map_is_the_fallback():
    pk = packages([
        ["2026-12-21", "L1", "R1", "P1", 1, "US", "DRY ICE", "EF 6100", "N", "Air", "N"],
        ["2026-12-21", "L2", "R2", "P1", 1, "US", None, "ef-6100", "N", "Air", "N"],
        ["2026-12-21", "L3", "R3", "P1", 1, "US", None, "B99", "N", "Air", "N"],
        ["2026-12-21", "L4", "S9", "P1", 1, "US", "Refrigerated", "B43", "N", "Air", "N"],
    ])
    cmap = pd.DataFrame({"ContainerKey": ["EF6100", "B43"], "ContainerFamily": ["Cooler", "Box"],
                         "DefaultShippingCondition": ["Wet Ice", None]})
    out = ds.enrich(pk, cmap, [("R", "Reagents"), ("S", "ISP")]).set_index("OLPN")
    assert out.loc["L1", ["ShippingCondition", "ConditionSource"]].tolist() == ["Dry Ice", "Data"]
    assert out.loc["L2", ["ShippingCondition", "ConditionSource"]].tolist() == ["Wet Ice", "Container map"]
    assert out.loc["L3", ["ShippingCondition", "ConditionSource"]].tolist() == ["Unknown", "Unknown"]
    assert out.loc["L4", "ShippingCondition"] == "Refrigerated"  # unknown spelling stays visible
    assert out.loc["L2", "ContainerFamily"] == "Cooler"
    assert out.loc["L1", "ProductType"] == "Reagents"
    assert out.loc["L4", "ProductType"] == "ISP"


def test_product_type_unmapped_without_rules():
    assert ds.product_type("R100", []) == "Unmapped"
    assert ds.product_type(None, [("R", "Reagents")]) == "Unmapped"


# ---------------------------------------------------------------------------
# Reading real looking exports
# ---------------------------------------------------------------------------

def test_title_rows_above_the_header_are_skipped(tmp_path):
    path = write_csv(tmp_path / "sci.csv", [line("2026-12-21", "L1")], NOW, title_rows=3)
    lines = ds.read_export(path)
    assert lines["OLPN"].tolist() == ["L1"]


def test_missing_required_column_lists_the_headers_found(tmp_path):
    path = tmp_path / "bad.csv"
    pd.DataFrame({"OLPN": ["L1"], "When": ["2026-12-21"]}).to_csv(path, index=False)
    with pytest.raises(ValueError, match="Headers in the file: OLPN, WHEN"):
        ds.read_export(path)


def test_excel_export(tmp_path):
    path = tmp_path / "sci.xlsx"
    pd.DataFrame([line(datetime(2026, 12, 21), 123456, kits=2)], columns=HEADER).to_excel(path, index=False)
    pk = ds.lines_to_packages(ds.read_export(path))
    assert pk.loc[0, "OLPN"] == "123456"
    assert pk.loc[0, "KitQty"] == 2


# ---------------------------------------------------------------------------
# The duplicate safe SharePoint load
# ---------------------------------------------------------------------------

TODAY = "2026-12-21"
YESTERDAY = "2026-12-20"


def test_second_upload_replaces_the_first(tmp_path):
    morning = [line(TODAY, "L1", kits=1), line(TODAY, "L2")]
    afternoon = [line(TODAY, "L1", kits=5), line(TODAY, "L2"), line(TODAY, "L3")]
    write_csv(tmp_path / "sci_0900.csv", morning, NOW - timedelta(hours=6))
    write_csv(tmp_path / "sci_1400.csv", afternoon, NOW - timedelta(hours=1))
    load = ds.load_sci_folder(tmp_path, now=NOW)
    assert sorted(load.packages["OLPN"]) == ["L1", "L2", "L3"]
    assert load.packages.set_index("OLPN").loc["L1", "KitQty"] == 5  # newest version
    assert set(load.packages["FileName"]) == {"sci_1400.csv"}
    assert load.dropped["older copies of an oLPN"] == 2


def test_same_file_uploaded_twice_counts_once(tmp_path):
    rows = [line(TODAY, "L1"), line(TODAY, "L1", item="P2"), line(TODAY, "L2")]
    write_csv(tmp_path / "sci.csv", rows, NOW - timedelta(hours=2))
    write_csv(tmp_path / "sci (1).csv", rows, NOW - timedelta(hours=1))
    load = ds.load_sci_folder(tmp_path, now=NOW)
    assert len(load.packages) == 2
    assert ds.daily_summary(load.packages).loc[0, "Packages"] == 2


def test_partial_later_upload_does_not_lose_earlier_packages(tmp_path):
    write_csv(tmp_path / "full.csv", [line(TODAY, "L1"), line(TODAY, "L2")], NOW - timedelta(hours=3))
    write_csv(tmp_path / "wet_only.csv", [line(TODAY, "L2")], NOW - timedelta(hours=1))
    load = ds.load_sci_folder(tmp_path, now=NOW)
    assert sorted(load.packages["OLPN"]) == ["L1", "L2"]


def test_days_and_olpns_already_in_the_lake_are_dropped(tmp_path):
    rows = [line(YESTERDAY, "L0"), line(TODAY, "L1"), line(TODAY, "L9")]
    write_csv(tmp_path / "sci.csv", rows, NOW - timedelta(hours=1))
    # L9 is in the lake under yesterday's date: a time zone or day boundary difference.
    load = ds.load_sci_folder(tmp_path, now=NOW,
                              history_dates=[date(2026, 12, 20)], history_olpns=["L0", "L9"])
    assert load.packages["OLPN"].tolist() == ["L1"]
    assert load.dropped["day already in Data Lake"] == 1
    assert load.dropped["oLPN already in Data Lake"] == 1


def test_lake_gap_day_is_still_filled_from_sci(tmp_path):
    # The nightly load failed for yesterday, so the SCI rows for it are kept.
    write_csv(tmp_path / "sci.csv", [line(YESTERDAY, "L0"), line(TODAY, "L1")], NOW - timedelta(hours=1))
    load = ds.load_sci_folder(tmp_path, now=NOW, history_dates=[date(2026, 12, 19)])
    assert sorted(load.packages["OLPN"]) == ["L0", "L1"]


def test_old_ship_dates_in_a_fresh_file_are_ignored(tmp_path):
    # Someone exports last month by mistake: it must not stack on the lake history.
    write_csv(tmp_path / "sci.csv", [line("2026-11-03", "OLD"), line(TODAY, "L1")], NOW)
    load = ds.load_sci_folder(tmp_path, now=NOW)
    assert load.packages["OLPN"].tolist() == ["L1"]
    assert load.dropped["ship date before the window"] == 1


def test_old_files_temp_files_and_subfolders_are_ignored(tmp_path):
    write_csv(tmp_path / "last_month.csv", [line("2026-11-20", "OLD")], NOW - timedelta(days=30))
    write_csv(tmp_path / "~$sci.csv", [line(TODAY, "TMP")], NOW)
    (tmp_path / "Archive").mkdir()
    write_csv(tmp_path / "Archive" / "sci.csv", [line(TODAY, "ARC")], NOW)
    write_csv(tmp_path / "sci.csv", [line(TODAY, "L1")], NOW - timedelta(hours=1))
    load = ds.load_sci_folder(tmp_path, now=NOW)
    assert load.packages["OLPN"].tolist() == ["L1"]
    assert load.files.set_index("FileName").loc["last_month.csv", "Used"] == False  # noqa: E712


def test_empty_folder_is_not_an_error(tmp_path):
    load = ds.load_sci_folder(tmp_path, now=NOW)
    assert load.packages.empty
    assert ds.daily_summary(ds.enrich(load.packages)).empty


# ---------------------------------------------------------------------------
# Comparisons
# ---------------------------------------------------------------------------

def test_same_weekday_skips_holidays_and_ranks_the_day():
    mondays = pd.date_range(end="2026-12-21", periods=27, freq="7D")
    values = pd.Series(100.0, index=mondays)
    values[pd.Timestamp("2026-09-07")] = 0  # Labor Day, nothing shipped
    values[pd.Timestamp("2026-12-21")] = 80
    result = ds.same_weekday(values, "2026-12-21")
    assert result["weekday"] == "Monday"
    assert result["comparable_days"] == 25
    assert result["average"] == 100
    assert result["vs_average_pct"] == pytest.approx(-0.2)
    assert (result["rank"], result["rank_of"]) == (26, 26)


def test_compare_sources_finds_gaps_and_attribute_differences():
    lake = ds.enrich(packages([
        ["2026-12-20", "L1", "R1", "P1", 1, "US", "Wet Ice", "B43", "N", "Air", "Y"],
        ["2026-12-20", "L2", "R2", "P1", 1, "US", "Wet Ice", "B43", "N", "Air", "N"],
        ["2026-12-19", "L5", "R5", "P1", 1, "US", "Wet Ice", "B43", "N", "Air", "N"],
    ]))
    sci = ds.enrich(packages([
        ["2026-12-20", "L1", "R1", "P1", 1, "US", "Wet Ice", "B43", "N", "Air", "N"],
        ["2026-12-20", "L3", "R3", "P1", 1, "US", "Wet Ice", "B43", "N", "Air", "N"],
    ]))
    counts, issues = ds.compare_sources(lake, sci, "lake", "sci")
    assert counts["overlapping_days"] == 1
    assert counts["in_both"] == 1
    assert counts["only_in_lake"] == 1  # L2. L5 is outside the overlapping day.
    assert counts["only_in_sci"] == 1   # L3
    assert counts["differs_FullCase"] == 1
    assert counts["differs_ShipDate"] == 0
    assert set(issues["OLPN"]) == {"L1", "L2", "L3"}


def test_summary_benchmark_exit_code(tmp_path, capsys):
    path = write_csv(tmp_path / "f.csv", [line(TODAY, f"L{i}") for i in range(1000)], NOW)
    assert ds.main(["summary", str(path), "--year", "2026", "--expect-olpns", "1002"]) == 0
    assert ds.main(["summary", str(path), "--year", "2026", "--expect-olpns", "1100"]) == 1
    assert "PASS" in capsys.readouterr().out
