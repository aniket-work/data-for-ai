"""Shared helpers for the scripts: load cases, runs, judge cache, labels; colours for the terminal."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from agentcheck import checks as C
from agentcheck.judge import judge, _load

R, G, Y, M, B, X = "\033[38;2;255;77;109m", "\033[38;2;46;230;214m", "\033[38;2;255;179;193m", "\033[38;2;148;163;184m", "\033[1m", "\033[0m"


def cases():
    return {c["id"]: c for c in map(json.loads, (ROOT / "dataset/suite.jsonl").read_text().splitlines())}


def runs(name):
    p = ROOT / "runs" / f"{name}.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def labels(variant):
    p = ROOT / "labels" / f"{variant}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def full_eval(run, case, cache):
    """Deterministic checks, then the judge only if no deterministic hallucination check fired (cached verdicts only)."""
    det = C.evaluate(run, case)
    det_h = [n for n in C.HALLUCINATION_CHECKS if det[n][0] == "fail"]
    j = None
    if not det_h:
        st, detail, _ = judge(run, case, cache=cache)   # cache hit when judge_all.py ran
        j = (st, detail)
    return det, det_h, j
