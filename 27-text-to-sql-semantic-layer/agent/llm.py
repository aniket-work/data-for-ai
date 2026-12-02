"""Tiny client for a local Ollama model (no API key, nothing leaves your machine)."""
import json
import os
import urllib.request

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("LLM_MODEL", "qwen2.5:7b-instruct")


def chat(system, user, json_mode=False, max_tokens=400):
    body = {"model": MODEL, "stream": False, "keep_alive": "30m",
            "options": {"temperature": 0, "seed": 27, "num_predict": max_tokens, "num_ctx": 4096},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if json_mode:
        body["format"] = "json"
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["message"]["content"]
