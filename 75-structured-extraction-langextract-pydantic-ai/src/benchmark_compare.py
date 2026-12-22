"""Head-to-head local benchmark: LangExtract vs Pydantic AI on Northstar MedSupply corpus."""
from __future__ import annotations
import json
import time
from pathlib import Path
from langextract_pipeline import run_pipeline as run_langextract
from pydantic_ai_pipeline import run_pydantic_ai_pipeline

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"


def main() -> None:
    t0 = time.perf_counter()
    lx_res = run_langextract(use_live_llm=False)
    lx_ms = round((time.perf_counter() - t0) * 1000, 1)

    t1 = time.perf_counter()
    pai_res = run_pydantic_ai_pipeline()
    pai_ms = round((time.perf_counter() - t1) * 1000, 1)

    report = {
        "company": "Northstar MedSupply",
        "langextract": {**lx_res, "elapsed_ms": lx_ms},
        "pydantic_ai": {**pai_res, "elapsed_ms": pai_ms},
        "decision_rule": {
            "use_langextract": "Long, messy, multi-paragraph PDFs, contracts, or clinical notes requiring exact character-offset source grounding, JSONL export, and human HTML review.",
            "use_pydantic_ai": "Shorter, predictable inputs (intake forms, emails, API payloads) requiring strict Pydantic v2 types, cross-field math checks, and automatic validation retries.",
            "use_hybrid": "Run LangExtract first to extract grounded evidence spans from long PDFs, then pass those spans into Pydantic AI to emit strict SQL/warehouse-ready rows.",
        },
    }
    (OUT_DIR / "benchmark_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
