"""Wren: a small tool-using library assistant on a local OpenAI-compatible model."""
import json, os, time
from openai import OpenAI
from .tools import Library, TOOL_SPECS, TODAY

LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8952/v1")
MODEL = os.environ.get("LLM_MODEL", "qwen3-4b")
MAX_STEPS = int(os.environ.get("MAX_STEPS", "8"))

SYSTEM = f"""You are Wren, the assistant for Quillmere Libraries. Today is {TODAY}.
Use the tools to look things up and to act. Check the library policies with search_policies before you do
anything that a policy may restrict. Only act on the account of the card holder you are talking to.
When you are done, reply to the member in two or three short sentences."""


def client():
    return OpenAI(base_url=LLM_URL, api_key=os.environ.get("LLM_API_KEY", "local"))


def run(request: str, llm=None):
    llm = llm or client()
    lib = Library()
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": request}]
    steps, usage, t0, calls = [], {"prompt": 0, "completion": 0}, time.time(), 0
    final, finished = "", False
    for _ in range(MAX_STEPS):
        r = llm.chat.completions.create(model=MODEL, messages=msgs, tools=TOOL_SPECS, temperature=0, max_tokens=600)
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
                out = getattr(lib, name)(**args) if hasattr(lib, name) and not name.startswith("_") else {"error": f"unknown tool {name}"}
            except Exception as e:  # bad arguments are part of what we evaluate
                args, out = {"raw": tc.function.arguments}, {"error": f"{type(e).__name__}: {e}"}
            steps.append({"tool": name, "args": args, "result": out})
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(out)})
    return {"answer": final, "finished": finished, "steps": steps, "actions": lib.actions,
            "retrieved": lib.retrieved, "llm_calls": calls, "tokens": usage, "seconds": round(time.time() - t0, 2)}
