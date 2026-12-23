"""Generate 5 realistic messy enterprise .xlsx workbooks for Boreal Harvest Foods
and 40 labeled benchmark questions across 5 evaluation buckets."""
import json
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HDR_FILL = PatternFill("solid", fgColor="1E293B")
SUB_FILL = PatternFill("solid", fgColor="334155")
TOT_FILL = PatternFill("solid", fgColor="0F172A")
KPI_FILL = PatternFill("solid", fgColor="172554")
NOTE_FILL = PatternFill("solid", fgColor="FFFBEB")
HDR_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Calibri", size=11, bold=True, color="0F172A")
TOT_FONT = Font(name="Calibri", size=11, bold=True, color="F8FAFC")
NOTE_FONT = Font(name="Calibri", size=10, italic=True, color="78350F")
THIN = Side(border_style="thin", color="CBD5E1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def style_range(ws, cell_range, font=None, fill=None, align=None):
    for row in ws[cell_range]:
        for c in row:
            if font:
                c.font = font
            if fill:
                c.fill = fill
            if align:
                c.alignment = align
            c.border = BORDER


# ---------------------------------------------------------------------------
# Canonical ground-truth business data (in USD exact and kg exact)
# ---------------------------------------------------------------------------
# North America reports revenue in $K (USD Thousands) and cold-chain volume in MT (Metric Tons = 1,000 kg)
# Europe reports revenue in $M (USD Millions) and cold-chain volume in kg (Kilograms)

NA_Q1_REV = [
    # territory, region_group, channel, frozen_gross_k, frozen_returns_k, dry_gross_k, dry_returns_k, net_margin_pct
    ("Canada East", "Canada", "Retail", 1840.0, 62.0, 920.0, 18.0, 21.4),
    ("Canada West", "Canada", "Foodservice", 1420.0, 95.0, 680.0, 14.0, 17.8),
    ("US Pacific", "US", "Retail", 2310.0, 48.0, 1190.0, 22.0, 24.6),
    ("US Mountain", "US", "Foodservice", 1180.0, 31.0, 740.0, 15.0, 22.1),
    ("US Midwest", "US", "Retail", 1650.0, 44.0, 1050.0, 19.0, 23.0),
]

NA_Q2_REV = [
    # Q2 adds Promo_Discount ($K) column and shifts layout!
    # territory, region_group, channel, frozen_gross_k, frozen_returns_k, promo_disc_k, dry_gross_k, dry_returns_k, net_margin_pct
    ("Canada East", "Canada", "Retail", 1960.0, 38.0, 45.0, 980.0, 16.0, 23.2),
    ("Canada West", "Canada", "Foodservice", 1710.0, 34.0, 30.0, 730.0, 12.0, 22.5),
    ("US Pacific", "US", "Retail", 2590.0, 41.0, 60.0, 1280.0, 20.0, 25.8),
    ("US Mountain", "US", "Foodservice", 1240.0, 26.0, 25.0, 790.0, 14.0, 22.9),
    ("US Midwest", "US", "Retail", 1720.0, 39.0, 40.0, 1110.0, 18.0, 23.4),
]

EU_Q1_REV = [
    # Reported in $M (USD Millions)! Renamed columns: Region_Code, Rev_USD_M (gross), Returns_USD_M, Category
    # territory, region_group, channel, frozen_gross_m, frozen_returns_m, dry_gross_m, dry_returns_m, net_margin_pct
    ("Nordics", "Europe", "Retail", 1.95, 0.05, 1.12, 0.02, 24.1),
    ("Benelux", "Europe", "Foodservice", 1.62, 0.09, 0.88, 0.03, 18.9),
    ("DACH", "Europe", "Retail", 2.48, 0.06, 1.34, 0.03, 25.2),
    ("Iberia", "Europe", "Foodservice", 1.31, 0.04, 0.79, 0.02, 21.7),
]

EU_Q2_REV = [
    # Reported in $M (USD Millions), renamed header Turnover_M_USD, extra spacer column!
    ("Nordics", "Europe", "Retail", 2.12, 0.04, 1.18, 0.02, 24.8),
    ("Benelux", "Europe", "Foodservice", 1.89, 0.04, 0.94, 0.02, 22.4),
    ("DACH", "Europe", "Retail", 2.61, 0.05, 1.42, 0.03, 25.6),
    ("Iberia", "Europe", "Foodservice", 1.19, 0.07, 0.83, 0.02, 18.3),
]

# Cold-chain volumes: NA in Metric Tons (MT), EU in Kilograms (kg)
NA_Q1_VOL = [
    ("Berries", "Canada East", 142.5, 1.8),
    ("Berries", "Canada West", 118.0, 4.2),
    ("Berries", "US Pacific", 215.0, 1.4),
    ("Dairy", "Canada East", 188.0, 1.6),
    ("Dairy", "US Midwest", 204.5, 1.5),
]

NA_Q2_VOL = [
    ("Berries", "Canada East", 156.0, 1.5),
    ("Berries", "Canada West", 148.5, 1.7),
    ("Berries", "US Pacific", 242.0, 1.3),
    ("Dairy", "Canada East", 195.0, 1.4),
    ("Dairy", "US Midwest", 212.0, 1.4),
]

EU_Q1_VOL = [
    # category, territory, volume_kg, spoilage_pct
    ("Berries", "Nordics", 134000, 1.6),
    ("Berries", "Benelux", 109500, 3.8),
    ("Dairy", "DACH", 228000, 1.3),
    ("Dairy", "Iberia", 121000, 1.9),
]

EU_Q2_VOL = [
    ("Berries", "Nordics", 141000, 1.5),
    ("Berries", "Benelux", 132000, 1.6),
    ("Dairy", "DACH", 236500, 1.2),
    ("Dairy", "Iberia", 114000, 3.4),
]


def build_na_q1():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Regional_Revenue"

    # Title + Unit annotation banner (merged across A1:H1 and A2:H2)
    ws.merge_cells("A1:H1")
    ws["A1"] = "BOREAL HARVEST FOODS — NORTH AMERICA Q1 2026 OPERATING REVENUE"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    ws["A1"].fill = TOT_FILL

    ws.merge_cells("A2:H2")
    ws["A2"] = "Unit Annotation: All dollar figures in USD Thousands ($K) | Margin in Percent (%)"
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="FDE68A")
    ws["A2"].fill = SUB_FILL

    # 3-row hierarchical merged headers (rows 3, 4, 5)
    ws.merge_cells("A3:C3")
    ws["A3"] = "Territory & Channel"
    ws.merge_cells("D3:E3")
    ws["D3"] = "Frozen & Chilled"
    ws.merge_cells("F3:G3")
    ws["F3"] = "Dry Pantry"
    ws["H3"] = "Profitability"

    ws.merge_cells("A4:A5")
    ws["A4"] = "Territory"
    ws.merge_cells("B4:B5")
    ws["B4"] = "Sub-Region"
    ws.merge_cells("C4:C5")
    ws["C4"] = "Channel"
    ws["D4"] = "Gross Sales"
    ws["E4"] = "Returns"
    ws["F4"] = "Gross Sales"
    ws["G4"] = "Returns"
    ws["H4"] = "Net Margin"

    ws["D5"] = "($K)"
    ws["E5"] = "($K)"
    ws["F5"] = "($K)"
    ws["G5"] = "($K)"
    ws["H5"] = "(%)"

    style_range(ws, "A3:H5", font=HDR_FONT, fill=HDR_FILL, align=Alignment(horizontal="center", vertical="center"))

    r = 6
    # Canada rows + Subtotal
    can_rows = [x for x in NA_Q1_REV if x[1] == "Canada"]
    us_rows = [x for x in NA_Q1_REV if x[1] == "US"]
    for row in can_rows:
        ws.append(list(row))
        r += 1
    ws.append([
        "Subtotal - Canada", "Canada", "All",
        sum(x[3] for x in can_rows), sum(x[4] for x in can_rows),
        sum(x[5] for x in can_rows), sum(x[6] for x in can_rows),
        round(sum(x[7] for x in can_rows) / len(can_rows), 2),
    ])
    style_range(ws, f"A{r}:H{r}", font=BOLD_FONT, fill=PatternFill("solid", fgColor="E2E8F0"))
    r += 1

    for row in us_rows:
        ws.append(list(row))
        r += 1
    ws.append([
        "Subtotal - US", "US", "All",
        sum(x[3] for x in us_rows), sum(x[4] for x in us_rows),
        sum(x[5] for x in us_rows), sum(x[6] for x in us_rows),
        round(sum(x[7] for x in us_rows) / len(us_rows), 2),
    ])
    style_range(ws, f"A{r}:H{r}", font=BOLD_FONT, fill=PatternFill("solid", fgColor="E2E8F0"))
    r += 1

    ws.append([
        "Grand Total - North America", "North America", "All",
        sum(x[3] for x in NA_Q1_REV), sum(x[4] for x in NA_Q1_REV),
        sum(x[5] for x in NA_Q1_REV), sum(x[6] for x in NA_Q1_REV),
        round(sum(x[7] for x in NA_Q1_REV) / len(NA_Q1_REV), 2),
    ])
    style_range(ws, f"A{r}:H{r}", font=TOT_FONT, fill=TOT_FILL)
    r += 2

    # Footnotes
    notes = [
        "*Note 1 (Canada East): Q1 Frozen Gross Sales include a one-time $180K winter-storm emergency restocking credit from Manitoba Grocers.",
        "*Note 2 (Canada West): March cold-chain spoilage spiked to 4.2% (above the 2.5% SLA cap) due to Compressor Bay 4 thermal valve failure at the Winnipeg hub, driving $95K in frozen returns and compressing Canada West net margin to 17.8%.",
        "*Note 3 (Reporting Basis): North America reports all revenue lines in USD Thousands ($K). Consolidations with Europe ($M) must normalize units before summation.",
    ]
    for n in notes:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        ws.cell(r, 1, n).font = NOTE_FONT
        ws.cell(r, 1).fill = NOTE_FILL
        r += 1

    # Sheet 2: ColdChain_Volumes (vertically merged category cells, MT units)
    ws2 = wb.create_sheet("ColdChain_Volumes")
    ws2.merge_cells("A1:D1")
    ws2["A1"] = "NORTH AMERICA Q1 2026 COLD-CHAIN SHIPPED VOLUMES (METRIC TONS, MT)"
    ws2["A1"].font = HDR_FONT
    ws2["A1"].fill = TOT_FILL
    ws2.append(["Product Category", "Territory", "Shipped Volume (MT)", "Spoilage Rate (%)"])
    style_range(ws2, "A2:D2", font=HDR_FONT, fill=HDR_FILL)
    for row in NA_Q1_VOL:
        ws2.append(list(row))
    # Vertically merge Product Category cells (A3:A5 Berries, A6:A7 Dairy)
    ws2.merge_cells("A3:A5")
    ws2.merge_cells("A6:A7")
    ws2.append(["Total North America", "All", sum(x[2] for x in NA_Q1_VOL), round(sum(x[3] for x in NA_Q1_VOL) / len(NA_Q1_VOL), 2)])
    style_range(ws2, "A8:D8", font=TOT_FONT, fill=TOT_FILL)
    ws2.merge_cells("A10:D10")
    ws2["A10"] = "*Volume Note: 1 Metric Ton (MT) = 1,000 kg. Canada West berry spoilage (4.2%) triggered automatic SLA credit review under Policy COLD-04."
    ws2["A10"].font = NOTE_FONT

    wb.save(DATA_DIR / "Q1_2026_NorthAmerica_Ops.xlsx")


def build_na_q2():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Regional_Revenue"

    ws.merge_cells("A1:I1")
    ws["A1"] = "BOREAL HARVEST FOODS — NORTH AMERICA Q2 2026 OPERATING REVENUE"
    ws["A1"].font = HDR_FONT
    ws["A1"].fill = TOT_FILL

    ws.merge_cells("A2:I2")
    ws["A2"] = "Unit Annotation: USD Thousands ($K) | New Promo_Discount ($K) column added in Q2"
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="FDE68A")
    ws["A2"].fill = SUB_FILL

    # Shifted columns compared to Q1! (Inserted Promo Discount in col F)
    ws.merge_cells("A3:C3")
    ws["A3"] = "Territory & Channel"
    ws.merge_cells("D3:F3")
    ws["D3"] = "Frozen & Chilled"
    ws.merge_cells("G3:H3")
    ws["G3"] = "Dry Pantry"
    ws["I3"] = "Profitability"

    ws.append(["Territory", "Sub-Region", "Channel", "Gross Sales ($K)", "Returns ($K)", "Promo Discount ($K)", "Gross Sales ($K)", "Returns ($K)", "Net Margin (%)"])
    style_range(ws, "A3:I4", font=HDR_FONT, fill=HDR_FILL, align=Alignment(horizontal="center", vertical="center"))

    can_rows = [x for x in NA_Q2_REV if x[1] == "Canada"]
    us_rows = [x for x in NA_Q2_REV if x[1] == "US"]
    for row in can_rows:
        ws.append(list(row))
    ws.append([
        "Subtotal - Canada", "Canada", "All",
        sum(x[3] for x in can_rows), sum(x[4] for x in can_rows), sum(x[5] for x in can_rows),
        sum(x[6] for x in can_rows), sum(x[7] for x in can_rows),
        round(sum(x[8] for x in can_rows) / len(can_rows), 2),
    ])
    for row in us_rows:
        ws.append(list(row))
    ws.append([
        "Subtotal - US", "US", "All",
        sum(x[3] for x in us_rows), sum(x[4] for x in us_rows), sum(x[5] for x in us_rows),
        sum(x[6] for x in us_rows), sum(x[7] for x in us_rows),
        round(sum(x[8] for x in us_rows) / len(us_rows), 2),
    ])
    ws.append([
        "Grand Total - North America", "North America", "All",
        sum(x[3] for x in NA_Q2_REV), sum(x[4] for x in NA_Q2_REV), sum(x[5] for x in NA_Q2_REV),
        sum(x[6] for x in NA_Q2_REV), sum(x[7] for x in NA_Q2_REV),
        round(sum(x[8] for x in NA_Q2_REV) / len(NA_Q2_REV), 2),
    ])

    r = ws.max_row + 2
    notes = [
        "*Note 1 (Canada West Recovery): Winnipeg Compressor Bay 4 replacement completed April 4, cutting frozen returns from $95K in Q1 to $34K in Q2 and restoring net margin to 22.5%.",
        "*Note 2 (US Pacific Expansion): Opened the Tacoma automated blast-chill annex in May 2026, lifting US Pacific Frozen Gross Sales by +$280K QoQ.",
    ]
    for n in notes:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=9)
        ws.cell(r, 1, n).font = NOTE_FONT
        r += 1

    ws2 = wb.create_sheet("ColdChain_Volumes")
    ws2.merge_cells("A1:D1")
    ws2["A1"] = "NORTH AMERICA Q2 2026 COLD-CHAIN SHIPPED VOLUMES (METRIC TONS, MT)"
    ws2.append(["Product Category", "Territory", "Shipped Volume (MT)", "Spoilage Rate (%)"])
    for row in NA_Q2_VOL:
        ws2.append(list(row))
    ws2.merge_cells("A3:A5")
    ws2.merge_cells("A6:A7")
    ws2.append(["Total North America", "All", sum(x[2] for x in NA_Q2_VOL), round(sum(x[3] for x in NA_Q2_VOL) / len(NA_Q2_VOL), 2)])

    wb.save(DATA_DIR / "Q2_2026_NorthAmerica_Ops.xlsx")


def build_eu_q1():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "EU_Financials"

    # Extra executive KPI summary block in rows 1-4 (breaks rigid row-3 SQL loaders!)
    ws.merge_cells("A1:G1")
    ws["A1"] = "BOREAL HARVEST EUROPE — Q1 2026 SUMMARY & REGIONAL P&L"
    ws["A1"].font = HDR_FONT
    ws["A1"].fill = KPI_FILL

    ws["A2"] = "FX Basis:"
    ws["B2"] = "USD Equivalent"
    ws["C2"] = "Reporting Unit:"
    ws["D2"] = "USD Millions ($M)"
    ws["E2"] = "Prepared By:"
    ws["F2"] = "EMEA FP&A"
    ws["A3"] = "KPI Highlight:"
    ws.merge_cells("B3:G3")
    ws["B3"] = "Rotterdam customs inspection backlog delayed 14 reefer containers in February."
    # Row 4 blank spacer
    # Row 5-6 2-row merged header with renamed columns!
    ws.merge_cells("A5:B5")
    ws["A5"] = "EMEA Entity"
    ws.merge_cells("C5:D5")
    ws["C5"] = "Frozen Segment ($M)"
    ws.merge_cells("E5:F5")
    ws["E5"] = "Dry Segment ($M)"
    ws["G5"] = "Margin"

    ws.append(["Region_Code", "Sales_Channel", "Rev_USD_M", "Returns_USD_M", "Dry_Rev_USD_M", "Dry_Returns_USD_M", "Net_Margin_Pct"])
    style_range(ws, "A5:G6", font=HDR_FONT, fill=HDR_FILL, align=Alignment(horizontal="center"))

    for row in EU_Q1_REV:
        # territory, region_group, channel, frozen_gross_m, frozen_returns_m, dry_gross_m, dry_returns_m, net_margin_pct
        ws.append([row[0], row[2], row[3], row[4], row[5], row[6], row[7]])

    ws.append([
        "Total Europe ($M)", "All",
        round(sum(x[3] for x in EU_Q1_REV), 2),
        round(sum(x[4] for x in EU_Q1_REV), 2),
        round(sum(x[5] for x in EU_Q1_REV), 2),
        round(sum(x[6] for x in EU_Q1_REV), 2),
        round(sum(x[7] for x in EU_Q1_REV) / len(EU_Q1_REV), 2),
    ])

    r = ws.max_row + 2
    notes = [
        "*EMEA Note 1 (Benelux): Rotterdam port phytosanitary inspection backlog held 14 chilled berry containers for 72 hours, causing Benelux spoilage to rise to 3.8% and frozen returns to hit $0.09M ($90K).",
        "*EMEA Note 2 (Units): All EMEA financial tables are denominated in USD Millions ($M), NOT $K.",
    ]
    for n in notes:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
        ws.cell(r, 1, n).font = NOTE_FONT
        r += 1

    # Sheet 2: Volumes in Kilograms (kg)!
    ws2 = wb.create_sheet("EMEA_Logistics_KG")
    ws2.merge_cells("A1:D1")
    ws2["A1"] = "EUROPE Q1 2026 COLD-CHAIN VOLUMES (KILOGRAMS, kg)"
    ws2.append(["Line_Item", "Region_Code", "Weight_kg", "Spoilage_Pct"])
    for row in EU_Q1_VOL:
        ws2.append(list(row))
    ws2.merge_cells("A3:A4")
    ws2.merge_cells("A5:A6")
    ws2.append(["Total Europe (kg)", "All", sum(x[2] for x in EU_Q1_VOL), round(sum(x[3] for x in EU_Q1_VOL) / len(EU_Q1_VOL), 2)])

    wb.save(DATA_DIR / "Q1_2026_Europe_Ops.xlsx")


def build_eu_q2():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "EU_Financials"

    ws.merge_cells("A1:H1")
    ws["A1"] = "BOREAL HARVEST EUROPE — Q2 2026 REGIONAL P&L (USD MILLIONS, $M)"
    ws["A1"].font = HDR_FONT
    ws["A1"].fill = KPI_FILL

    ws["A2"] = "Reporting Unit: USD Millions ($M)"
    # Blank spacer column D! And renamed header Turnover_M_USD
    ws.append([])
    ws.append(["Region_Code", "Sales_Channel", "Turnover_M_USD", "", "Frozen_Ret_M_USD", "Dry_Turnover_M_USD", "Dry_Ret_M_USD", "Net_Margin_Pct"])
    style_range(ws, "A4:H4", font=HDR_FONT, fill=HDR_FILL)

    for row in EU_Q2_REV:
        ws.append([row[0], row[2], row[3], None, row[4], row[5], row[6], row[7]])

    ws.append([
        "Total Europe ($M)", "All",
        round(sum(x[3] for x in EU_Q2_REV), 2), None,
        round(sum(x[4] for x in EU_Q2_REV), 2),
        round(sum(x[5] for x in EU_Q2_REV), 2),
        round(sum(x[6] for x in EU_Q2_REV), 2),
        round(sum(x[7] for x in EU_Q2_REV) / len(EU_Q2_REV), 2),
    ])

    r = ws.max_row + 2
    notes = [
        "*EMEA Q2 Note 1 (Iberia): June 2026 Iberian heatwave triggered peak diesel-reefer fuel surcharges and 3.4% dairy spoilage across Andalusia routes, lowering Iberia Frozen turnover to $1.19M and net margin to 18.3%.",
        "*EMEA Q2 Note 2 (Benelux): Rotterdam customs fast-lane pre-clearance went live April 15, cutting Benelux spoilage from 3.8% down to 1.6% and boosting Benelux frozen turnover to $1.89M.",
    ]
    for n in notes:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        ws.cell(r, 1, n).font = NOTE_FONT
        r += 1

    ws2 = wb.create_sheet("EMEA_Logistics_KG")
    ws2.merge_cells("A1:D1")
    ws2["A1"] = "EUROPE Q2 2026 COLD-CHAIN VOLUMES (KILOGRAMS, kg)"
    ws2.append(["Line_Item", "Region_Code", "Weight_kg", "Spoilage_Pct"])
    for row in EU_Q2_VOL:
        ws2.append(list(row))
    ws2.merge_cells("A3:A4")
    ws2.merge_cells("A5:A6")
    ws2.append(["Total Europe (kg)", "All", sum(x[2] for x in EU_Q2_VOL), round(sum(x[3] for x in EU_Q2_VOL) / len(EU_Q2_VOL), 2)])

    wb.save(DATA_DIR / "Q2_2026_Europe_Ops.xlsx")


def build_policies_workbook():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Accounting_Policies"
    ws.merge_cells("A1:C1")
    ws["A1"] = "BOREAL HARVEST FOODS — FY2026 CONSOLIDATION & SLA POLICIES"
    ws["A1"].font = HDR_FONT
    ws["A1"].fill = TOT_FILL

    policies = [
        ("POL-UNIT-01", "Currency & Scale Normalization", "North America workbooks report dollar figures in USD Thousands ($K). Europe (EMEA) workbooks report in USD Millions ($M). Before computing global totals, all figures must be converted to exact USD ($K x 1,000; $M x 1,000,000)."),
        ("POL-UNIT-02", "Cold-Chain Weight Normalization", "North America logistics sheets report shipped weight in Metric Tons (MT), where 1 MT = 1,000 kg. Europe logistics sheets report directly in kilograms (kg). Always normalize to kilograms (kg) or metric tons (MT) before cross-region comparisons."),
        ("POL-COLD-04", "Cold-Chain Spoilage SLA Threshold", "Maximum acceptable cold-chain spoilage rate is 2.5% per territory per quarter. Any territory exceeding 2.5% triggers an automatic root-cause incident report and customer SLA credit review."),
        ("POL-REV-07", "One-Time Credits & Recurring Run-Rate", "One-time storm emergency restocking credits (such as the $180K Manitoba Grocers credit in Canada East Q1) are included in GAAP Gross Sales but must be flagged and excluded when computing recurring run-rate growth."),
        ("POL-SUB-09", "Subtotal & Grand Total Exclusion", "Regional workbooks contain embedded Subtotal and Grand Total rows for human readability. Automated pipelines must exclude subtotal rows from fact tables and use them only as reconciliation checksums."),
    ]
    ws.append(["Policy_ID", "Policy_Title", "Policy_Rule"])
    style_range(ws, "A2:C2", font=HDR_FONT, fill=HDR_FILL)
    for p in policies:
        ws.append(list(p))

    ws2 = wb.create_sheet("Variance_Commentary")
    ws2.merge_cells("A1:D1")
    ws2["A1"] = "EXECUTIVE VARIANCE COMMENTARY — H1 2026"
    ws2.append(["Quarter", "Territory", "Theme", "Executive_Summary"])
    style_range(ws2, "A2:D2", font=HDR_FONT, fill=HDR_FILL)
    commentary = [
        ("Q1 2026", "Canada West", "Margin Compression", "Winnipeg Compressor Bay 4 thermal valve failure caused 4.2% berry spoilage and $95K frozen returns, depressing net margin to 17.8%. Full compressor swap scheduled for April 4."),
        ("Q1 2026", "Benelux", "Customs Bottleneck", "Rotterdam phytosanitary inspection backlog held 14 chilled containers for 72 hours, driving 3.8% berry spoilage and $0.09M in frozen returns."),
        ("Q2 2026", "US Pacific", "Capacity Expansion", "Tacoma automated blast-chill annex opened in May 2026, adding cold-storage capacity and driving a +$280K QoQ surge in Frozen Gross Sales with 25.8% net margin."),
        ("Q2 2026", "Iberia", "Heatwave Surcharge", "June 2026 Iberian heatwave raised diesel-reefer fuel costs and pushed dairy spoilage to 3.4%, cutting Frozen turnover to $1.19M and margin to 18.3%."),
    ]
    for c in commentary:
        ws2.append(list(c))

    wb.save(DATA_DIR / "FY2026_Executive_Notes_and_Policies.xlsx")


def build_benchmark_questions():
    """Create 40 labeled benchmark questions across 5 buckets (8 per bucket)."""
    # Helper exact calculations from canonical data
    na_q1_frozen = sum(x[3] for x in NA_Q1_REV) * 1000  # $8,400,000
    na_q1_dry = sum(x[5] for x in NA_Q1_REV) * 1000     # $4,580,000
    na_q1_ret = sum(x[4] + x[6] for x in NA_Q1_REV) * 1000  # $368,000
    can_q1_frozen = sum(x[3] for x in NA_Q1_REV if x[1] == "Canada") * 1000  # $3,260,000
    us_q1_frozen = sum(x[3] for x in NA_Q1_REV if x[1] == "US") * 1000       # $5,140,000
    na_q1_vol_mt = sum(x[2] for x in NA_Q1_VOL)         # 868.0 MT
    na_q1_berries_mt = sum(x[2] for x in NA_Q1_VOL if x[0] == "Berries")  # 475.5 MT

    eu_q1_frozen = sum(x[3] for x in EU_Q1_REV) * 1_000_000  # $7,360,000
    eu_q1_dry = sum(x[5] for x in EU_Q1_REV) * 1_000_000     # $4,130,000
    eu_q2_frozen = sum(x[3] for x in EU_Q2_REV) * 1_000_000  # $7,810,000
    na_q2_frozen = sum(x[3] for x in NA_Q2_REV) * 1000       # $9,220,000
    na_q2_promo = sum(x[5] for x in NA_Q2_REV) * 1000        # $200,000
    eu_q1_vol_kg = sum(x[2] for x in EU_Q1_VOL)              # 592,500 kg
    eu_q2_vol_kg = sum(x[2] for x in EU_Q2_VOL)              # 623,500 kg
    na_q2_vol_kg = sum(x[2] for x in NA_Q2_VOL) * 1000       # 953,500 kg

    questions = [
        # --- Bucket 1: exact_agg (8 Qs, NA Q1 standard schema) ---
        {"id": "Q01", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "What was total North America Q1 2026 Frozen Gross Sales in USD?",
         "gold_num": na_q1_frozen, "unit": "USD", "keywords": []},
        {"id": "Q02", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "What was total North America Q1 2026 Dry Pantry Gross Sales in USD?",
         "gold_num": na_q1_dry, "unit": "USD", "keywords": []},
        {"id": "Q03", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "What were total Canada Q1 2026 Frozen Gross Sales in USD?",
         "gold_num": can_q1_frozen, "unit": "USD", "keywords": []},
        {"id": "Q04", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "What were total US Q1 2026 Frozen Gross Sales in USD?",
         "gold_num": us_q1_frozen, "unit": "USD", "keywords": []},
        {"id": "Q05", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "What were total North America Q1 2026 combined Frozen and Dry Returns in USD?",
         "gold_num": na_q1_ret, "unit": "USD", "keywords": []},
        {"id": "Q06", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "Which North America territory had the highest Net Margin percentage in Q1 2026?",
         "gold_num": 24.6, "gold_entity": "US Pacific", "unit": "%", "keywords": ["US Pacific"]},
        {"id": "Q07", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "What was total North America Q1 2026 shipped cold-chain volume in metric tons?",
         "gold_num": na_q1_vol_mt, "unit": "MT", "keywords": []},
        {"id": "Q08", "bucket": "exact_agg", "expected_route": "SQL",
         "question": "How many metric tons of Berries were shipped in North America in Q1 2026?",
         "gold_num": na_q1_berries_mt, "unit": "MT", "keywords": []},

        # --- Bucket 2: unit_sensitive (8 Qs, $K vs $M and MT vs kg) ---
        {"id": "Q09", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "What was combined global (North America + Europe) Q1 2026 Frozen Gross Sales in USD?",
         "gold_num": na_q1_frozen + eu_q1_frozen, "unit": "USD", "keywords": []},
        {"id": "Q10", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "What was combined global Q1 2026 Dry Pantry Gross Sales in USD?",
         "gold_num": na_q1_dry + eu_q1_dry, "unit": "USD", "keywords": []},
        {"id": "Q11", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "What was combined global Q2 2026 Frozen Gross Sales in USD?",
         "gold_num": na_q2_frozen + eu_q2_frozen, "unit": "USD", "keywords": []},
        {"id": "Q12", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "Which single territory globally had the highest Q1 2026 Frozen Gross Sales in USD?",
         "gold_num": 2480000.0, "gold_entity": "DACH", "unit": "USD", "keywords": ["DACH"]},
        {"id": "Q13", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "What was total global Q1 2026 cold-chain shipped volume in kilograms?",
         "gold_num": na_q1_vol_mt * 1000 + eu_q1_vol_kg, "unit": "kg", "keywords": []},
        {"id": "Q14", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "What was total global Q2 2026 cold-chain shipped volume in kilograms?",
         "gold_num": na_q2_vol_kg + eu_q2_vol_kg, "unit": "kg", "keywords": []},
        {"id": "Q15", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "How much larger was DACH Q1 Frozen Gross Sales than US Pacific Q1 Frozen Gross Sales in USD?",
         "gold_num": 2480000.0 - 2310000.0, "unit": "USD", "keywords": []},
        {"id": "Q16", "bucket": "unit_sensitive", "expected_route": "SQL",
         "question": "What was combined global Q1 2026 Berries shipped volume in metric tons?",
         "gold_num": 475.5 + (134000 + 109500) / 1000.0, "unit": "MT", "keywords": []},

        # --- Bucket 3: cross_schema (8 Qs, EU renamed cols / KPI block / spacer col + NA Q2 shifted cols) ---
        {"id": "Q17", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "What was total Europe Q1 2026 Frozen Gross Sales in USD?",
         "gold_num": eu_q1_frozen, "unit": "USD", "keywords": []},
        {"id": "Q18", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "What was total Europe Q2 2026 Frozen Gross Sales in USD?",
         "gold_num": eu_q2_frozen, "unit": "USD", "keywords": []},
        {"id": "Q19", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "What was total North America Q2 2026 Frozen Gross Sales in USD?",
         "gold_num": na_q2_frozen, "unit": "USD", "keywords": []},
        {"id": "Q20", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "How much were total North America Q2 2026 Promo Discounts in USD?",
         "gold_num": na_q2_promo, "unit": "USD", "keywords": []},
        {"id": "Q21", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "What was the QoQ dollar change in US Pacific Frozen Gross Sales from Q1 to Q2 2026?",
         "gold_num": 2590000.0 - 2310000.0, "unit": "USD", "keywords": []},
        {"id": "Q22", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "What was the QoQ dollar change in Benelux Frozen Gross Sales from Q1 to Q2 2026?",
         "gold_num": 1890000.0 - 1620000.0, "unit": "USD", "keywords": []},
        {"id": "Q23", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "What was the QoQ dollar change in Iberia Frozen Gross Sales from Q1 to Q2 2026?",
         "gold_num": 1190000.0 - 1310000.0, "unit": "USD", "keywords": []},
        {"id": "Q24", "bucket": "cross_schema", "expected_route": "SQL",
         "question": "Which territories exceeded the 2.5% cold-chain spoilage threshold across Q1 and Q2 2026?",
         "gold_num": 3.0, "gold_entity": "Canada West, Benelux, Iberia", "unit": "count",
         "keywords": ["Canada West", "Benelux", "Iberia"]},

        # --- Bucket 4: footnote_policy (8 Qs, semantic retrieval over footnotes & policy sheets) ---
        {"id": "Q25", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "What caused the March cold-chain spoilage spike in Canada West?",
         "gold_num": None, "keywords": ["Compressor Bay 4", "Winnipeg"]},
        {"id": "Q26", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "Why did Benelux experience elevated berry spoilage in Q1 2026?",
         "gold_num": None, "keywords": ["Rotterdam", "customs", "14"]},
        {"id": "Q27", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "What is Boreal Harvest Foods' maximum acceptable cold-chain spoilage SLA policy threshold?",
         "gold_num": 2.5, "keywords": ["2.5%", "POL-COLD-04"]},
        {"id": "Q28", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "How should one-time storm emergency restocking credits be treated in recurring run-rate calculations?",
         "gold_num": None, "keywords": ["excluded", "POL-REV-07", "180K"]},
        {"id": "Q29", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "What facility expansion boosted US Pacific performance in Q2 2026?",
         "gold_num": None, "keywords": ["Tacoma", "blast-chill"]},
        {"id": "Q30", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "What caused Iberia's margin compression and dairy spoilage in Q2 2026?",
         "gold_num": None, "keywords": ["heatwave", "Andalusia"]},
        {"id": "Q31", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "How did Benelux resolve its Rotterdam customs delay in Q2 2026?",
         "gold_num": None, "keywords": ["fast-lane", "April 15"]},
        {"id": "Q32", "bucket": "footnote_policy", "expected_route": "SEMANTIC",
         "question": "What is the official policy for handling Subtotal and Grand Total rows in automated pipelines?",
         "gold_num": None, "keywords": ["exclude", "checksum", "POL-SUB-09"]},

        # --- Bucket 5: hybrid_why (8 Qs, exact SQL math + semantic footnote/policy context) ---
        {"id": "Q33", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "How much did Canada West Frozen Returns drop from Q1 to Q2 in USD, and what operational fix drove it?",
         "gold_num": 34000.0 - 95000.0, "unit": "USD", "keywords": ["Compressor Bay 4", "Winnipeg"]},
        {"id": "Q34", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "What were Canada East Q1 Frozen Gross Sales in USD, and what one-time credit must be flagged for run-rate analysis?",
         "gold_num": 1840000.0, "unit": "USD", "keywords": ["180K", "Manitoba"]},
        {"id": "Q35", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "How much did US Pacific Frozen Gross Sales grow from Q1 to Q2 in USD, and what operational change explains the gain?",
         "gold_num": 280000.0, "unit": "USD", "keywords": ["Tacoma", "blast-chill"]},
        {"id": "Q36", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "How much did Iberia Frozen Gross Sales fall from Q1 to Q2 in USD, and why did its spoilage breach SLA?",
         "gold_num": -120000.0, "unit": "USD", "keywords": ["heatwave", "3.4%"]},
        {"id": "Q37", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "How much did Benelux Frozen Gross Sales increase from Q1 to Q2 in USD, and what customs change drove the recovery?",
         "gold_num": 270000.0, "unit": "USD", "keywords": ["Rotterdam", "fast-lane"]},
        {"id": "Q38", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "What was Canada West Q1 Net Margin percentage, and why did it lag other North America territories?",
         "gold_num": 17.8, "unit": "%", "keywords": ["Compressor Bay 4", "4.2%"]},
        {"id": "Q39", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "What was total global Q1 Frozen Gross Sales in USD, and what unit normalization policy applies when combining North America and Europe?",
         "gold_num": na_q1_frozen + eu_q1_frozen, "unit": "USD", "keywords": ["POL-UNIT-01", "$K", "$M"]},
        {"id": "Q40", "bucket": "hybrid_why", "expected_route": "HYBRID",
         "question": "What was total global Q1 cold-chain volume in kilograms, and what unit conversion policy governs North America versus Europe weights?",
         "gold_num": na_q1_vol_mt * 1000 + eu_q1_vol_kg, "unit": "kg", "keywords": ["POL-UNIT-02", "1,000"]},
    ]

    (DATA_DIR / "ground_truth_questions.json").write_text(json.dumps(questions, indent=2), encoding="utf-8")
    print(f"Generated 5 .xlsx workbooks and {len(questions)} labeled questions in {DATA_DIR}")


if __name__ == "__main__":
    build_na_q1()
    build_na_q2()
    build_eu_q1()
    build_eu_q2()
    build_policies_workbook()
    build_benchmark_questions()
