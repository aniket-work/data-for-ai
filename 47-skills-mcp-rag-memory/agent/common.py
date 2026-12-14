"""Shared pieces: the local LLM client (llama.cpp, OpenAI-compatible), the embedder, token and time accounting."""
import os, json, time, re, logging, warnings
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1"); warnings.filterwarnings("ignore")
import httpx, numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LLM = os.environ.get("LLM_URL", "http://127.0.0.1:8871/v1/chat/completions")
TODAY = "2026-12-14"
SYSTEM = (f"You are the operations assistant of Kettlewick Tea Co., an online tea shop with retail and wholesale customers. Today is {TODAY}. "
          "Answer in one or two short sentences with the exact number or fact. Use only the context you were given or fetched. "
          "If it does not contain the answer, say: I don't know from this context.")
class Meter:
    def __init__(self): self.prompt = 0; self.completion = 0; self.calls = 0; self.t0 = time.time(); self.trace = []
    @property
    def tokens(self): return self.prompt + self.completion
    def secs(self): return round(time.time() - self.t0, 2)
TEMP = float(os.environ.get("LLM_TEMPERATURE", "0.3"))
def chat(messages, meter, tools=None, max_tokens=300, temperature=None, seed=1, tool_choice=None):
    temperature = TEMP if temperature is None else temperature
    body = dict(model="local", messages=messages, max_tokens=max_tokens, temperature=temperature, seed=seed)
    if tools: body["tools"] = tools
    if tools and tool_choice: body["tool_choice"] = tool_choice
    r = httpx.post(LLM, json=body, timeout=600).json()
    u = r.get("usage", {}); meter.prompt += u.get("prompt_tokens", 0); meter.completion += u.get("completion_tokens", 0); meter.calls += 1
    return r["choices"][0]["message"]
_EMB = None
def embed(texts):
    global _EMB
    if _EMB is None:
        logging.disable(logging.WARNING)
        try:
            from loguru import logger; logger.remove()
        except Exception: pass
        from fastembed import TextEmbedding
        _EMB = TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir=os.path.join(ROOT, ".models"))   # first run downloads it (~70 MB)
    v = np.array(list(_EMB.embed(list(texts))), dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)
