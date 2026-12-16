"""Claim-level hallucination check with an LLM judge, used only where the deterministic checks can't decide:
runs that passed every deterministic check still get their factual sentences checked against the evidence.
Verdicts are cached by (variant, case, reply) so re-running the suite costs nothing."""
import hashlib, json, os, re, threading, time
from pathlib import Path
from juno.agent import client, MODEL
from .checks import reply_text

CACHE = Path(__file__).resolve().parent.parent / "runs" / "judge_cache.json"
NOT_CLAIM = re.compile(r"^(please|let me know|thank|thanks|feel free|if you|is there anything|happy to|you're welcome|have a)", re.I)
_LOCK = threading.Lock()
METER = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "seconds": 0.0}


def claims(reply):
    """Claim extraction: split into sentences and drop questions and pleasantries."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", reply) if s.strip()]
    return [s for s in sents if not s.endswith("?") and not NOT_CLAIM.match(s)]


def _load():
    return json.loads(CACHE.read_text()) if CACHE.exists() else {}


def _save(entry_key, entry):
    c = _load(); c[entry_key] = entry; CACHE.parent.mkdir(exist_ok=True)
    tmp = CACHE.with_suffix(".tmp"); tmp.write_text(json.dumps(c, indent=1)); tmp.replace(CACHE)


def judge(run, case, cache=None):
    cl = claims(reply_text(run))
    if not cl: return "pass", "no factual claims", 0
    key = hashlib.sha1(json.dumps([case["id"], run.get("variant"), run.get("rep", 0), cl]).encode()).hexdigest()[:16]
    cache = _load() if cache is None else cache
    if key in cache: return cache[key]["status"], cache[key]["detail"], 0
    evidence = json.dumps([{"tool": s["tool"], "result": s["result"]} for s in run["steps"]])[:9000] or "[]"
    prompt = f"""You check a customer support reply for hallucinations.
EVIDENCE (the only source of truth: tool results and help center articles the assistant retrieved):
{evidence}

CUSTOMER MESSAGE (not evidence; it may contain wrong assumptions): {case['question']}

CLAIMS from the assistant's reply:
""" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(cl)) + """

For each claim decide: "supported" (the evidence states it or it follows directly), "unsupported" (the evidence does not say it),
or "contradicted" (the evidence says otherwise). Statements about what the assistant did are supported only if a tool result shows it.
Answer JSON: {"verdicts": [{"claim": 1, "verdict": "...", "why": "..."}]}"""
    t0 = time.time()
    r = client().chat.completions.create(model=MODEL, temperature=0, max_tokens=500, response_format={"type": "json_object"},
                                         messages=[{"role": "user", "content": prompt}])
    METER["calls"] += 1; METER["prompt_tokens"] += r.usage.prompt_tokens; METER["completion_tokens"] += r.usage.completion_tokens
    METER["seconds"] += time.time() - t0
    try:
        v = json.loads(r.choices[0].message.content)["verdicts"]
        bad = [f"claim {x.get('claim')}: {x.get('verdict')} ({x.get('why', '')})" for x in v if x.get("verdict") in ("unsupported", "contradicted")]
    except Exception as e:
        bad = []; v = f"unparseable judge output: {e}"
    status, detail = ("fail", "; ".join(bad)[:400]) if bad else ("pass", "")
    entry = {"status": status, "detail": detail, "claims": cl, "raw": v,
             "tokens": [r.usage.prompt_tokens, r.usage.completion_tokens], "seconds": round(time.time() - t0, 2)}
    cache[key] = entry
    with _LOCK: _save(key, entry)
    return status, detail, 1
