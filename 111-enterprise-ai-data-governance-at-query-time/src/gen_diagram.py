"""Generate clean dark-slate Query-Time Policy Enforcement Proxy architecture diagram."""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "diagrams" / "architecture.png"
OUT.parent.mkdir(parents=True, exist_ok=True)

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_M = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

W, H = 1600, 820
BG = (11, 17, 32)
PANEL = (17, 25, 46)
PANEL2 = (23, 34, 59)
BORDER = (45, 65, 105)
WHITE = (248, 250, 252)
TEXT = (226, 232, 240)
MUTED = (148, 163, 184)
EMERALD = (16, 185, 129)
CYAN = (56, 189, 248)
AMBER = (245, 158, 11)
ROSE = (244, 63, 94)

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

f_title = ImageFont.truetype(FONT_B, 34)
f_sub = ImageFont.truetype(FONT_R, 20)
f_box_t = ImageFont.truetype(FONT_B, 18)
f_box_b = ImageFont.truetype(FONT_R, 17)
f_mono = ImageFont.truetype(FONT_M, 15)
f_lbl = ImageFont.truetype(FONT_B, 16)

d.text((50, 32), "Query-Time Policy Enforcement Proxy (PEP) Architecture", fill=WHITE, font=f_title)
d.text((50, 76), "Deterministic RLS + Dynamic Masking + ABAC + k-Anonymity at SQL Execution Time (Never in the Prompt)", fill=MUTED, font=f_sub)


def box(x1, y1, x2, y2, title, lines, accent, fill=PANEL):
    d.rounded_rectangle([x1, y1, x2, y2], radius=14, fill=fill, outline=accent, width=3)
    d.rectangle([x1 + 14, y1, x2 - 14, y1 + 5], fill=accent)
    d.text((x1 + 18, y1 + 16), title, fill=WHITE, font=f_box_t)
    yy = y1 + 50
    for ln in lines:
        d.text((x1 + 18, yy), ln, fill=TEXT, font=f_box_b)
        yy += 24


def arrow(x1, y1, x2, y2, color=CYAN):
    d.line([x1, y1, x2, y2], fill=color, width=4)
    if abs(x2 - x1) >= abs(y2 - y1):
        s = 1 if x2 > x1 else -1
        d.polygon([(x2, y2), (x2 - 12 * s, y2 - 8), (x2 - 12 * s, y2 + 8)], fill=color)
    else:
        s = 1 if y2 > y1 else -1
        d.polygon([(x2, y2), (x2 - 8, y2 - 12 * s), (x2 + 8, y2 - 12 * s)], fill=color)


# Left: User & AI Agent
box(50, 145, 340, 325, "1. Authenticated User", [
    "OIDC / JWT Identity Token",
    "Role: EMEA Sales Rep / CFO",
    "Claims: Region, Clearance,",
    "Segment, k-Anonymity Min",
], CYAN)

box(50, 385, 340, 565, "2. SQL AI Agent", [
    "Generates Untrusted SQL",
    "Zero trust in LLM prompt",
    "May emit UNION, OR 1=1,",
    "or ORDER BY masked cols",
], ROSE)

# Center: Query-Time PEP Container
d.rounded_rectangle([410, 130, 1130, 610], radius=18, fill=(14, 22, 42), outline=EMERALD, width=3)
d.text((435, 145), "3. Deterministic Query-Time Policy Enforcement Proxy (PEP)", fill=EMERALD, font=f_box_t)

box(435, 195, 760, 360, "AST & Side-Channel Guard", [
    "sqlglot DuckDB AST Parse",
    "Block DDL/DML & Catalogs",
    "Table ABAC Allow-List",
    "Block WHERE/ORDER Mask Leak",
], AMBER, fill=PANEL2)

box(785, 195, 1105, 360, "Scoped RLS + DDM Rewriter", [
    "Inject _rls_table CTEs",
    "Row predicates (region, M&A)",
    "Mask PII / Nullify Margin",
    "Rebind all UNION / Subqueries",
], EMERALD, fill=PANEL2)

box(435, 395, 760, 575, "k-Anonymity Cohort Guard", [
    "Auto-inject HAVING COUNT(*)>=k",
    "Scalar cohort size pre-check",
    "Suppress small groups (<5/10)",
    "Zero re-identification leaks",
], CYAN, fill=PANEL2)

box(785, 395, 1105, 575, "Policy Decision Engine", [
    "ALLOW_REWRITTEN",
    "ALLOW_K_SUPPRESSED",
    "DENY_BLOCKED (pre-exec)",
    "Sub-6ms p50 rewrite overhead",
], EMERALD, fill=PANEL2)

# Right: DuckDB & Audit Ledger
box(1200, 155, 1550, 360, "4. Read-Only DuckDB", [
    "60,000 Enterprise Rows",
    "hr_compensation (30k)",
    "deal_margins (30k)",
    "Executes ONLY rewritten SQL",
], CYAN)

box(1200, 415, 1550, 610, "5. Signed Audit Ledger", [
    "Append-Only SQLite DB",
    "SHA-256 Hash-Chained Log",
    "Stores user, raw/rewritten SQL",
    "100% Tamper-Evident Trail",
], AMBER)

# Bottom summary bar
d.rounded_rectangle([50, 655, 1550, 775], radius=14, fill=PANEL, outline=BORDER, width=2)
d.text((80, 675), "KEY PRINCIPLE: Enforce governance inside the query execution boundary, NOT in the system prompt.", fill=EMERALD, font=f_box_t)
d.text((80, 715), "Even if prompt injection or model error emits UNION ALL, OR 1=1, or ORDER BY gross_margin_pct, DuckDB only ever sees the scoped _rls_* CTEs.", fill=TEXT, font=f_sub)

# Arrows
arrow(340, 235, 410, 235, CYAN)
arrow(340, 475, 410, 475, ROSE)
arrow(760, 278, 785, 278, AMBER)
arrow(945, 360, 945, 395, EMERALD)
arrow(760, 485, 785, 485, CYAN)
arrow(1130, 260, 1200, 260, EMERALD)
arrow(1130, 505, 1200, 505, AMBER)

img.save(OUT, "PNG")
print("Saved diagram:", OUT)
