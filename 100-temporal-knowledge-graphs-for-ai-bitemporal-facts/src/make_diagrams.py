"""Generate 2 crisp 1920x1080 dark-mode architecture diagrams for Lesson 100 (zero external metadata)."""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "diagrams"
OUT.mkdir(parents=True, exist_ok=True)

W, H = 1920, 1080
BG = (11, 17, 32)
CARD = (17, 26, 46)
BORDER = (38, 56, 86)
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
CYAN = (56, 189, 248)
EMERALD = (16, 185, 129)
AMBER = (245, 158, 11)
ROSE = (244, 63, 94)
VIOLET = (167, 139, 250)


def f(size: int, bold: bool = True):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p, size)


def draw_bitemporal_arch() -> None:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    d.rectangle([0, 0, W, 10], fill=CYAN)
    d.rectangle([W // 2, 0, W, 10], fill=AMBER)
    d.text((70, 46), "BI-TEMPORAL KNOWLEDGE GRAPH ARCHITECTURE", font=f(42, True), fill=WHITE)
    d.text((70, 102), "Every relationship edge carries TWO independent clocks so history and audit belief are never destroyed", font=f(24, False), fill=MUTED)

    d.rounded_rectangle([70, 160, 1850, 470], radius=22, fill=CARD, outline=BORDER, width=3)
    d.text((105, 184), "1. ANATOMY OF A BI-TEMPORAL EDGE (SQLite + Composite Temporal Index)", font=f(26, True), fill=CYAN)

    d.rounded_rectangle([110, 250, 420, 355], radius=16, fill=(14, 42, 68), outline=CYAN, width=3)
    d.text((145, 272), "SRC: SUP-01", font=f(28, True), fill=WHITE)
    d.text((145, 310), "Precision Supplier 01", font=f(20, False), fill=MUTED)

    d.line([(420, 302), (610, 302)], fill=EMERALD, width=6)
    d.polygon([(610, 302), (590, 290), (590, 314)], fill=EMERALD)

    d.rounded_rectangle([615, 232, 1285, 435], radius=18, fill=(18, 36, 48), outline=EMERALD, width=3)
    d.text((645, 248), "REL: CERT_STATUS  (Non-Destructive Edge Row)", font=f(23, True), fill=EMERALD)

    d.rounded_rectangle([645, 292, 1255, 350], radius=12, fill=(10, 36, 58), outline=CYAN, width=2)
    d.text((665, 307), "CLOCK 1 · VALID TIME:   valid_from = 2025-05-10   |   valid_to = 2025-06-30", font=f(20, True), fill=CYAN)

    d.rounded_rectangle([645, 364, 1255, 422], radius=12, fill=(48, 32, 10), outline=AMBER, width=2)
    d.text((665, 379), "CLOCK 2 · SYSTEM TIME:  ingested_at = 2025-11-15  |   superseded_at = OPEN", font=f(20, True), fill=AMBER)

    d.line([(1285, 302), (1465, 302)], fill=EMERALD, width=6)
    d.polygon([(1465, 302), (1445, 290), (1445, 314)], fill=EMERALD)

    d.rounded_rectangle([1470, 250, 1810, 355], radius=16, fill=(52, 18, 32), outline=ROSE, width=3)
    d.text((1500, 272), "DST: SUSPENDED", font=f(26, True), fill=WHITE)
    d.text((1500, 310), "Retroactive Audit Fix", font=f(20, False), fill=ROSE)

    d.rounded_rectangle([70, 505, 1080, 1015], radius=22, fill=CARD, outline=BORDER, width=3)
    d.text((105, 530), "2. DUAL-CLOCK TIMELINE: RETROACTIVE AUDIT RESTATEMENT", font=f(25, True), fill=AMBER)

    d.text((105, 588), "Row A (Original Belief, ingested 2025-01-05, superseded 2025-11-15):", font=f(20, True), fill=MUTED)
    d.rounded_rectangle([105, 622, 1030, 682], radius=10, fill=(14, 52, 74), outline=CYAN, width=2)
    d.text((125, 639), "ISO9001-ACTIVE   [Valid: Jan 01 -> Jun 30]   [Believed by AI on Jun 30!]", font=f(21, True), fill=WHITE)

    d.text((105, 712), "Row B (Nov 15 Audit Restatement, ingested 2025-11-15, superseded = OPEN):", font=f(20, True), fill=MUTED)
    d.rounded_rectangle([105, 746, 520, 806], radius=10, fill=(14, 52, 74), outline=CYAN, width=2)
    d.text((125, 763), "ISO9001-ACTIVE [Jan 01..May 09]", font=f(19, True), fill=WHITE)
    d.rounded_rectangle([535, 746, 1030, 806], radius=10, fill=(64, 20, 34), outline=ROSE, width=3)
    d.text((555, 763), "CERT-SUSPENDED [May 10..Jun 30] (Restated!)", font=f(19, True), fill=ROSE)

    d.rounded_rectangle([105, 845, 1030, 980], radius=14, fill=(12, 34, 28), outline=EMERALD, width=2)
    d.text((130, 864), "TWO QUESTIONS, ONE GRAPH (ZERO OVERWRITES):", font=f(21, True), fill=EMERALD)
    d.text((130, 900), "Q1 (tx_at = 2025-06-30, valid_at = 2025-06-20) -> ISO9001-ACTIVE (What AI knew then)", font=f(19, False), fill=WHITE)
    d.text((130, 936), "Q2 (tx_at = 2026-02-01, valid_at = 2025-06-20) -> CERT-SUSPENDED (What we know now)", font=f(19, False), fill=AMBER)

    d.rounded_rectangle([1115, 505, 1850, 1015], radius=22, fill=CARD, outline=BORDER, width=3)
    d.text((1150, 530), "3. WRITE GATE & INDEXED READ PATH", font=f(25, True), fill=EMERALD)

    steps = [
        ("STEP 1 · WRITE GATE", "Auto-close prior valid_to on state transition", CYAN),
        ("STEP 2 · SUPERSEDE", "Set superseded_at = ingested_at on restatement", AMBER),
        ("STEP 3 · GUARD", "Reject overlapping active-interval contradictions", ROSE),
        ("STEP 4 · 2-HOP READ", "SQLite temporal index + NetworkX subgraph (1.02 ms)", EMERALD),
    ]
    y = 595
    for title, desc, col in steps:
        d.rounded_rectangle([1150, y, 1815, y + 86], radius=14, fill=(15, 23, 42), outline=col, width=2)
        d.text((1175, y + 14), title, font=f(21, True), fill=col)
        d.text((1175, y + 46), desc, font=f(19, False), fill=WHITE)
        y += 102

    im.save(OUT / "bitemporal_dual_clock_arch.png")


def draw_comparison_matrix() -> None:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    d.rectangle([0, 0, W, 10], fill=VIOLET)
    d.rectangle([W // 2, 0, W, 10], fill=EMERALD)
    d.text((70, 46), "WHY FLAT RAG & STATIC GRAPHS FAIL OVER TIME", font=f(42, True), fill=WHITE)
    d.text((70, 102), "Comparing 4 enterprise retrieval architectures on evolving business facts and retroactive audits", font=f(24, False), fill=MUTED)

    cols = [
        ("1. Flat Vector RAG", ROSE, "0.0% Overall", [
            "Blends Q1, Q2, Q3, Q4 chunks",
            "Cosine similarity ignores dates",
            "High anachronism hallucination",
            "Cannot separate audit beliefs",
        ]),
        ("2. Static Overwrite KG", AMBER, "2.8% Overall", [
            "Overwrites old edges in place",
            "Destroys past owners & tiers",
            "0% on evolution / diff queries",
            "0% on retroactive audits",
        ]),
        ("3. Valid-Time KG", CYAN, "66.7% Overall", [
            "Tracks valid_from / valid_to",
            "100% Point-in-Time accuracy",
            "100% Evolution / Diff accuracy",
            "FAILS retroactive audit (0%)",
        ]),
        ("4. Bi-Temporal KG", EMERALD, "100.0% Overall", [
            "Tracks Valid + System Time",
            "100% Point-in-Time & Diff",
            "100% Retroactive Audit belief",
            "0.0% anachronisms · 1.02 ms",
        ]),
    ]

    x = 70
    card_w = 420
    gap = 33
    for title, col, badge, bullets in cols:
        d.rounded_rectangle([x, 185, x + card_w, 960], radius=22, fill=CARD, outline=col, width=4)
        d.rounded_rectangle([x + 24, 215, x + card_w - 24, 285], radius=14, fill=(14, 22, 38), outline=col, width=2)
        d.text((x + 42, 234), title, font=f(26, True), fill=col)

        d.rounded_rectangle([x + 24, 315, x + card_w - 24, 395], radius=14, fill=(22, 33, 56))
        d.text((x + 48, 336), badge, font=f(32, True), fill=WHITE)

        by = 435
        for b in bullets:
            d.rounded_rectangle([x + 24, by, x + card_w - 24, by + 105], radius=12, fill=(12, 19, 34), outline=BORDER, width=2)
            d.text((x + 42, by + 36), "• " + b, font=f(21, False), fill=WHITE)
            by += 124
        x += card_w + gap

    d.text((70, 1005), "Helios Meridian Industrial · 103 Entities · 448 Bi-Temporal Edges · 36 Time-Sensitive Enterprise Queries · 100% Local CPU", font=f(22, True), fill=MUTED)
    im.save(OUT / "rag_vs_static_vs_bitemporal.png")


if __name__ == "__main__":
    draw_bitemporal_arch()
    draw_comparison_matrix()
    print("Generated 2 diagrams in", OUT)
