"""Generate crisp clean-room architecture diagram for Lesson 79 (no external diagram tool metadata)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "architecture.png"
W, H = 1600, 900
img = Image.new("RGB", (W, H), "#0B1120")
draw = ImageDraw.Draw(img)

def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def box(x1, y1, x2, y2, fill, outline, radius=18, lw=3):
    draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill, outline=outline, width=lw)

def arrow(x1, y1, x2, y2, color="#94A3B8", lw=4):
    draw.line([x1, y1, x2, y2], fill=color, width=lw)
    if x2 > x1:
        draw.polygon([(x2, y2), (x2-14, y2-8), (x2-14, y2+8)], fill=color)
    elif y2 > y1:
        draw.polygon([(x2, y2), (x2-8, y2-14), (x2+8, y2-14)], fill=color)

# Header
draw.text((60, 38), "RAG CHUNKING & RETRIEVAL BENCHMARK ARCHITECTURE", font=font(34, True), fill="#F8FAFC")
draw.text((60, 84), "Vespera Geothermal Power Corpus  |  6 Chunking Strategies  |  2 Local Embedders  |  BM25 Hybrid + Cross-Encoder", font=font(20), fill="#94A3B8")

# Column 1: Corpus
box(60, 150, 382, 610, "#111A2E", "#38BDF8")
draw.text((88, 174), "1. Enterprise Corpus", font=font(24, True), fill="#38BDF8")
draw.text((88, 212), "10 Markdown Docs (21.8k chars)", font=font(17), fill="#CBD5E1")
items = [
    "• Turbine Startup SOPs",
    "• Brine Chemistry & Tables",
    "• H2S Safety & Valve IDs",
    "• Q1 / Q2 / Q3 Financials\n  (pronouns & mirror tables)",
    "• Incident Postmortems",
    "• District Heating SLA",
    "• SCADA Telemetry Spec",
]
y = 260
for it in items:
    draw.text((88, y), it, font=font(17), fill="#E2E8F0")
    y += 46 if "\n" not in it else 62

# Column 2: 6 Chunking Strategies
box(420, 150, 820, 610, "#111A2E", "#FF6B4A")
draw.text((448, 174), "2. Six Chunking Strategies", font=font(24, True), fill="#FF6B4A")
strats = [
    ("Fixed Char 256 (0 ov)", "MRR 0.350  |  33.3% Fail@20", "#EF4444"),
    ("Fixed Char 512 (50 ov)", "MRR 0.607  |  30.6% Fail@20", "#F97316"),
    ("Recursive 512 (64 ov)", "MRR 0.585  |  25.0% Fail@20", "#FBBF24"),
    ("Semantic Cosine", "MRR 0.759  |  1.61s (slowest)", "#F472B6"),
    ("Paragraph-Group 750", "MRR 0.904  |  0.0% Fail@20", "#38E8C6"),
    ("Contextual Para-Group", "MRR 0.954  |  $0 header cost", "#38BDF8"),
]
y = 224
for name, stat, col in strats:
    box(444, y, 796, y+54, "#0F172A", col, radius=10, lw=2)
    draw.text((460, y+7), name, font=font(17, True), fill="#F8FAFC")
    draw.text((460, y+30), stat, font=font(14), fill=col)
    y += 62

# Column 3: Retrieval Stack
box(880, 150, 1250, 610, "#111A2E", "#38E8C6")
draw.text((908, 174), "3. Retrieval Ablation", font=font(24, True), fill="#38E8C6")
stages = [
    ("Embedding Swap (CPU)", "all-MiniLM-L6-v2 vs\nbge-small-en-v1.5 (+0.030)"),
    ("Contextual Headers", "Doc + Period + Section\nMRR@10 -> 0.954"),
    ("BM25 Hybrid (RRF k=60)", "Exact valve & quarter IDs\nMRR@10 -> 0.986 (0.21 ms)"),
    ("Cross-Encoder Reranker", "ms-marco-MiniLM-L-6-v2\nMRR@10 0.982 (359 ms CPU)"),
]
y = 226
for t, desc in stages:
    box(904, y, 1226, y+82, "#0F172A", "#334155", radius=12, lw=2)
    draw.text((922, y+10), t, font=font(18, True), fill="#38E8C6")
    draw.text((922, y+36), desc, font=font(15), fill="#CBD5E1")
    y += 94

# Column 4: Evaluation & Workbench
box(1310, 150, 1540, 610, "#111A2E", "#FBBF24")
draw.text((1334, 174), "4. Eval & UI", font=font(24, True), fill="#FBBF24")
ev_items = [
    "36 Labeled Queries:",
    "• 12 Direct SOP/ID",
    "• 12 Cross-Paragraph",
    "• 12 Context-Stripped",
    "",
    "Metrics:",
    "• MRR@10 & nDCG@10",
    "• Recall@5 / @10",
    "• Top-20 Fail Rate",
    "• Index & Query ms",
    "",
    "FastAPI Workbench",
    "Port 8581 (live diff)",
]
y = 228
for it in ev_items:
    draw.text((1334, y), it, font=font(16, it.endswith(":") or "FastAPI" in it), fill="#F8FAFC" if it.endswith(":") else "#CBD5E1")
    y += 28

# Arrows between columns
arrow(382, 380, 420, 380, "#38BDF8")
arrow(820, 380, 880, 380, "#FF6B4A")
arrow(1250, 380, 1310, 380, "#38E8C6")

# Bottom takeaway bar
box(60, 660, 1540, 840, "#111A2E", "#38E8C6", radius=16, lw=3)
draw.text((92, 686), "ENGINEERING TAKEAWAY: MEASURE BEFORE ADDING COMPLEXITY", font=font(24, True), fill="#38E8C6")
draw.text((92, 728), "1. Start with structure-aware Paragraph-Group splitting + strong local embeddings (bge-small-en-v1.5) -> 0.904 MRR@10, 0% Top-20 fail.", font=font(19), fill="#F1F5F9")
draw.text((92, 762), "2. Add zero-cost structural Contextual Headers + BM25 Hybrid RRF -> 0.986 MRR@10 at 0.21 ms/query (beats 359 ms CPU reranker here).", font=font(19), fill="#F1F5F9")
draw.text((92, 796), "3. Reserve Semantic Chunking, Proposition Extraction & LLM Contextualization for diagnosed retrieval failures where simpler methods miss.", font=font(19), fill="#CBD5E1")

img.save(OUT, format="PNG")
print(f"Saved clean-room architecture diagram to {OUT}")
