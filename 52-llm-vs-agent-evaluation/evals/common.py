"""Shared helpers: tasks, runs, contexts and a local judge with call/token/time accounting."""
import json, os, threading, time
from pathlib import Path

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
ROOT = Path(__file__).resolve().parent.parent
JUDGE_URL = os.environ.get("JUDGE_URL", os.environ.get("LLM_URL", "http://127.0.0.1:8952/v1"))
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "qwen3-4b")


def tasks():
    return {t["id"]: t for t in json.loads((ROOT / "data/tasks.json").read_text())}


def runs(name="runs"):
    return {r["id"]: r for r in map(json.loads, (ROOT / f"runs/{name}.jsonl").read_text().splitlines())}


def contexts(run):
    """Everything the agent saw: each policy chunk, plus every other tool result as JSON."""
    out = []
    for s in run["steps"]:
        if s["tool"] == "search_policies" and isinstance(s["result"], list):
            out += [f'{h["title"]}: {h["text"]}' for h in s["result"]]
        else:
            out.append(f'{s["tool"]} returned {json.dumps(s["result"])}')
    return out


class Meter:
    """Counts judge calls, tokens and wall time (shared by every framework)."""
    def __init__(self):
        self.lock = threading.Lock(); self.calls = 0; self.prompt = 0; self.completion = 0
    def add(self, usage):
        with self.lock:
            self.calls += 1
            if usage is not None:
                self.prompt += usage.prompt_tokens or 0; self.completion += usage.completion_tokens or 0
    def snap(self):
        return {"judge_calls": self.calls, "prompt_tokens": self.prompt, "completion_tokens": self.completion}


METER = Meter()


def metered(client):
    """Wrap client.chat.completions.create (sync or async) so every judge call is counted."""
    from openai import AsyncOpenAI
    comp = client.chat.completions
    orig = comp.create
    if isinstance(client, AsyncOpenAI):
        async def create(*a, **k):
            r = await orig(*a, **k); METER.add(getattr(r, "usage", None)); return r
    else:
        def create(*a, **k):
            r = orig(*a, **k); METER.add(getattr(r, "usage", None)); return r
    comp.create = create
    return client


def openai_clients():
    from openai import OpenAI, AsyncOpenAI
    kw = dict(base_url=JUDGE_URL, api_key=os.environ.get("JUDGE_API_KEY", "local"), timeout=600, max_retries=1)
    return metered(OpenAI(**kw)), metered(AsyncOpenAI(**kw))


def save_jsonl(path, rows):
    path = ROOT / path; path.parent.mkdir(exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
