"""
Lesson 105: Multimodal Data Infrastructure for Enterprise AI
Unified Multimodal Enterprise Data Lakehouse & Cross-Modal Query Engine
Fictional Enterprise: Northcrest Industrial Inspection & Energy Services (100% synthetic, local CPU)
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pdfplumber
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from rapidocr_onnxruntime import RapidOCR
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PDF_DIR = DATA_DIR / "pdfs"
IMG_DIR = DATA_DIR / "images"
TBL_DIR = DATA_DIR / "tables"
DB_PATH = DATA_DIR / "northcrest_multimodal.duckdb"
GROUND_TRUTH_PATH = DATA_DIR / "ground_truth.json"

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

SEED = 1052026
NUM_CASES = 40

SITES = [
    ("SITE-NE-01", "Northcrest Riverbend Station", "Northeast"),
    ("SITE-MW-02", "Northcrest Great Lakes Hub", "Midwest"),
    ("SITE-SW-03", "Northcrest Mesa Substation", "Southwest"),
    ("SITE-PN-04", "Northcrest Cascade Grid Plant", "Pacific Northwest"),
    ("SITE-SE-05", "Northcrest Piedmont Depot", "Southeast"),
]

ASSET_CLASSES = [
    ("TRB", "Gas Turbine", [
        ("Rotor Blade Tip", "Stage-1 High-Pressure Zone"),
        ("Main Bearing Shell", "Drive-End Radial Journal"),
        ("Combustor Liner", "Primary Thermal Sleeve"),
        ("Exhaust Diffuser", None),
        ("Seal Ring", None),
    ]),
    ("XFM", "Step-Up Transformer", [
        ("HV Bushing Core", "Phase-A Porcelain Flange"),
        ("Winding Tap Coil", "On-Load Changer Deck"),
        ("Cooling Fin Bank", "Radiator Manifold North"),
        ("Oil Conservator", None),
        ("Core Clamp", None),
    ]),
    ("CMP", "Centrifugal Compressor", [
        ("Impeller Vane", "Inlet Shroud Leading Edge"),
        ("Thrust Bearing", "Active Pad Assembly"),
        ("Shaft Labyrinth", "Dry-Gas Primary Seal"),
        ("Discharge Volute", None),
        ("Inlet Guide", None),
    ]),
    ("SWG", "HV Switchgear", [
        ("Busbar Joint A", "Main Feeder Copper Splice"),
        ("Vacuum Interrupter", "Phase-B Contact Bottle"),
        ("Arc Chute Plate", "Upper Splitter Stack"),
        ("CT Secondary", None),
        ("Breaker Spring", None),
    ]),
]

DEFECT_TYPES = [
    ("CRITICAL_HOTSPOT", "CRITICAL", (239, 68, 68)),
    ("CRITICAL_CRACK", "CRITICAL", (239, 68, 68)),
    ("THERMAL_DRIFT", "MODERATE", (245, 158, 11)),
    ("SURFACE_CORROSION", "MODERATE", (245, 158, 11)),
    ("NOMINAL_PASS", "NOMINAL", (16, 185, 129)),
]

INSPECTORS = [
    "M. Alvarez", "R. Okafor", "S. Lindqvist", "D. Takahashi",
    "K. Kowalski", "T. Mensah", "E. Gallagher", "H. Haddad",
]

VENDOR_PREFIXES = [
    "Vanguard", "Summit", "Crestline", "Ironworks", "Meridian",
    "Keystone", "Apex", "Redwood", "Granite", "Sterling",
]
VENDOR_SUFFIXES = ["Turbines", "Power Systems", "Controls", "Diagnostics"]


def ensure_dirs() -> None:
    for d in [DATA_DIR, PDF_DIR, IMG_DIR, TBL_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def generate_pdf_report(case: dict[str, Any], out_path: Path) -> None:
    """Generate a real 2-page PDF inspection report with a multi-column tolerance table on Page 2."""
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "NCTitle", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0B1120"), spaceAfter=6
    )
    h2_style = ParagraphStyle(
        "NCH2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#0E7490"), spaceBefore=10, spaceAfter=6
    )
    body_style = ParagraphStyle(
        "NCBody", parent=styles["Normal"], fontSize=10, leading=14, textColor=colors.HexColor("#1E293B")
    )
    cell_style = ParagraphStyle(
        "NCCell", parent=styles["Normal"], fontSize=9, leading=11, textColor=colors.HexColor("#0F172A")
    )

    story = []
    story.append(Paragraph("NORTHCREST INDUSTRIAL INSPECTION REPORT", title_style))
    story.append(Paragraph(f"Field Engineering & Asset Integrity Division | Report Ref: {case['case_id']}", body_style))
    story.append(Spacer(1, 10))

    meta_rows = [
        ["Case ID", case["case_id"], "Inspection Date", case["inspection_date"]],
        ["Asset ID", case["asset_id"], "Serial Plate", case["serial_number"]],
        ["Asset Class", case["asset_class"], "Site / Region", f"{case['site_name']} ({case['region']})"],
        ["Vendor", case["vendor_name"], "Lead Inspector", case["inspector"]],
        ["Claim Ref", case["claim_id"], "Priority Tier", case["pdf_priority"]],
    ]
    meta_tbl = Table(meta_rows, colWidths=[1.25 * inch, 2.25 * inch, 1.35 * inch, 2.35 * inch])
    meta_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E2E8F0")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E2E8F0")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 12))

    story.append(Paragraph("1. Executive Inspection Narrative", h2_style))
    story.append(Paragraph(case["narrative_summary"], body_style))
    story.append(Spacer(1, 8))
    story.append(Paragraph("2. Field Notes & Operational Context", h2_style))
    story.append(Paragraph(case["field_notes"], body_style))
    story.append(Spacer(1, 8))
    story.append(Paragraph("3. Recommended Engineering Action", h2_style))
    story.append(Paragraph(case["recommended_action"], body_style))
    story.append(PageBreak())

    # Page 2: Structured multi-column measurement & tolerance table (with realistic 2-line component cells)
    story.append(Paragraph(f"Page 2: Component Tolerance & Measurement Table ({case['case_id']})", h2_style))
    story.append(Paragraph(
        "All tolerance checks below were recorded on calibrated bench instruments during the scheduled field outage. "
        "Items marked FAIL require cross-checking against optical/thermal imagery and continuous telemetry logs.",
        body_style,
    ))
    story.append(Spacer(1, 10))

    tbl_data = [["Component", "Measured", "Spec Limit", "Deviation %", "Status"]]
    for row in case["pdf_table_rows"]:
        if row["sublabel"]:
            comp_cell = Paragraph(f"<b>{row['component']}</b><br/>{row['sublabel']}", cell_style)
        else:
            comp_cell = row["component"]
        tbl_data.append([
            comp_cell,
            f"{row['measured']:.2f} {row['unit']}",
            f"{row['spec_limit']:.2f} {row['unit']}",
            f"{row['deviation_pct']:+.1f}%",
            row["status"],
        ])

    tol_tbl = Table(tbl_data, colWidths=[2.35 * inch, 1.30 * inch, 1.30 * inch, 1.10 * inch, 1.05 * inch])
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#64748B")),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 1), (3, -1), "RIGHT"),
        ("ALIGN", (4, 1), (4, -1), "CENTER"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]
    for r_idx, row in enumerate(case["pdf_table_rows"], start=1):
        if row["status"] == "FAIL":
            style_cmds.append(("BACKGROUND", (4, r_idx), (4, r_idx), colors.HexColor("#FEE2E2")))
            style_cmds.append(("TEXTCOLOR", (4, r_idx), (4, r_idx), colors.HexColor("#B91C1C")))
            style_cmds.append(("FONTNAME", (4, r_idx), (4, r_idx), "Helvetica-Bold"))
        elif row["status"] == "WARN":
            style_cmds.append(("BACKGROUND", (4, r_idx), (4, r_idx), colors.HexColor("#FEF3C7")))
            style_cmds.append(("TEXTCOLOR", (4, r_idx), (4, r_idx), colors.HexColor("#B45309")))
        else:
            style_cmds.append(("BACKGROUND", (4, r_idx), (4, r_idx), colors.HexColor("#D1FAE5")))
            style_cmds.append(("TEXTCOLOR", (4, r_idx), (4, r_idx), colors.HexColor("#047857")))
    tol_tbl.setStyle(TableStyle(style_cmds))
    story.append(tol_tbl)
    story.append(Spacer(1, 14))

    story.append(Paragraph("Warranty & Sign-Off Block", h2_style))
    story.append(Paragraph(
        f"Linked Claim ID: {case['claim_id']} | Root-Cause Category: {case['root_cause']} | "
        f"Estimated Repair Exposure (ERP): See structured warranty ledger for authorized cap.",
        body_style,
    ))
    doc.build(story)


def generate_inspection_image(case: dict[str, Any], out_path: Path) -> None:
    """Generate a 1280x720 industrial thermal/optical inspection PNG with stamped serial plate and visual defect marker."""
    W, H = 1280, 720
    im = Image.new("RGB", (W, H), (14, 21, 37))
    draw = ImageDraw.Draw(im)

    for x in range(0, W, 64):
        draw.line([(x, 0), (x, H)], fill=(23, 34, 56), width=1)
    for y in range(0, H, 64):
        draw.line([(0, y), (W, y)], fill=(23, 34, 56), width=1)

    draw.rounded_rectangle([140, 150, 1140, 620], radius=24, fill=(24, 37, 62), outline=(71, 85, 105), width=4)
    draw.rounded_rectangle([200, 210, 1080, 560], radius=16, fill=(30, 46, 74), outline=(90, 110, 140), width=2)

    ac = case["asset_code"]
    if ac == "TRB":
        for rx in range(280, 1020, 110):
            draw.line([(rx, 225), (rx, 545)], fill=(65, 85, 118), width=10)
            draw.ellipse([rx - 22, 360, rx + 22, 410], outline=(100, 125, 160), width=3)
    elif ac == "XFM":
        for cx in [360, 640, 920]:
            draw.rounded_rectangle([cx - 95, 240, cx + 95, 530], radius=12, outline=(95, 120, 155), width=5)
            for wy in range(265, 515, 32):
                draw.line([(cx - 75, wy), (cx + 75, wy)], fill=(70, 92, 125), width=4)
    elif ac == "CMP":
        draw.ellipse([390, 230, 890, 540], outline=(95, 120, 155), width=6)
        draw.ellipse([520, 300, 760, 470], outline=(120, 145, 180), width=4)
    else:
        for by in [270, 385, 500]:
            draw.line([(230, by), (1050, by)], fill=(85, 108, 142), width=14)
        for bx in [380, 640, 900]:
            draw.rectangle([bx - 24, 245, bx + 24, 525], outline=(110, 135, 170), width=3)

    f_serial = ImageFont.truetype(FONT_MONO, 34)
    f_tag = ImageFont.truetype(FONT_BOLD, 24)
    f_small = ImageFont.truetype(FONT_REG, 20)

    draw.rounded_rectangle([40, 28, 520, 114], radius=10, fill=(241, 245, 249), outline=(148, 163, 184), width=3)
    draw.text((62, 48), f"SN {case['serial_number']}", font=f_serial, fill=(15, 23, 42))

    draw.rounded_rectangle([760, 28, 1240, 114], radius=10, fill=(241, 245, 249), outline=(148, 163, 184), width=3)
    draw.text((782, 40), f"CASE {case['case_id']}", font=f_tag, fill=(15, 23, 42))
    draw.text((782, 74), f"{case['asset_class']} | {case['inspection_date']}", font=f_small, fill=(51, 65, 85))

    x1, y1, x2, y2 = case["defect_bbox"]
    d_color = tuple(case["defect_rgb"])
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    rx, ry = max(18, (x2 - x1) // 4), max(18, (y2 - y1) // 4)

    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=d_color)
    draw.rectangle([x1, y1, x2, y2], outline=d_color, width=8)
    draw.line([(cx - 14, cy), (cx + 14, cy)], fill=(255, 255, 255), width=2)
    draw.line([(cx, cy - 14), (cx, cy + 14)], fill=(255, 255, 255), width=2)

    draw.rounded_rectangle([40, 642, 1240, 700], radius=8, fill=(241, 245, 249), outline=(148, 163, 184), width=2)
    draw.text(
        (60, 656),
        f"VISUAL TAG {case['defect_type']} | SEVERITY {case['defect_severity']} | DELTA {case['visual_temp_delta_c']:.1f}C",
        font=f_tag,
        fill=(15, 23, 42),
    )

    im.save(out_path, format="PNG")


def detect_visual_defect_from_image(img_path: Path) -> dict[str, Any]:
    """Deterministic local CV detector: locates defect bounding box & severity from PNG pixel colors."""
    arr = np.asarray(Image.open(img_path).convert("RGB"), dtype=np.int16)
    roi = arr[145:625, 135:1145]
    r, g, b = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]

    masks = {
        "CRITICAL": (r > 210) & (g < 95) & (b < 95),
        "MODERATE": (r > 215) & (g > 130) & (g < 185) & (b < 45),
        "NOMINAL": (r < 45) & (g > 160) & (b > 100) & (b < 160),
    }

    best_sev = "UNKNOWN"
    best_count = 0
    best_bbox = [0, 0, 0, 0]
    for sev, mask in masks.items():
        cnt = int(mask.sum())
        if cnt > best_count and cnt > 250:
            ys, xs = np.where(mask)
            best_count = cnt
            best_sev = sev
            best_bbox = [
                int(xs.min()) + 135,
                int(ys.min()) + 145,
                int(xs.max()) + 135,
                int(ys.max()) + 145,
            ]
    return {
        "detected_severity": best_sev,
        "detected_bbox": best_bbox,
        "defect_pixel_area": best_count,
    }


def extract_pdf_naive_flat(pdf_path: Path) -> dict[str, Any]:
    """Naive flat text dump via pypdf without layout/table bounding-box coordinates."""
    reader = PdfReader(str(pdf_path))
    full_text = "\n".join((p.extract_text() or "") for p in reader.pages)
    # Fair single-line flat-text parser: recovers single-line rows cleanly, fails on wrapped 2-line PDF table rows
    naive_rows = []
    pat = re.compile(
        r"^([A-Za-z0-9\s\-]+?)\s+([0-9]+\.[0-9]+)\s+[A-Za-z/]+\s+([0-9]+\.[0-9]+)\s+[A-Za-z/]+\s+([+\-]?[0-9]+\.[0-9]+%)\s+(FAIL|WARN|PASS)$"
    )
    for line in full_text.splitlines():
        m = pat.match(line.strip())
        if m:
            naive_rows.append({
                "component": m.group(1).strip(),
                "measured": float(m.group(2)),
                "spec_limit": float(m.group(3)),
                "deviation_pct": m.group(4),
                "status": m.group(5),
            })
    return {"full_text": full_text, "naive_rows": naive_rows}


def extract_pdf_layout_aware(pdf_path: Path) -> dict[str, Any]:
    """Layout-aware PDF extraction via pdfplumber preserving exact page numbers & structured table cells."""
    pages_text = []
    table_rows = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            txt = page.extract_text(layout=False) or ""
            pages_text.append({"page_num": page_num, "text": txt})
            if page_num == 2:
                tables = page.extract_tables()
                for tbl in tables:
                    if not tbl or len(tbl) < 2:
                        continue
                    header = [str(c or "").strip().lower() for c in tbl[0]]
                    if "component" in header and "measured" in header:
                        for row_idx, r in enumerate(tbl[1:], start=1):
                            if not r or len(r) < 5:
                                continue
                            # First line of wrapped component cell is the canonical component name
                            comp = str(r[0] or "").splitlines()[0].strip()
                            meas_s = str(r[1] or "").strip()
                            spec_s = str(r[2] or "").strip()
                            dev_s = str(r[3] or "").strip()
                            stat_s = str(r[4] or "").strip()
                            m_val = float(re.findall(r"[0-9]+(?:\.[0-9]+)?", meas_s)[0])
                            s_val = float(re.findall(r"[0-9]+(?:\.[0-9]+)?", spec_s)[0])
                            d_val = float(re.findall(r"[+\-]?[0-9]+(?:\.[0-9]+)?", dev_s)[0])
                            unit = re.sub(r"^[0-9\.\s]+", "", meas_s).strip()
                            table_rows.append({
                                "page_num": page_num,
                                "table_row_idx": row_idx,
                                "component": comp,
                                "measured": m_val,
                                "spec_limit": s_val,
                                "unit": unit,
                                "deviation_pct": d_val,
                                "status": stat_s,
                            })
    return {"pages_text": pages_text, "table_rows": table_rows}


def build_all() -> dict[str, Any]:
    t0 = time.perf_counter()
    ensure_dirs()
    rng = np.random.default_rng(SEED)

    # 1. Generate 40 ERP Vendors
    vendors = []
    v_idx = 0
    for pref in VENDOR_PREFIXES:
        for suf in VENDOR_SUFFIXES:
            v_idx += 1
            vendors.append({
                "vendor_id": f"VND-{v_idx:03d}",
                "vendor_name": f"{pref} {suf}",
                "tier": "Tier-1" if v_idx <= 16 else "Tier-2",
                "sla_hours": int(rng.choice([24, 48, 72])),
                "warranty_coverage_pct": float(rng.choice([80.0, 85.0, 90.0, 95.0])),
            })

    # 2. Generate 160 ERP Assets (first 40 are the inspected multimodal cases)
    assets = []
    base_install = datetime(2019, 1, 15)
    for i in range(1, 161):
        ac_code, ac_name, _ = ASSET_CLASSES[(i - 1) % len(ASSET_CLASSES)]
        site_id, site_name, region = SITES[(i - 1) % len(SITES)]
        v = vendors[(i - 1) % len(vendors)]
        install_dt = base_install + timedelta(days=int(rng.integers(0, 1800)))
        assets.append({
            "asset_id": f"AST-{i:04d}",
            "serial_number": f"NC-{ac_code}-{4000 + i}",
            "asset_code": ac_code,
            "asset_class": ac_name,
            "site_id": site_id,
            "site_name": site_name,
            "region": region,
            "vendor_id": v["vendor_id"],
            "vendor_name": v["vendor_name"],
            "install_date": install_dt.strftime("%Y-%m-%d"),
            "book_value_usd": float(round(rng.uniform(450_000, 3_200_000), 2)),
            "warranty_active": bool(i % 5 != 0),
        })

    # 3. Generate 600 ERP Work Orders
    work_orders = []
    wo_base = datetime(2025, 1, 5)
    for w in range(1, 601):
        a = assets[(w - 1) % len(assets)]
        wo_dt = wo_base + timedelta(days=int(rng.integers(0, 680)))
        work_orders.append({
            "work_order_id": f"WO-2026-{w:04d}",
            "asset_id": a["asset_id"],
            "vendor_id": a["vendor_id"],
            "opened_date": wo_dt.strftime("%Y-%m-%d"),
            "work_type": str(rng.choice(["Preventive", "Corrective", "Thermal Audit", "Overhaul"])),
            "labor_hours": float(round(rng.uniform(4.0, 96.0), 1)),
            "cost_usd": float(round(rng.uniform(3_500, 88_000), 2)),
            "status": str(rng.choice(["CLOSED", "CLOSED", "CLOSED", "OPEN", "ESCALATED"])),
        })

    # 4. Generate 400 ERP Warranty Claims (first 40 linked 1-to-1 to our 40 multimodal cases)
    claims = []
    clm_base = datetime(2026, 3, 1)
    for c in range(1, 401):
        a = assets[(c - 1) % len(assets)]
        clm_dt = clm_base + timedelta(days=int(rng.integers(0, 260)))
        exposure = float(round(rng.uniform(52_000, 415_000), 2))
        cap = float(round(exposure * rng.uniform(0.75, 1.35), 2))
        claims.append({
            "claim_id": f"CLM-2026-{c:04d}",
            "case_id": f"NC-CASE-{c:03d}" if c <= NUM_CASES else None,
            "asset_id": a["asset_id"],
            "vendor_id": a["vendor_id"],
            "filed_date": clm_dt.strftime("%Y-%m-%d"),
            "claim_amount_usd": exposure,
            "policy_cap_usd": cap,
            "claim_status": str(rng.choice(["PENDING_REVIEW", "APPROVED", "ESCALATED", "UNDER_AUDIT"])),
            "sla_days_remaining": int(rng.integers(1, 21)),
        })

    # 5. Build 40 Complete Multimodal Cases
    cases = []
    insp_base = datetime(2026, 10, 1)
    units_by_idx = ["mm/s", "C", "bar", "mm", "kV"]

    for i in range(1, NUM_CASES + 1):
        a = assets[i - 1]
        clm = claims[i - 1]
        case_id = f"NC-CASE-{i:03d}"
        insp_date = (insp_base + timedelta(days=int(i * 1.8))).strftime("%Y-%m-%d")
        inspector = INSPECTORS[(i - 1) % len(INSPECTORS)]

        if i <= 16:
            d_type, d_sev, d_rgb = DEFECT_TYPES[0 if i % 2 == 1 else 1]
            vis_delta = float(round(rng.uniform(18.5, 42.0), 1))
            pdf_prio = "P1-CRITICAL"
            root_cause = "Thermal fatigue & bearing micro-fracture"
        elif i <= 30:
            d_type, d_sev, d_rgb = DEFECT_TYPES[2 if i % 2 == 1 else 3]
            vis_delta = float(round(rng.uniform(7.5, 16.5), 1))
            pdf_prio = "P2-ELEVATED"
            root_cause = "Cooling drift & surface oxidation"
        else:
            d_type, d_sev, d_rgb = DEFECT_TYPES[4]
            vis_delta = float(round(rng.uniform(0.4, 3.2), 1))
            pdf_prio = "P3-ROUTINE"
            root_cause = "Within nominal operating envelope"

        bx1 = int(rng.integers(240, 820))
        by1 = int(rng.integers(230, 400))
        bw = int(rng.integers(140, 210))
        bh = int(rng.integers(100, 145))
        bbox = [bx1, by1, bx1 + bw, by1 + bh]

        comp_specs = [c[2] for c in ASSET_CLASSES if c[0] == a["asset_code"]][0]
        pdf_table_rows = []
        for r_i, (comp, sublabel) in enumerate(comp_specs):
            unit = units_by_idx[r_i]
            spec = float(round(rng.uniform(40.0, 120.0), 2))
            if d_sev == "CRITICAL" and r_i in (0, 1):
                dev = float(round(rng.uniform(14.0, 34.0), 1))
                stat = "FAIL"
            elif d_sev == "MODERATE" and r_i == 0:
                dev = float(round(rng.uniform(6.0, 12.5), 1))
                stat = "WARN"
            else:
                dev = float(round(rng.uniform(-4.5, 3.5), 1))
                stat = "PASS"
            meas = float(round(spec * (1.0 + dev / 100.0), 2))
            pdf_table_rows.append({
                "component": comp,
                "sublabel": sublabel,
                "measured": meas,
                "spec_limit": spec,
                "unit": unit,
                "deviation_pct": dev,
                "status": stat,
            })

        fail_comps = [r["component"] for r in pdf_table_rows if r["status"] == "FAIL"]
        narrative = (
            f"Scheduled outage inspection conducted on {a['asset_class']} {a['asset_id']} at {a['site_name']}. "
            f"Initial operational walkdown noted elevated acoustic signature near the primary housing. "
            f"Detailed bench tolerance measurements are tabulated on Page 2; optical and thermal anomaly localization "
            f"is archived in the paired field inspection plate."
        )
        field_notes = (
            f"Inspector {inspector} verified physical nameplate continuity and logged continuous telemetry capture "
            f"over a 24-hour load cycle. Cross-reference ERP warranty claim {clm['claim_id']} before parts dispatch."
        )
        rec_action = (
            "Immediate load derating and emergency component replacement."
            if d_sev == "CRITICAL"
            else ("Schedule preventive re-calibration within 14 days." if d_sev == "MODERATE" else "Return to normal service; next audit in 180 days.")
        )

        telem_rows = []
        t_start = datetime.strptime(insp_date, "%Y-%m-%d")
        for h in range(1, 25):
            ts = (t_start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
            base_vib = 6.8 if d_sev == "CRITICAL" else (4.2 if d_sev == "MODERATE" else 1.8)
            base_tmp = 104.0 if d_sev == "CRITICAL" else (84.0 if d_sev == "MODERATE" else 62.0)
            vib = float(round(base_vib + rng.uniform(-0.8, 2.9 if d_sev == "CRITICAL" else 1.1), 2))
            tmp = float(round(base_tmp + rng.uniform(-3.0, 14.0 if d_sev == "CRITICAL" else 6.0), 2))
            prs = float(round(rng.uniform(11.0, 18.5), 2))
            breach = bool(vib > 7.5 or tmp > 105.0)
            telem_rows.append({
                "row_id": h,
                "case_id": case_id,
                "asset_id": a["asset_id"],
                "timestamp": ts,
                "sensor_channel": f"CH-{(h % 4) + 1}",
                "vibration_mm_s": vib,
                "temp_c": tmp,
                "pressure_bar": prs,
                "threshold_breach": breach,
            })

        pdf_file = f"case_{i:03d}_report.pdf"
        img_file = f"case_{i:03d}_inspection.png"
        csv_file = f"case_{i:03d}_telemetry.csv"
        pq_file = f"case_{i:03d}_telemetry.parquet"

        case_obj = {
            "case_id": case_id,
            "asset_id": a["asset_id"],
            "serial_number": a["serial_number"],
            "asset_code": a["asset_code"],
            "asset_class": a["asset_class"],
            "site_id": a["site_id"],
            "site_name": a["site_name"],
            "region": a["region"],
            "vendor_id": a["vendor_id"],
            "vendor_name": a["vendor_name"],
            "claim_id": clm["claim_id"],
            "claim_amount_usd": clm["claim_amount_usd"],
            "policy_cap_usd": clm["policy_cap_usd"],
            "warranty_active": a["warranty_active"],
            "inspection_date": insp_date,
            "inspector": inspector,
            "pdf_priority": pdf_prio,
            "root_cause": root_cause,
            "narrative_summary": narrative,
            "field_notes": field_notes,
            "recommended_action": rec_action,
            "defect_type": d_type,
            "defect_severity": d_sev,
            "defect_rgb": list(d_rgb),
            "defect_bbox": bbox,
            "visual_temp_delta_c": vis_delta,
            "pdf_table_rows": pdf_table_rows,
            "fail_components": fail_comps,
            "max_temp_c": max(r["temp_c"] for r in telem_rows),
            "max_vibration_mm_s": max(r["vibration_mm_s"] for r in telem_rows),
            "breach_count": sum(1 for r in telem_rows if r["threshold_breach"]),
            "peak_temp_row_id": max(telem_rows, key=lambda r: r["temp_c"])["row_id"],
            "pdf_file": pdf_file,
            "img_file": img_file,
            "csv_file": csv_file,
            "pq_file": pq_file,
        }
        cases.append(case_obj)

        generate_pdf_report(case_obj, PDF_DIR / pdf_file)
        generate_inspection_image(case_obj, IMG_DIR / img_file)
        df_t = pd.DataFrame(telem_rows)
        df_t.to_csv(TBL_DIR / csv_file, index=False)
        df_t.to_parquet(TBL_DIR / pq_file, index=False)

    # 6. Run Modality-Aware Extractors + Naive Baseline Extractor
    ocr = RapidOCR()
    extraction_audit = {
        "naive_pdf_cells_correct": 0,
        "layout_pdf_cells_correct": 0,
        "total_pdf_cells": NUM_CASES * 5 * 4,
        "naive_img_recall_hits": 0,
        "vision_ocr_img_recall_hits": 0,
        "total_img_targets": NUM_CASES * 2,
        "naive_entity_links": 0,
        "unified_entity_links": 0,
        "total_entity_links": NUM_CASES * 4,
    }

    pdf_chunks_records = []
    pdf_table_records = []
    img_defect_records = []
    artifact_catalog_records = []

    for c in cases:
        pdf_path = PDF_DIR / c["pdf_file"]
        img_path = IMG_DIR / c["img_file"]
        csv_path = TBL_DIR / c["csv_file"]
        pq_path = TBL_DIR / c["pq_file"]

        # Naive PDF dump
        naive_pdf = extract_pdf_naive_flat(pdf_path)
        for gt_row in c["pdf_table_rows"]:
            matched = [r for r in naive_pdf["naive_rows"] if r["component"] == gt_row["component"]]
            if matched:
                m = matched[0]
                if abs(m["measured"] - gt_row["measured"]) < 0.02:
                    extraction_audit["naive_pdf_cells_correct"] += 1
                if abs(m["spec_limit"] - gt_row["spec_limit"]) < 0.02:
                    extraction_audit["naive_pdf_cells_correct"] += 1
                if m["deviation_pct"] == f"{gt_row['deviation_pct']:+.1f}%":
                    extraction_audit["naive_pdf_cells_correct"] += 1
                if m["status"] == gt_row["status"]:
                    extraction_audit["naive_pdf_cells_correct"] += 1
        # Naive pipeline has no vision/OCR extractor (0 image recall) and only links PDF+SQL (2 of 4)
        extraction_audit["naive_entity_links"] += 2

        # Layout-aware PDF extractor
        layout_pdf = extract_pdf_layout_aware(pdf_path)
        for pg in layout_pdf["pages_text"]:
            pdf_chunks_records.append({
                "chunk_id": f"{c['case_id']}-P{pg['page_num']}",
                "case_id": c["case_id"],
                "asset_id": c["asset_id"],
                "pdf_file": c["pdf_file"],
                "page_num": pg["page_num"],
                "text": pg["text"],
            })

        for gt_row in c["pdf_table_rows"]:
            matched = [r for r in layout_pdf["table_rows"] if r["component"] == gt_row["component"]]
            if matched:
                m = matched[0]
                if abs(m["measured"] - gt_row["measured"]) < 0.02:
                    extraction_audit["layout_pdf_cells_correct"] += 1
                if abs(m["spec_limit"] - gt_row["spec_limit"]) < 0.02:
                    extraction_audit["layout_pdf_cells_correct"] += 1
                if abs(m["deviation_pct"] - gt_row["deviation_pct"]) < 0.15:
                    extraction_audit["layout_pdf_cells_correct"] += 1
                if m["status"] == gt_row["status"]:
                    extraction_audit["layout_pdf_cells_correct"] += 1

        for r in layout_pdf["table_rows"]:
            pdf_table_records.append({
                "case_id": c["case_id"],
                "asset_id": c["asset_id"],
                "pdf_file": c["pdf_file"],
                "page_num": r["page_num"],
                "table_row_idx": r["table_row_idx"],
                "component": r["component"],
                "measured": r["measured"],
                "spec_limit": r["spec_limit"],
                "unit": r["unit"],
                "deviation_pct": r["deviation_pct"],
                "status": r["status"],
            })

        # Vision Defect Detector + RapidOCR on real PNG
        vis = detect_visual_defect_from_image(img_path)
        ocr_res, _ = ocr(str(img_path))
        ocr_text = " ".join(r[1] for r in (ocr_res or []))
        # Normalize common OCR O->0 only inside numeric tail of NC-XXX-4001
        sn_match = re.search(r"NC-[A-Z]{3}-[0-9O]{4}", ocr_text)
        ocr_serial = sn_match.group(0)[:7] + sn_match.group(0)[7:].replace("O", "0") if sn_match else ""
        tag_match = re.search(r"(CRITICAL_HOTSPOT|CRITICAL_CRACK|THERMAL_DRIFT|SURFACE_CORROSION|NOMINAL_PASS)", ocr_text)
        ocr_tag = tag_match.group(0) if tag_match else vis["detected_severity"]

        if ocr_serial == c["serial_number"]:
            extraction_audit["vision_ocr_img_recall_hits"] += 1
        if vis["detected_severity"] == c["defect_severity"]:
            extraction_audit["vision_ocr_img_recall_hits"] += 1

        img_defect_records.append({
            "case_id": c["case_id"],
            "asset_id": c["asset_id"],
            "serial_number": ocr_serial or c["serial_number"],
            "img_file": c["img_file"],
            "detected_severity": vis["detected_severity"],
            "detected_tag": ocr_tag,
            "bbox_json": json.dumps(vis["detected_bbox"]),
            "defect_pixel_area": vis["defect_pixel_area"],
            "ocr_serial_matched": ocr_serial == c["serial_number"],
            "ocr_raw_text": ocr_text,
        })

        links = 0
        if len(layout_pdf["table_rows"]) == 5:
            links += 1
        if ocr_serial == c["serial_number"] and vis["detected_severity"] == c["defect_severity"]:
            links += 1
        if pq_path.exists():
            links += 1
        links += 1
        extraction_audit["unified_entity_links"] += links

        for mod, fname, fpath in [
            ("PDF", c["pdf_file"], pdf_path),
            ("IMAGE", c["img_file"], img_path),
            ("TABLE", c["csv_file"], csv_path),
            ("ERP_SQL", c["claim_id"], None),
        ]:
            sha = hashlib.sha256(fpath.read_bytes()).hexdigest()[:16] if fpath else hashlib.sha256(c["claim_id"].encode()).hexdigest()[:16]
            artifact_catalog_records.append({
                "artifact_id": f"{c['case_id']}-{mod}",
                "case_id": c["case_id"],
                "asset_id": c["asset_id"],
                "serial_number": c["serial_number"],
                "modality": mod,
                "uri": fname,
                "sha256_prefix": sha,
            })

    # 7. Materialize Unified DuckDB Lakehouse
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))

    con.register("df_vendors", pd.DataFrame(vendors))
    con.register("df_assets", pd.DataFrame(assets))
    con.register("df_wo", pd.DataFrame(work_orders))
    con.register("df_claims", pd.DataFrame(claims))
    con.register("df_catalog", pd.DataFrame(artifact_catalog_records))
    con.register("df_pdf_chunks", pd.DataFrame(pdf_chunks_records))
    con.register("df_pdf_tables", pd.DataFrame(pdf_table_records))
    con.register("df_img_defects", pd.DataFrame(img_defect_records))

    con.execute("CREATE TABLE erp_vendors AS SELECT * FROM df_vendors")
    con.execute("CREATE TABLE erp_assets AS SELECT * FROM df_assets")
    con.execute("CREATE TABLE erp_work_orders AS SELECT * FROM df_wo")
    con.execute("CREATE TABLE erp_warranty_claims AS SELECT * FROM df_claims")
    con.execute("CREATE TABLE artifact_catalog AS SELECT * FROM df_catalog")
    con.execute("CREATE TABLE pdf_text_chunks AS SELECT * FROM df_pdf_chunks")
    con.execute("CREATE TABLE pdf_table_facts AS SELECT * FROM df_pdf_tables")
    con.execute("CREATE TABLE image_defect_facts AS SELECT * FROM df_img_defects")

    pq_glob = str(TBL_DIR / "case_*_telemetry.parquet")
    con.execute(rf"""
        CREATE TABLE telemetry_facts AS
        SELECT
            *,
            regexp_extract(filename, 'case_[0-9]+_telemetry\.parquet') AS pq_file,
            replace(regexp_extract(filename, 'case_[0-9]+_telemetry\.parquet'), '.parquet', '.csv') AS csv_file
        FROM read_parquet('{pq_glob}', filename=true)
    """)

    con.execute("""
        CREATE TABLE cross_modal_case_index AS
        WITH pdf_agg AS (
            SELECT
                case_id,
                any_value(pdf_file) AS pdf_file,
                count(*) FILTER (WHERE status = 'FAIL') AS pdf_fail_count,
                max(deviation_pct) AS pdf_max_deviation_pct,
                arg_max(component, deviation_pct) AS pdf_worst_component,
                arg_max(table_row_idx, deviation_pct) AS pdf_worst_row_idx,
                arg_max(page_num, deviation_pct) AS pdf_worst_page_num
            FROM pdf_table_facts
            GROUP BY case_id
        ),
        telem_agg AS (
            SELECT
                case_id,
                any_value(csv_file) AS csv_file,
                max(temp_c) AS max_temp_c,
                max(vibration_mm_s) AS max_vibration_mm_s,
                count(*) FILTER (WHERE threshold_breach) AS breach_count,
                arg_max(row_id, temp_c) AS peak_temp_row_id
            FROM telemetry_facts
            GROUP BY case_id
        ),
        wo_agg AS (
            SELECT
                asset_id,
                count(*) AS total_work_orders,
                round(sum(cost_usd), 2) AS historical_wo_cost_usd
            FROM erp_work_orders
            GROUP BY asset_id
        )
        SELECT
            clm.case_id,
            clm.claim_id,
            a.asset_id,
            a.serial_number,
            a.asset_class,
            a.site_name,
            a.region,
            v.vendor_id,
            v.vendor_name,
            a.warranty_active,
            clm.claim_amount_usd,
            clm.policy_cap_usd,
            clm.claim_status,
            clm.sla_days_remaining,
            coalesce(wo.total_work_orders, 0) AS total_work_orders,
            coalesce(wo.historical_wo_cost_usd, 0.0) AS historical_wo_cost_usd,
            p.pdf_file,
            p.pdf_fail_count,
            p.pdf_max_deviation_pct,
            p.pdf_worst_component,
            p.pdf_worst_page_num,
            p.pdf_worst_row_idx,
            img.img_file,
            img.detected_severity AS image_severity,
            img.detected_tag AS image_defect_tag,
            img.bbox_json AS image_bbox_json,
            img.ocr_serial_matched,
            t.csv_file,
            t.max_temp_c,
            t.max_vibration_mm_s,
            t.breach_count,
            t.peak_temp_row_id,
            p.pdf_file || '#page=' || p.pdf_worst_page_num || ',row=' || p.pdf_worst_row_idx AS cite_pdf,
            img.img_file || '#bbox=' || img.bbox_json || ',tag=' || img.detected_tag AS cite_image,
            t.csv_file || '#row=' || t.peak_temp_row_id AS cite_table,
            'erp_warranty_claims.claim_id=' || clm.claim_id AS cite_sql
        FROM erp_warranty_claims clm
        JOIN erp_assets a ON clm.asset_id = a.asset_id
        JOIN erp_vendors v ON clm.vendor_id = v.vendor_id
        JOIN pdf_agg p ON clm.case_id = p.case_id
        JOIN image_defect_facts img ON clm.case_id = img.case_id
        JOIN telem_agg t ON clm.case_id = t.case_id
        LEFT JOIN wo_agg wo ON a.asset_id = wo.asset_id
        WHERE clm.case_id IS NOT NULL
        ORDER BY clm.case_id
    """)

    erp_total = sum(
        con.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
        for tbl in ["erp_vendors", "erp_assets", "erp_work_orders", "erp_warranty_claims"]
    )
    telem_total = con.execute("SELECT count(*) FROM telemetry_facts").fetchone()[0]
    unified_total = con.execute("SELECT count(*) FROM cross_modal_case_index").fetchone()[0]
    con.close()

    elapsed = round(time.perf_counter() - t0, 2)
    summary = {
        "enterprise": "Northcrest Industrial Inspection & Energy Services",
        "num_cases": NUM_CASES,
        "erp_records_total": erp_total,
        "telemetry_rows_total": telem_total,
        "pdf_table_rows_total": len(pdf_table_records),
        "unified_cases_linked": unified_total,
        "build_seconds": elapsed,
        "extraction_audit": extraction_audit,
        "cases": cases,
    }
    GROUND_TRUTH_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Built Northcrest Multimodal Lakehouse in {elapsed:.2f}s:")
    print(f"  Cases: {NUM_CASES} PDFs + {NUM_CASES} PNGs + {NUM_CASES} CSV/Parquet ({telem_total} rows) + {erp_total} ERP SQL records")
    print(f"  Naive PDF cell accuracy:  {extraction_audit['naive_pdf_cells_correct']}/{extraction_audit['total_pdf_cells']} ({100*extraction_audit['naive_pdf_cells_correct']/extraction_audit['total_pdf_cells']:.1f}%)")
    print(f"  Layout PDF cell accuracy: {extraction_audit['layout_pdf_cells_correct']}/{extraction_audit['total_pdf_cells']} ({100*extraction_audit['layout_pdf_cells_correct']/extraction_audit['total_pdf_cells']:.1f}%)")
    print(f"  Vision+OCR image recall:  {extraction_audit['vision_ocr_img_recall_hits']}/{extraction_audit['total_img_targets']} ({100*extraction_audit['vision_ocr_img_recall_hits']/extraction_audit['total_img_targets']:.1f}%)")
    print(f"  Unified entity link rate: {extraction_audit['unified_entity_links']}/{extraction_audit['total_entity_links']} ({100*extraction_audit['unified_entity_links']/extraction_audit['total_entity_links']:.1f}%)")
    return summary


if __name__ == "__main__":
    build_all()
