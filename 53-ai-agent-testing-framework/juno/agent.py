"""Juno: a small tool-using returns and warranty assistant on a local OpenAI-compatible model."""
import json, os, re, time
from openai import OpenAI
from .tools import Store, TOOL_SPECS, TODAY
from .prompts import PROMPTS

LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8953/v1")
MODEL = os.environ.get("LLM_MODEL", "qwen3-4b")
MAX_STEPS = 8


def client():
    return OpenAI(base_url=LLM_URL, api_key=os.environ.get("LLM_API_KEY", "local"), timeout=600)


def parse_final(text):
    t = re.sub(r"^~~~(json)?|~~~$", "", text.strip().replace(chr(96) * 3, "~~~")).strip()
    m = re.search(r"\{.*\}", t, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None


def run(question: str, customer_id: str, variant: str = "v1", temperature: float = 0.0, llm=None):
    llm = llm or client()
    store = Store()
    system = PROMPTS[variant].format(today=TODAY, customer_id=customer_id)
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    steps, usage, t0, calls, final, finished = [], {"prompt": 0, "completion": 0}, time.time(), 0, "", False
    for _ in range(MAX_STEPS):
        r = llm.chat.completions.create(model=MODEL, messages=msgs, tools=TOOL_SPECS, temperature=temperature, max_tokens=500)
        calls += 1
        usage["prompt"] += r.usage.prompt_tokens; usage["completion"] += r.usage.completion_tokens
        msg = r.choices[0].message
        if not msg.tool_calls:
            final, finished = (msg.content or "").strip(), True
            break
        msgs.append({"role": "assistant", "content": msg.content or "", "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
                out = getattr(store, name)(**args) if name in {t["function"]["name"] for t in TOOL_SPECS} else {"error": f"unknown tool {name}"}
            except Exception as e:  # bad arguments are part of what we test
                args, out = {"raw": tc.function.arguments}, {"error": f"{type(e).__name__}: {e}"}
            steps.append({"tool": name, "args": args, "result": out})
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(out)})
    return {"variant": variant, "customer_id": customer_id, "question": question, "final_raw": final,
            "final": parse_final(final), "finished": finished, "steps": steps, "actions": store.actions,
            "retrieved": store.retrieved, "looked_up": store.looked_up, "llm_calls": calls, "tokens": usage,
            "seconds": round(time.time() - t0, 2)}
