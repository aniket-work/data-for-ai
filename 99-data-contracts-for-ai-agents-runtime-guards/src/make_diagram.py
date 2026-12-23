"""Render crisp 1920x1080 dark-theme architecture diagram for Lesson 99 using PIL."""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "diagrams/contract_gateway_architecture.png"
OUT.parent.mkdir(parents=True, exist_ok=True)

W, H = 1920, 1080
BG = (9, 14, 26)
PANEL = (17, 26, 46)
PANEL2 = (12, 19, 36)
BORDER = (36, 53, 82)
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
CYAN = (56, 189, 248)
EMERALD = (16, 185, 129)
AMBER = (245, 158, 11)
ROSE = (244, 63, 94)


def f(size: int, bold: bool = True, mono: bool = False):
    if mono:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", size)
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p, size)


def arrow(draw, x1, y1, x2, y2, color, width=4):
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    if abs(x2 - x1) >= abs(y2 - y1):
        d = 14 if x2 > x1 else -14
        draw.polygon([(x2, y2), (x2 - d, y2 - 9), (x2 - d, y2 + 9)], fill=color)
    else:
        d = 14 if y2 > y1 else -14
        draw.polygon([(x2, y2), (x2 - 9, y2 - d), (x2 + 9, y2 - d)], fill=color)


img = Image.new("RGB", (W, H), BG)
draw = ImageDraw.Draw(img)

draw.text((70, 42), "Runtime Agent Data Contract Gateway — End-to-End Architecture", font=f(38, True), fill=WHITE)
draw.text((70, 96), "Boreal Rail & Intermodal · Consumer-side runtime protection before broken data enters an LLM prompt", font=f(21, False), fill=MUTED)
draw.line([(70, 138), (W - 70, 138)], fill=BORDER, width=2)

# Column 1: AI Agent Layer
draw.rounded_rectangle([70, 185, 450, 910], radius=18, fill=PANEL, outline=CYAN, width=3)
draw.text((100, 212), "1. AI AGENT LAYER", font=f(19, True), fill=CYAN)
draw.text((100, 248), "Autonomous Ops Agent", font=f(24, True), fill=WHITE)
draw.text((100, 286), "Requests live enterprise data\nvia SQL / MCP tool calls", font=f(18, False), fill=MUTED)

agent_boxes = [
    ("Tool Call Request", "query(dataset='waybills_live')", CYAN),
    ("Deterministic Rerouter", "Reads JSON violation payload\n& certified_fallback_table", EMERALD),
    ("Zero Poisoned Prompts", "0% bad decisions · 0 retries\nNo hallucinated fallbacks", AMBER),
]
y = 370
for title, desc, col in agent_boxes:
    draw.rounded_rectangle([98, y, 422, y + 145], radius=12, fill=PANEL2, outline=col, width=2)
    draw.text((118, y + 18), title, font=f(20, True), fill=col)
    draw.text((118, y + 54), desc, font=f(16, False), fill=WHITE)
    y += 172

# Column 2: Runtime Agent Data Contract Gateway
draw.rounded_rectangle([540, 185, 1340, 910], radius=18, fill=PANEL, outline=EMERALD, width=3)
draw.text((572, 212), "2. RUNTIME AGENT DATA CONTRACT GATEWAY (p95 = 6.62 ms)", font=f(19, True), fill=EMERALD)
draw.text((572, 248), "6 Consumer-Side Invariant Checks (YAML + Pydantic + DuckDB)", font=f(21, True), fill=WHITE)

checks = [
    ("1. Schema Compatibility", "Required columns & DuckDB types", CYAN),
    ("2. Freshness SLA Guard", "Age <= SLA · Minor lag window", AMBER),
    ("3. Unit & Scale Invariants", "Catches cents->dollars & C->F flips", ROSE),
    ("4. Null-Rate Bounds", "Catches 40% upstream null spikes", ROSE),
    ("5. Allowed Enum Domains", "Blocks unmapped legacy codes", AMBER),
    ("6. Primary-Key Uniqueness", "Blocks 2x duplicate-row fanout", CYAN),
]
for i, (t, d, col) in enumerate(checks):
    cx = 572 + (i % 2) * 375
    cy = 308 + (i // 2) * 114
    draw.rounded_rectangle([cx, cy, cx + 355, cy + 94], radius=12, fill=PANEL2, outline=col, width=2)
    draw.text((cx + 18, cy + 16), t, font=f(18, True), fill=col)
    draw.text((cx + 18, cy + 48), d, font=f(15, False), fill=WHITE)

draw.rounded_rectangle([572, 668, 1308, 882], radius=14, fill=(14, 24, 48), outline=AMBER, width=2)
draw.text((596, 686), "SEVERITY-TIERED CIRCUIT BREAKER & JSON DIAGNOSTICS", font=f(18, True), fill=AMBER)

tiers = [
    ("PASS", "Healthy live table\n20/40 queries", EMERALD),
    ("DEGRADE_FALLBACK", "Minor freshness lag\n5/5 -> certified LKG", AMBER),
    ("HARD_BLOCK", "Unit/schema/null/PK\n15/15 blocked safely", ROSE),
]
for i, (t, d, col) in enumerate(tiers):
    tx = 596 + i * 234
    draw.rounded_rectangle([tx, 730, tx + 218, 858], radius=10, fill=PANEL2, outline=col, width=2)
    draw.text((tx + 14, 746), t, font=f(16, True), fill=col)
    draw.text((tx + 14, 782), d, font=f(15, False), fill=WHITE)

# Column 3: Enterprise Data Layer
draw.rounded_rectangle([1430, 185, 1850, 910], radius=18, fill=PANEL, outline=AMBER, width=3)
draw.text((1460, 212), "3. ENTERPRISE DATA LAYER", font=f(19, True), fill=AMBER)
draw.text((1460, 246), "Boreal Rail Warehouse", font=f(27, True), fill=WHITE)

draw.rounded_rectangle([1458, 310, 1822, 520], radius=12, fill=PANEL2, outline=ROSE, width=2)
draw.text((1478, 328), "8 Live DuckDB Tables", font=f(20, True), fill=ROSE)
draw.text((1478, 364), "waybills_live · yard_dwell\ncorridor_tariffs · fuel_burns\nreefer_alerts · customs_queue\nsla_targets · maintenance_due", font=f(15, False, mono=True), fill=WHITE)
draw.text((1478, 478), "Subject to silent upstream drift", font=f(14, False), fill=MUTED)

draw.rounded_rectangle([1458, 555, 1822, 725], radius=12, fill=PANEL2, outline=EMERALD, width=2)
draw.text((1478, 573), "8 Certified LKG Snapshots", font=f(20, True), fill=EMERALD)
draw.text((1478, 608), "waybills_lkg · yard_dwell_lkg\nLast-known-good verified tables\nUsed on DEGRADE_FALLBACK", font=f(15, False), fill=WHITE)

draw.rounded_rectangle([1458, 755, 1822, 882], radius=12, fill=PANEL2, outline=CYAN, width=2)
draw.text((1478, 773), "contracts/*.yaml", font=f(19, True, mono=True), fill=CYAN)
draw.text((1478, 808), "Consumer runtime SLAs,\nunit bounds & fallback rules", font=f(15, False), fill=WHITE)

arrow(draw, 450, 440, 540, 440, CYAN, width=5)
arrow(draw, 540, 590, 450, 590, EMERALD, width=5)
arrow(draw, 1340, 415, 1430, 415, ROSE, width=5)
arrow(draw, 1340, 640, 1430, 640, EMERALD, width=5)
arrow(draw, 1430, 818, 1340, 818, CYAN, width=5)

draw.line([(70, 960), (W - 70, 960)], fill=BORDER, width=2)
draw.text((70, 986), "Lesson 99 · Data Contracts for AI Agents (Runtime Enforcement vs Producer CI) · 100% Local CPU", font=f(18, False), fill=MUTED)

img.save(OUT)
print("Saved architecture diagram to", OUT)
