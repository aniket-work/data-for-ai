#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Vector search over the Northvane service documents, naive vs. governed.

  python scripts/search_docs.py "question"            naive top-3 next to active-only top-3
"""
from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("RUST_LOG", "error")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

from index_documents import search  # noqa: E402

BLUE, CLAY = "#0EA5E9", "#E07A5F"
console = Console(width=int(os.environ.get("TOUR_WIDTH", "118")))


def show(title: str, hits: list[dict], color: str) -> None:
    t = Table(title=title, title_justify="left", header_style=f"bold {color}", title_style=f"bold {color}")
    t.add_column("score", justify="right")
    t.add_column("document")
    t.add_column("status")
    t.add_column("passage", max_width=78, no_wrap=True)
    for h in hits:
        st = f"[{CLAY}]{h['status']}[/]" if h["status"] != "active" else f"[{BLUE}]{h['status']}[/]"
        t.add_row(f"{h['score']:.3f}", h["doc_id"], st, h["text"][:78])
    console.print(t)


def main() -> int:
    q = " ".join(sys.argv[1:]) or "DW-400 shows drain fault E24, what should technicians do?"
    console.print(f"[bold]query:[/] {q}   [dim](bge-small-en-v1.5 embeddings, LanceDB, cosine)[/]")
    show("Naive vector search: top 3 by similarity", search(q, k=3, active_only=False), CLAY)
    show("Governed vector search: top 3 WHERE status = 'active' (metadata prefilter)", search(q, k=3, active_only=True), BLUE)
    return 0


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    os._exit(rc)
