"""Measure the local server: time to first token, latency and throughput with 1, 2, 4 and 8 users at once.

Each "user" sends one real redaction request (a note plus the PII prompt). Streaming lets us time the first token.
usage: python bench.py --out runs/bench_q4.json [--levels 1,2,4,8] [--requests 8]
"""
import argparse, json, statistics, time
from concurrent.futures import ThreadPoolExecutor
import requests
from common import BASE_URL, SYSTEM, SCHEMA, load_notes

def one(note):
    body = {"model": "local", "stream": True, "temperature": 0, "max_tokens": 300,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": note["text"]}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "pii", "schema": SCHEMA}}}
    t0 = time.time(); ttft = None; usage = {}
    with requests.post(f"{BASE_URL}/chat/completions", json=body, stream=True, timeout=900) as r:
        for line in r.iter_lines():
            if not line.startswith(b"data: ") or line == b"data: [DONE]":
                continue
            js = json.loads(line[6:])
            if ttft is None and js.get("choices") and js["choices"][0].get("delta", {}).get("content"):
                ttft = time.time() - t0
            if js.get("usage"):
                usage = js["usage"]
    return {"ttft": ttft, "latency": time.time() - t0, "out_tokens": usage.get("completion_tokens", 0),
            "in_tokens": usage.get("prompt_tokens", 0)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--levels", default="1,2,4,8")
    ap.add_argument("--requests", type=int, default=8)
    a = ap.parse_args()
    notes = load_notes()
    one(notes[0])  # warm up
    print(f"{'users':>5} {'requests':>8} {'wall s':>7} {'all users tok/s':>15} {'per user tok/s':>14} {'first token s':>13} {'latency s':>9}", flush=True)
    results = []
    for c in [int(x) for x in a.levels.split(",")]:
        batch = notes[:max(a.requests, c)]
        t0 = time.time()
        with ThreadPoolExecutor(c) as ex:
            rows = list(ex.map(one, batch))
        wall = time.time() - t0
        out_tok = sum(r["out_tokens"] for r in rows)
        res = {"users": c, "requests": len(rows), "wall_s": round(wall, 1),
               "agg_out_tok_s": round(out_tok / wall, 1),
               "per_user_tok_s": round(statistics.mean(r["out_tokens"] / r["latency"] for r in rows), 1),
               "ttft_s": round(statistics.mean(r["ttft"] for r in rows), 2),
               "latency_s": round(statistics.mean(r["latency"] for r in rows), 1),
               "avg_in_tokens": round(statistics.mean(r["in_tokens"] for r in rows)),
               "avg_out_tokens": round(statistics.mean(r["out_tokens"] for r in rows))}
        results.append(res)
        print(f"{c:>5} {len(rows):>8} {res['wall_s']:>7} {res['agg_out_tok_s']:>15} {res['per_user_tok_s']:>14} {res['ttft_s']:>13} {res['latency_s']:>9}", flush=True)
    json.dump(results, open(a.out, "w"), indent=1)
