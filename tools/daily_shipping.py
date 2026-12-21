"""Daily shipping report: reference implementation and validation tool.

The Power BI report applies a small set of rules: one row per oLPN, domestic
versus international, shipping condition with a container fallback, and a
duplicate safe load of the SCI files dropped into SharePoint. This module
applies exactly the same rules in pandas, so that:

* the rules can be tested here, before anybody trusts a number in Power BI;
* any export (SCI, a Data Lake extract, the requester's own file) can be turned
  into the numbers the report should show, and checked against a benchmark;
* two sources can be reconciled oLPN by oLPN, which is how to answer "is the
  SCI shipment history report reliable?" with evidence instead of opinion.

Commands (run ``python tools/daily_shipping.py <command> -h`` for options):

    summary  FILE      Totals per year and per day, optional benchmark check
    compare  A B       Reconcile two exports oLPN by oLPN on overlapping days
    folder   DIR       Simulate the SharePoint load on a folder of SCI files

Rules that must stay identical to the Power Query files under
``model/daily-shipping`` are marked RULE.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

HERE = Path(__file__).resolve().parent
DEFAULT_COLUMNS = HERE / "daily_shipping_columns.json"
EXPORT_SUFFIXES = {".csv", ".xlsx", ".xlsm", ".xls"}

CANONICAL = (
    "ShipDate", "OLPN", "OrderID", "ItemNumber", "KitQty", "ShipToCountry",
    "ShippingCondition", "ContainerSize", "RFID", "TransportMode", "FullCase",
)

# RULE: ship to country values that count as Domestic. Blank is "Unknown".
DOMESTIC = {"US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"}

# RULE: spellings folded into the three conditions. Anything else is kept as
# written (title case) so it shows up in the report instead of vanishing.
CONDITION_SYNONYMS = {
    "WET ICE": "Wet Ice", "WETICE": "Wet Ice", "WET-ICE": "Wet Ice",
    "DRY ICE": "Dry Ice", "DRYICE": "Dry Ice", "DRY-ICE": "Dry Ice",
    "AMBIENT": "Ambient", "AMB": "Ambient",
    "ROOM TEMP": "Ambient", "ROOM TEMPERATURE": "Ambient",
}

# RULE: flag values read as true (RFID, full case).
TRUTHY = {"Y", "YES", "TRUE", "T", "1", "X"}

HEADER_SCAN_ROWS = 25


# ---------------------------------------------------------------------------
# Reading exports
# ---------------------------------------------------------------------------

@dataclass
class ColumnConfig:
    required: tuple[str, ...]
    candidates: dict[str, list[str]]

    @classmethod
    def load(cls, path: Path | None = None) -> "ColumnConfig":
        data = json.loads(Path(path or DEFAULT_COLUMNS).read_text(encoding="utf-8"))
        return cls(tuple(data["required"]), data["columns"])


def _norm_header(value: object) -> str:
    return re.sub(r"\s+", " ", str(value)).strip().upper()


def _read_raw(path: Path, sheet: str | int | None) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        # The csv module, not pd.read_csv: report title rows above the header
        # have fewer fields than the data and make the pandas parser fail.
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        width = max((len(r) for r in rows), default=0)
        return pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object)
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, header=None, dtype=str,
                             sheet_name=0 if sheet is None else sheet)
    raise ValueError(f"{path.name}: unsupported file type {suffix}")


def read_export(path: Path | str, config: ColumnConfig | None = None,
                sheet: str | int | None = None) -> pd.DataFrame:
    """Read one export into canonical line level columns.

    Report title rows above the header are skipped: the header is the first
    row, within the first 25, that contains a recognised oLPN header.
    """
    path = Path(path)
    config = config or ColumnConfig.load()
    raw = _read_raw(path, sheet)

    olpn_names = {_norm_header(n) for n in config.candidates["OLPN"]}
    header_row = None
    for i in range(min(HEADER_SCAN_ROWS, len(raw))):
        if any(_norm_header(v) in olpn_names for v in raw.iloc[i].tolist()):
            header_row = i
            break
    if header_row is None:
        raise ValueError(f"{path.name}: no oLPN header found in the first "
                         f"{HEADER_SCAN_ROWS} rows. Add the header name to "
                         f"{DEFAULT_COLUMNS.name}.")

    headers = [_norm_header(v) for v in raw.iloc[header_row].tolist()]
    body = raw.iloc[header_row + 1:].reset_index(drop=True)
    body.columns = range(body.shape[1])

    out = pd.DataFrame(index=body.index)
    missing, absent = [], []
    for canonical in CANONICAL:
        wanted = [_norm_header(n) for n in config.candidates.get(canonical, [])]
        position = next((headers.index(w) for w in wanted if w in headers), None)
        if position is None:
            if canonical in config.required:
                missing.append(canonical)
            else:
                absent.append(canonical)
            out[canonical] = None
        else:
            out[canonical] = body[position]
    if missing:
        found = ", ".join(h for h in headers if h and h != "NAN")
        raise ValueError(f"{path.name}: required column(s) {missing} not found. "
                         f"Headers in the file: {found}")
    if absent:
        print(f"note: {path.name}: no column found for {', '.join(absent)}; "
              f"those values will be blank", file=sys.stderr)
    return clean_lines(out)


def normalise_id(value: object) -> object:
    """Trim an identifier and undo Excel's habit of writing 123 as 123.0."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if text == "" or text.upper() == "NAN":
        return None
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".")[0]
    return text


def _flag(value: object) -> bool:
    return _norm_header(value) in TRUTHY if value is not None else False


def clean_lines(df: pd.DataFrame) -> pd.DataFrame:
    """Types and trims canonical line columns. Drops rows with no oLPN."""
    out = df.copy()
    for col in CANONICAL:
        if col not in out.columns:
            out[col] = None
    for col in ("OLPN", "OrderID", "ItemNumber"):
        out[col] = out[col].map(normalise_id)
    for col in ("ShipToCountry", "ShippingCondition", "ContainerSize", "TransportMode"):
        out[col] = out[col].map(lambda v: None if v is None or pd.isna(v)
                                or str(v).strip() in {"", "nan"} else str(v).strip())
    out["ShipDate"] = pd.to_datetime(out["ShipDate"], errors="coerce",
                                     format="mixed").dt.normalize()
    out["KitQty"] = pd.to_numeric(out["KitQty"], errors="coerce")
    for col in ("RFID", "FullCase"):
        out[col] = out[col].map(lambda v: _flag(v) if v is not None and not pd.isna(v) else False)
    out = out[out["OLPN"].notna()].reset_index(drop=True)
    return out[list(CANONICAL)]


# ---------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------

def lines_to_packages(lines: pd.DataFrame, keys: Sequence[str] = ()) -> pd.DataFrame:
    """RULE: one row per oLPN (per extra key, such as the source file).

    ShipDate is the earliest line date. Kits are summed across lines. Order,
    country, condition, container and mode take the single value the lines
    share; if the lines disagree ConflictFlag is set so it can be counted.
    RFID and full case are true when any line is.
    """
    group_keys = list(keys) + ["OLPN"]
    g = lines.groupby(group_keys, sort=False, dropna=False)
    pk = g.agg(
        ShipDate=("ShipDate", "min"),
        OrderID=("OrderID", "max"),
        OrderCount=("OrderID", "nunique"),
        LineCount=("ShipDate", "size"),
        ShipToCountry=("ShipToCountry", "max"),
        CountryCount=("ShipToCountry", "nunique"),
        ShippingConditionRaw=("ShippingCondition", "max"),
        ConditionCount=("ShippingCondition", "nunique"),
        ContainerSize=("ContainerSize", "max"),
        ContainerCount=("ContainerSize", "nunique"),
        TransportMode=("TransportMode", "max"),
        RFID=("RFID", "max"),
        FullCase=("FullCase", "max"),
    )
    pk["KitQty"] = g["KitQty"].sum(min_count=1)
    pk = pk.reset_index()
    pk["ConflictFlag"] = (
        (pk["OrderCount"] > 1) | (pk["CountryCount"] > 1)
        | (pk["ConditionCount"] > 1) | (pk["ContainerCount"] > 1)
    )
    return pk.drop(columns=["CountryCount", "ConditionCount", "ContainerCount"])


def container_key(value: object) -> object:
    """RULE: 'EF 6100', 'ef-6100' and 'EF6100' are the same container."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    key = re.sub(r"[\s\-]", "", str(value)).upper()
    return key or None


def region(country: object) -> str:
    if country is None or (isinstance(country, float) and pd.isna(country)) \
            or str(country).strip() == "":
        return "Unknown"
    return "Domestic" if _norm_header(country) in DOMESTIC else "International"


def normalise_condition(raw: object) -> object:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)) or str(raw).strip() == "":
        return None
    key = _norm_header(raw)
    return CONDITION_SYNONYMS.get(key, str(raw).strip().title())


def load_container_map(path: Path | str | None) -> pd.DataFrame:
    cols = ["ContainerKey", "ContainerFamily", "DefaultShippingCondition"]
    if not path:
        return pd.DataFrame(columns=cols)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["ContainerKey"] = df["ContainerSize"].map(container_key)
    df["DefaultShippingCondition"] = df["DefaultShippingCondition"].map(normalise_condition)
    df["ContainerFamily"] = df["ContainerFamily"].replace("", None)
    return df[cols].drop_duplicates("ContainerKey")


def load_order_rules(path: Path | str | None) -> list[tuple[str, str]]:
    if not path:
        return []
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return [(p.strip().upper(), t.strip()) for p, t in zip(df["OrderPrefix"], df["ProductType"])
            if p.strip()]


def product_type(order_id: object, rules: list[tuple[str, str]]) -> str:
    """RULE: first matching order prefix wins. List longer prefixes first."""
    if order_id is None or (isinstance(order_id, float) and pd.isna(order_id)):
        return "Unmapped"
    text = str(order_id).upper()
    for prefix, kind in rules:
        if text.startswith(prefix):
            return kind
    return "Unmapped"


def enrich(pk: pd.DataFrame, container_map: pd.DataFrame | None = None,
           order_rules: list[tuple[str, str]] | None = None) -> pd.DataFrame:
    """Adds Region, ShippingCondition, ConditionSource, ContainerFamily, ProductType."""
    container_map = container_map if container_map is not None else load_container_map(None)
    out = pk.copy()
    out["Region"] = out["ShipToCountry"].map(region)
    out["ContainerKey"] = out["ContainerSize"].map(container_key)
    out = out.merge(container_map, on="ContainerKey", how="left")
    out["ContainerFamily"] = out["ContainerFamily"].fillna("Unmapped")
    from_data = out["ShippingConditionRaw"].map(normalise_condition)
    from_map = out["DefaultShippingCondition"]
    # RULE: the condition in the data wins; the container map is only a fallback.
    out["ShippingCondition"] = from_data.fillna(from_map).fillna("Unknown")
    out["ConditionSource"] = "Unknown"
    out.loc[from_map.notna(), "ConditionSource"] = "Container map"
    out.loc[from_data.notna(), "ConditionSource"] = "Data"
    out["ProductType"] = out["OrderID"].map(lambda o: product_type(o, order_rules or []))
    return out.drop(columns=["ContainerKey", "DefaultShippingCondition"])


# ---------------------------------------------------------------------------
# The duplicate safe SharePoint load
# ---------------------------------------------------------------------------

@dataclass
class FolderLoad:
    packages: pd.DataFrame
    files: pd.DataFrame
    dropped: dict[str, int] = field(default_factory=dict)


def load_sci_folder(folder: Path | str, *, lookback_days: int = 7,
                    now: datetime | None = None,
                    history_dates: Iterable[date] = (),
                    history_olpns: Iterable[str] = (),
                    config: ColumnConfig | None = None) -> FolderLoad:
    """RULE: mirrors model/daily-shipping/09_SciUploads.m.

    1. Read every export in the folder (not subfolders) modified in the last
       ``lookback_days`` days.
    2. Build packages per file, then keep each oLPN once, from the newest file
       that contains it. A second upload replaces the first instead of adding.
    3. Keep only ship dates inside the same window. SCI fills recent days
       only, so an old export dropped in by mistake cannot add to history.
    4. Drop days the Data Lake already has, and oLPNs it already has under any
       date (guards against a time zone or day boundary difference).
    """
    folder = Path(folder)
    now = now or datetime.now()
    cutoff = now - timedelta(days=lookback_days)
    file_rows, frames = [], []
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix.lower() not in EXPORT_SUFFIXES \
                or path.name.startswith(("~", ".")):
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime)
        used = modified >= cutoff
        lines = read_export(path, config) if used else None
        file_rows.append({"FileName": path.name, "FileModified": modified,
                          "Used": used, "Lines": 0 if lines is None else len(lines)})
        if used:
            lines = lines.assign(FileName=path.name, FileModified=modified)
            frames.append(lines_to_packages(lines, keys=("FileName", "FileModified")))
    files = pd.DataFrame(file_rows, columns=["FileName", "FileModified", "Used", "Lines"])
    if not frames:
        return FolderLoad(_empty_packages(), files, {})

    per_file = pd.concat(frames, ignore_index=True)
    newest = (per_file.sort_values(["FileModified", "FileName"], ascending=False, kind="stable")
              .drop_duplicates("OLPN", keep="first"))
    dropped = {"older copies of an oLPN": len(per_file) - len(newest)}

    too_old = newest["ShipDate"] < pd.Timestamp(cutoff.date())
    dropped["ship date before the window"] = int(too_old.sum())
    newest = newest[~too_old]

    hist_dates = {pd.Timestamp(d).normalize() for d in history_dates}
    in_hist_day = newest["ShipDate"].isin(hist_dates)
    dropped["day already in Data Lake"] = int(in_hist_day.sum())
    kept = newest[~in_hist_day]

    hist_olpns = {normalise_id(o) for o in history_olpns}
    in_hist_olpn = kept["OLPN"].isin(hist_olpns)
    dropped["oLPN already in Data Lake"] = int(in_hist_olpn.sum())
    kept = kept[~in_hist_olpn].reset_index(drop=True)

    files["PackagesKept"] = files["FileName"].map(kept["FileName"].value_counts()).fillna(0).astype(int)
    return FolderLoad(kept, files, dropped)


def _empty_packages() -> pd.DataFrame:
    return lines_to_packages(clean_lines(pd.DataFrame(columns=list(CANONICAL))))


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------

def daily_summary(pk: pd.DataFrame, by: Sequence[str] = ()) -> pd.DataFrame:
    """Packages, Orders and Kits per ship date (and per ``by`` columns).

    Packages = distinct oLPNs, Orders = distinct orders, Kits = sum of kits.
    Same definitions as the DAX measures.
    """
    keys = ["ShipDate", *by]
    g = pk.groupby(keys, dropna=False)
    out = pd.DataFrame({
        "Packages": g["OLPN"].nunique(),
        "Orders": g["OrderID"].nunique(),
        "Kits": g["KitQty"].sum(min_count=1),
    }).reset_index()
    return out.sort_values(keys).reset_index(drop=True)


def same_weekday(daily: pd.Series, day: date | str, weeks: int = 26) -> dict:
    """Compare one day with the same weekday over the previous ``weeks`` weeks.

    ``daily`` is a measure indexed by date. Weekdays with no shipments (a
    holiday) are skipped, the same way AVERAGEX skips blanks in DAX.
    """
    day = pd.Timestamp(day).normalize()
    series = daily.copy()
    series.index = pd.to_datetime(series.index).normalize()
    prior = [day - pd.Timedelta(weeks=k) for k in range(1, weeks + 1)]
    values = series.reindex(prior).dropna()
    values = values[values != 0]
    current = series.get(day)
    result = {"date": day.date(), "weekday": day.day_name(), "value": current,
              "comparable_days": len(values),
              "average": float(values.mean()) if len(values) else None,
              "min": float(values.min()) if len(values) else None,
              "max": float(values.max()) if len(values) else None}
    if current is not None and result["average"]:
        result["vs_average_pct"] = (current - result["average"]) / result["average"]
        result["rank"] = int((values > current).sum()) + 1
        result["rank_of"] = len(values) + 1
    return result


# ---------------------------------------------------------------------------
# Reconciliation
# ---------------------------------------------------------------------------

COMPARE_ATTRIBUTES = ("ShipDate", "OrderID", "KitQty", "ShipToCountry", "ShippingCondition",
                      "ContainerSize", "TransportMode", "RFID", "FullCase")


def compare_sources(a: pd.DataFrame, b: pd.DataFrame,
                    label_a: str = "A", label_b: str = "B") -> tuple[dict, pd.DataFrame]:
    """Reconcile two enriched package tables oLPN by oLPN on the days both cover."""
    overlap = sorted(set(a["ShipDate"].dropna()) & set(b["ShipDate"].dropna()))
    merged = a.merge(b, on="OLPN", how="outer", suffixes=(f"_{label_a}", f"_{label_b}"),
                     indicator=True)
    da, db = merged[f"ShipDate_{label_a}"], merged[f"ShipDate_{label_b}"]
    merged = merged[da.isin(overlap) | db.isin(overlap)].copy()

    issues = []
    side = {"left_only": f"only in {label_a}", "right_only": f"only in {label_b}"}
    for key, text in side.items():
        rows = merged[merged["_merge"] == key]
        issues.append(pd.DataFrame({"OLPN": rows["OLPN"], "Issue": text,
                                    label_a: rows[f"ShipDate_{label_a}"].astype(str),
                                    label_b: rows[f"ShipDate_{label_b}"].astype(str)}))
    both = merged[merged["_merge"] == "both"]
    counts = {"overlapping_days": len(overlap),
              f"olpns_{label_a}": int((merged["_merge"] != "right_only").sum()),
              f"olpns_{label_b}": int((merged["_merge"] != "left_only").sum()),
              "in_both": len(both),
              f"only_in_{label_a}": int((merged["_merge"] == "left_only").sum()),
              f"only_in_{label_b}": int((merged["_merge"] == "right_only").sum())}
    for col in COMPARE_ATTRIBUTES:
        va, vb = both[f"{col}_{label_a}"], both[f"{col}_{label_b}"]
        differs = ~((va == vb) | (va.isna() & vb.isna()))
        counts[f"differs_{col}"] = int(differs.sum())
        rows = both[differs]
        issues.append(pd.DataFrame({"OLPN": rows["OLPN"], "Issue": f"{col} differs",
                                    label_a: rows[f"{col}_{label_a}"].astype(str),
                                    label_b: rows[f"{col}_{label_b}"].astype(str)}))
    return counts, pd.concat(issues, ignore_index=True)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def _load_enriched(path: str, args: argparse.Namespace) -> pd.DataFrame:
    config = ColumnConfig.load(args.columns)
    lines = read_export(path, config, sheet=args.sheet)
    return enrich(lines_to_packages(lines), load_container_map(args.container_map),
                  load_order_rules(args.order_rules))


def _print_table(df: pd.DataFrame) -> None:
    print(df.to_string(index=False) if len(df) else "(none)")


def cmd_summary(args: argparse.Namespace) -> int:
    pk = _load_enriched(args.file, args)
    conflicts = int(pk["ConflictFlag"].sum())
    print(f"{args.file}: {len(pk):,} packages (distinct oLPNs), "
          f"{pk['ShipDate'].min():%Y-%m-%d} to {pk['ShipDate'].max():%Y-%m-%d}")
    if conflicts:
        print(f"  {conflicts:,} oLPNs have lines that disagree on order, country, "
              f"condition or container (ConflictFlag)")
    by_year = pk.groupby(pk["ShipDate"].dt.year)["OLPN"].nunique()
    print("\nDistinct oLPNs per year")
    _print_table(by_year.rename("Packages").reset_index().rename(columns={"ShipDate": "Year"}))

    status = 0
    if args.expect_olpns:
        actual = int(by_year.get(args.year, 0))
        diff = actual - args.expect_olpns
        pct = diff / args.expect_olpns
        ok = abs(pct) <= args.tolerance / 100
        status = 0 if ok else 1
        print(f"\nBenchmark {args.year}: expected {args.expect_olpns:,}, got {actual:,} "
              f"({diff:+,}, {pct:+.2%}) -> {'PASS' if ok else 'CHECK'} "
              f"at {args.tolerance}% tolerance")

    daily = daily_summary(pk, by=("Region", "ShippingCondition"))
    if args.dates:
        wanted = pd.to_datetime(args.dates).normalize()
        print("\nSelected days by region and shipping condition")
        _print_table(daily[daily["ShipDate"].isin(wanted)])
        totals = daily_summary(pk).set_index("ShipDate")["Packages"]
        print("\nSame weekday comparison, packages, previous 26 weeks")
        _print_table(pd.DataFrame([same_weekday(totals, d) for d in wanted]))
    if args.out:
        daily.to_csv(args.out, index=False)
        print(f"\nDaily summary written to {args.out}")
    return status


def cmd_compare(args: argparse.Namespace) -> int:
    a = _load_enriched(args.file_a, args)
    b = _load_enriched(args.file_b, args)
    counts, issues = compare_sources(a, b, args.label_a, args.label_b)
    print(f"Reconciliation on {counts['overlapping_days']} overlapping day(s)")
    for key, value in counts.items():
        print(f"  {key:<28}{value:>10,}")
    summary = issues.groupby("Issue").size().rename("oLPNs").reset_index()
    print("\nIssues")
    _print_table(summary)
    if args.out:
        issues.to_csv(args.out, index=False)
        print(f"\noLPN level detail written to {args.out}")
    return 0


def cmd_folder(args: argparse.Namespace) -> int:
    history_dates, history_olpns = [], []
    if args.history:
        hist = _load_enriched(args.history, args)
        history_dates, history_olpns = hist["ShipDate"].dropna().unique(), hist["OLPN"]
    load = load_sci_folder(args.dir, lookback_days=args.lookback_days,
                           history_dates=history_dates, history_olpns=history_olpns,
                           config=ColumnConfig.load(args.columns))
    print("Files")
    _print_table(load.files)
    print("\nDropped")
    for reason, n in load.dropped.items():
        print(f"  {reason:<28}{n:>10,}")
    pk = enrich(load.packages, load_container_map(args.container_map),
                load_order_rules(args.order_rules))
    print(f"\nKept {len(pk):,} packages")
    _print_table(daily_summary(pk, by=("Region",)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--columns", help="column name config (default: %(default)s)",
                        default=str(DEFAULT_COLUMNS))
    common.add_argument("--sheet", help="Excel sheet name, default the first sheet")
    common.add_argument("--container-map", help="container_size_map.csv")
    common.add_argument("--order-rules", help="order_type_rules.csv")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("summary", parents=[common], help="totals and benchmark check")
    s.add_argument("file")
    s.add_argument("--year", type=int, default=date.today().year)
    s.add_argument("--expect-olpns", type=int, help="benchmark distinct oLPNs for --year")
    s.add_argument("--tolerance", type=float, default=0.5, help="percent, default 0.5")
    s.add_argument("--dates", nargs="*", help="days to show, YYYY-MM-DD")
    s.add_argument("--out", help="write the daily summary CSV here")
    s.set_defaults(func=cmd_summary)

    c = sub.add_parser("compare", parents=[common], help="reconcile two exports")
    c.add_argument("file_a")
    c.add_argument("file_b")
    c.add_argument("--label-a", default="lake")
    c.add_argument("--label-b", default="sci")
    c.add_argument("--out", help="write oLPN level issues CSV here")
    c.set_defaults(func=cmd_compare)

    f = sub.add_parser("folder", parents=[common], help="simulate the SharePoint load")
    f.add_argument("dir")
    f.add_argument("--history", help="Data Lake extract covering recent days")
    f.add_argument("--lookback-days", type=int, default=7)
    f.set_defaults(func=cmd_folder)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
