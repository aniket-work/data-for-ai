"""Structure-aware spreadsheet parser, unit normalizer, checksum verifier,
and DuckDB + footnote catalog builder for Boreal Harvest Foods."""
import re
from pathlib import Path
from typing import Any
import duckdb
import openpyxl

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def unmerge_sheet_to_grid(ws) -> tuple[list[list[Any]], list[dict]]:
    """Return a 2D list with all merged cell ranges propagated to every covered cell,
    plus metadata about every merged range for inspection."""
    max_r = ws.max_row or 0
    max_c = ws.max_column or 0
    grid = [[ws.cell(r, c).value for c in range(1, max_c + 1)] for r in range(1, max_r + 1)]
    merges = []
    for rng in ws.merged_cells.ranges:
        val = ws.cell(rng.min_row, rng.min_col).value
        merges.append({
            "range": str(rng),
            "min_row": rng.min_row,
            "max_row": rng.max_row,
            "min_col": rng.min_col,
            "max_col": rng.max_col,
            "value": str(val) if val is not None else "",
        })
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                grid[r - 1][c - 1] = val
    return grid, merges


def detect_unit_metadata(grid: list[list[Any]], sheet_name: str, filename: str) -> dict:
    """Scan banner/header rows for explicit currency & weight unit annotations."""
    top_text = " ".join(
        str(cell) for row in grid[:6] for cell in row if cell is not None
    )
    currency_unit = "USD"
    currency_mult = 1.0
    if re.search(r"\(\$M\)|USD\s*Millions|Rev_USD_M|Turnover_M_USD|_M_USD", top_text, re.I):
        currency_unit = "$M"
        currency_mult = 1_000_000.0
    elif re.search(r"\(\$K\)|USD\s*Thousands", top_text, re.I):
        currency_unit = "$K"
        currency_mult = 1_000.0

    weight_unit = "kg"
    weight_mult = 1.0
    if re.search(r"\(MT\)|Metric\s*Tons", top_text, re.I):
        weight_unit = "MT"
        weight_mult = 1_000.0
    elif re.search(r"\(kg\)|Weight_kg|Kilograms", top_text, re.I):
        weight_unit = "kg"
        weight_mult = 1.0

    quarter = "Q1 2026" if "Q1_2026" in filename else ("Q2 2026" if "Q2_2026" in filename else "FY2026")
    region = "North America" if "NorthAmerica" in filename else ("Europe" if "Europe" in filename else "Global")
    return {
        "file": filename,
        "sheet": sheet_name,
        "quarter": quarter,
        "region": region,
        "currency_unit": currency_unit,
        "currency_mult": currency_mult,
        "weight_unit": weight_unit,
        "weight_mult": weight_mult,
    }


def extract_footnotes(grid: list[list[Any]], meta: dict) -> list[dict]:
    """Extract embedded footnotes (*Note...) and KPI callouts from a sheet grid."""
    notes = []
    seen = set()
    for r_idx, row in enumerate(grid, start=1):
        non_empty = [str(c).strip() for c in row if c is not None and str(c).strip()]
        if not non_empty:
            continue
        first = non_empty[0]
        if first.startswith("*") or (first == "KPI Highlight:" and len(non_empty) > 1):
            text = " ".join(dict.fromkeys(non_empty))
            if text not in seen:
                seen.add(text)
                notes.append({
                    "id": f"{meta['file']}::{meta['sheet']}::R{r_idx}",
                    "file": meta["file"],
                    "sheet": meta["sheet"],
                    "quarter": meta["quarter"],
                    "region": meta["region"],
                    "row": r_idx,
                    "kind": "footnote",
                    "text": f"[{meta['quarter']} | {meta['region']} | {meta['sheet']}] {text}",
                })
    return notes


def parse_all_workbooks(data_dir: Path = DATA_DIR) -> dict:
    """Parse all 5 Boreal Harvest Foods workbooks into normalized records,
    checksums, unit catalog, footnotes, and raw inspection metadata."""
    revenue_rows = []
    volume_rows = []
    footnotes = []
    unit_catalog = []
    checksums = []
    sheet_previews = []

    for xlsx_path in sorted(data_dir.glob("*.xlsx")):
        wb = openpyxl.load_workbook(xlsx_path, data_only=True)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            grid, merges = unmerge_sheet_to_grid(ws)
            meta = detect_unit_metadata(grid, sheet_name, xlsx_path.name)
            unit_catalog.append({**meta, "merged_ranges": len(merges), "rows": len(grid), "cols": len(grid[0]) if grid else 0})

            sheet_previews.append({
                "file": xlsx_path.name,
                "sheet": sheet_name,
                "meta": meta,
                "merges": merges,
                "grid": [[("" if c is None else c) for c in row] for row in grid[:18]],
            })

            footnotes.extend(extract_footnotes(grid, meta))

            # Irregular narrative / policy workbook
            if xlsx_path.name == "FY2026_Executive_Notes_and_Policies.xlsx":
                headers = [str(c).strip() if c is not None else "" for c in grid[1]]
                for r_idx, row in enumerate(grid[2:], start=3):
                    if not any(row):
                        continue
                    parts = [f"{h}: {v}" for h, v in zip(headers, row) if h and v is not None]
                    footnotes.append({
                        "id": f"{xlsx_path.name}::{sheet_name}::R{r_idx}",
                        "file": xlsx_path.name,
                        "sheet": sheet_name,
                        "quarter": str(row[0]) if sheet_name == "Variance_Commentary" else "FY2026",
                        "region": "Global",
                        "row": r_idx,
                        "kind": "policy" if sheet_name == "Accounting_Policies" else "commentary",
                        "text": f"[{sheet_name}] " + " | ".join(parts),
                    })
                continue

            # Revenue sheets (heterogeneous schemas across NA Q1, NA Q2, EU Q1, EU Q2!)
            if sheet_name in ("Regional_Revenue", "EU_Financials"):
                mult = meta["currency_mult"]
                sheet_rev_sum = 0.0
                declared_grand_total = None

                # Locate header row dynamically
                hdr_idx = None
                for i, row in enumerate(grid):
                    joined = " ".join(str(c) for c in row if c is not None)
                    if any(k in joined for k in ("Territory", "Region_Code")) and any(
                        k in joined for k in ("Gross Sales", "Rev_USD_M", "Turnover_M_USD")
                    ):
                        hdr_idx = i
                        break
                if hdr_idx is None:
                    continue

                # Build canonical column map from multi-row header block (hdr_idx-1..hdr_idx+1)
                col_headers = []
                for c in range(len(grid[hdr_idx])):
                    pieces = []
                    for r_off in (hdr_idx - 1, hdr_idx, hdr_idx + 1):
                        if 0 <= r_off < len(grid):
                            v = grid[r_off][c]
                            # Stop if r_off == hdr_idx+1 is already data (numeric in later cols or territory name)
                            if r_off == hdr_idx + 1 and (isinstance(v, (int, float)) or (v is not None and not str(v).startswith("("))):
                                continue
                            if v is not None and str(v).strip() and str(v).strip() not in pieces:
                                pieces.append(str(v).strip())
                    col_headers.append(" / ".join(pieces))

                # Determine data start row (skip unit-only row like "($K)")
                data_start = hdr_idx + 1
                if data_start < len(grid) and any(str(c).strip() in ("($K)", "($M)", "(%)") for c in grid[data_start] if c is not None):
                    data_start += 1

                for row in grid[data_start:]:
                    first = str(row[0]).strip() if row[0] is not None else ""
                    if not first or first.startswith("*"):
                        continue
                    if first.lower().startswith("subtotal"):
                        continue
                    if first.lower().startswith("grand total") or first.lower().startswith("total "):
                        # Extract declared frozen gross total for reconciliation checksum
                        nums = [v for v in row if isinstance(v, (int, float))]
                        if nums:
                            declared_grand_total = round(nums[0] * mult, 2)
                        continue

                    # Map heterogeneous columns cleanly
                    if meta["region"] == "North America" and meta["quarter"] == "Q1 2026":
                        rec = {
                            "quarter": meta["quarter"], "region": meta["region"],
                            "territory": str(row[0]), "sub_region": str(row[1]), "channel": str(row[2]),
                            "frozen_gross_usd": round(float(row[3]) * mult, 2),
                            "frozen_returns_usd": round(float(row[4]) * mult, 2),
                            "promo_discount_usd": 0.0,
                            "dry_gross_usd": round(float(row[5]) * mult, 2),
                            "dry_returns_usd": round(float(row[6]) * mult, 2),
                            "net_margin_pct": float(row[7]),
                            "source_unit": meta["currency_unit"], "source_file": xlsx_path.name,
                        }
                    elif meta["region"] == "North America" and meta["quarter"] == "Q2 2026":
                        rec = {
                            "quarter": meta["quarter"], "region": meta["region"],
                            "territory": str(row[0]), "sub_region": str(row[1]), "channel": str(row[2]),
                            "frozen_gross_usd": round(float(row[3]) * mult, 2),
                            "frozen_returns_usd": round(float(row[4]) * mult, 2),
                            "promo_discount_usd": round(float(row[5]) * mult, 2),
                            "dry_gross_usd": round(float(row[6]) * mult, 2),
                            "dry_returns_usd": round(float(row[7]) * mult, 2),
                            "net_margin_pct": float(row[8]),
                            "source_unit": meta["currency_unit"], "source_file": xlsx_path.name,
                        }
                    elif meta["region"] == "Europe" and meta["quarter"] == "Q1 2026":
                        rec = {
                            "quarter": meta["quarter"], "region": meta["region"],
                            "territory": str(row[0]), "sub_region": "Europe", "channel": str(row[1]),
                            "frozen_gross_usd": round(float(row[2]) * mult, 2),
                            "frozen_returns_usd": round(float(row[3]) * mult, 2),
                            "promo_discount_usd": 0.0,
                            "dry_gross_usd": round(float(row[4]) * mult, 2),
                            "dry_returns_usd": round(float(row[5]) * mult, 2),
                            "net_margin_pct": float(row[6]),
                            "source_unit": meta["currency_unit"], "source_file": xlsx_path.name,
                        }
                    else:  # Europe Q2 (has blank spacer column at index 3!)
                        rec = {
                            "quarter": meta["quarter"], "region": meta["region"],
                            "territory": str(row[0]), "sub_region": "Europe", "channel": str(row[1]),
                            "frozen_gross_usd": round(float(row[2]) * mult, 2),
                            "frozen_returns_usd": round(float(row[4]) * mult, 2),
                            "promo_discount_usd": 0.0,
                            "dry_gross_usd": round(float(row[5]) * mult, 2),
                            "dry_returns_usd": round(float(row[6]) * mult, 2),
                            "net_margin_pct": float(row[7]),
                            "source_unit": meta["currency_unit"], "source_file": xlsx_path.name,
                        }
                    revenue_rows.append(rec)
                    sheet_rev_sum += rec["frozen_gross_usd"]

                checksums.append({
                    "file": xlsx_path.name,
                    "sheet": sheet_name,
                    "parsed_frozen_gross_usd": round(sheet_rev_sum, 2),
                    "workbook_grand_total_usd": declared_grand_total,
                    "matched": declared_grand_total is not None and abs(sheet_rev_sum - declared_grand_total) < 1.0,
                })

            # Cold-chain volume sheets (MT vs kg + vertically merged category cells!)
            elif sheet_name in ("ColdChain_Volumes", "EMEA_Logistics_KG"):
                w_mult = meta["weight_mult"]
                for row in grid[2:]:
                    first = str(row[0]).strip() if row[0] is not None else ""
                    if not first or first.startswith("*") or first.lower().startswith("total"):
                        continue
                    volume_rows.append({
                        "quarter": meta["quarter"],
                        "region": meta["region"],
                        "category": first,
                        "territory": str(row[1]).strip(),
                        "volume_kg": round(float(row[2]) * w_mult, 2),
                        "spoilage_pct": float(row[3]),
                        "source_unit": meta["weight_unit"],
                        "source_file": xlsx_path.name,
                    })

    return {
        "revenue_rows": revenue_rows,
        "volume_rows": volume_rows,
        "footnotes": footnotes,
        "unit_catalog": unit_catalog,
        "checksums": checksums,
        "sheet_previews": sheet_previews,
    }


def build_duckdb(parsed: dict) -> duckdb.DuckDBPyConnection:
    """Load normalized Boreal Harvest Foods tables into an in-memory DuckDB instance."""
    con = duckdb.connect(":memory:")
    con.execute("""
        CREATE TABLE fact_revenue_usd (
            quarter VARCHAR, region VARCHAR, territory VARCHAR, sub_region VARCHAR,
            channel VARCHAR, frozen_gross_usd DOUBLE, frozen_returns_usd DOUBLE,
            promo_discount_usd DOUBLE, dry_gross_usd DOUBLE, dry_returns_usd DOUBLE,
            net_margin_pct DOUBLE, source_unit VARCHAR, source_file VARCHAR
        )
    """)
    con.executemany(
        "INSERT INTO fact_revenue_usd VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [tuple(r.values()) for r in parsed["revenue_rows"]],
    )

    con.execute("""
        CREATE TABLE fact_coldchain_kg (
            quarter VARCHAR, region VARCHAR, category VARCHAR, territory VARCHAR,
            volume_kg DOUBLE, spoilage_pct DOUBLE, source_unit VARCHAR, source_file VARCHAR
        )
    """)
    con.executemany(
        "INSERT INTO fact_coldchain_kg VALUES (?,?,?,?,?,?,?,?)",
        [tuple(r.values()) for r in parsed["volume_rows"]],
    )
    return con


if __name__ == "__main__":
    parsed = parse_all_workbooks()
    con = build_duckdb(parsed)
    print(f"Revenue rows: {len(parsed['revenue_rows'])}, Volume rows: {len(parsed['volume_rows'])}, Footnotes/Policies: {len(parsed['footnotes'])}")
    print("Checksums:", parsed["checksums"])
    print("Global Q1 Frozen USD:", con.execute("SELECT SUM(frozen_gross_usd) FROM fact_revenue_usd WHERE quarter='Q1 2026'").fetchone()[0])
    print("Global Q1 Volume kg:", con.execute("SELECT SUM(volume_kg) FROM fact_coldchain_kg WHERE quarter='Q1 2026'").fetchone()[0])
