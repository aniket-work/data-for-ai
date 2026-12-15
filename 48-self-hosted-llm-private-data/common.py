"""Shared helpers: load notes, call the local OpenAI-compatible server, apply redactions."""
import json, os, re, time
from pathlib import Path
import requests

HERE = Path(__file__).parent
BASE_URL = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8881/v1")
TYPES = ["NAME", "DOB", "PHONE", "EMAIL", "ADDRESS", "HEALTH_ID"]

def load_notes():
    return [json.loads(l) for l in (HERE / "data" / "intake_notes.jsonl").read_text().splitlines() if l.strip()]

SYSTEM = (
    "You find personal information in physiotherapy clinic notes so it can be redacted. "
    "Return every span that identifies the patient or another private person: "
    "NAME (any person's name, full or first name only, every mention), DOB (date of birth), PHONE, EMAIL, "
    "ADDRESS (street address with town), HEALTH_ID (health card or health number). "
    "Copy each span exactly as written in the note. "
    "Do NOT return visit dates, invoice numbers, pain scores, room numbers or exercises."
)
# A grammar that allows only a little whitespace between tokens, so the model cannot spend its budget on blank space.
# (With a plain JSON schema, one quantization sometimes spent its whole token budget on blank space.)
GRAMMAR = r'''root ::= "{" ws "\"items\":" ws "[" ws ( item ( ws "," ws item )* )? ws "]" ws "}"
item ::= "{" ws "\"type\":" ws "\"" type "\"," ws "\"text\":" ws "\"" str "\"" ws "}"
type ::= "NAME" | "DOB" | "PHONE" | "EMAIL" | "ADDRESS" | "HEALTH_ID"
str ::= [^"\\\n]{1,80}
ws ::= "" | " " | "\n" [ ]{0,8}
'''
SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"type": {"type": "string", "enum": TYPES}, "text": {"type": "string"}},
        "required": ["type", "text"]}}},
    "required": ["items"],
}

def llm_find(note_text, max_tokens=400, seed=1):
    """Ask the local model for PII spans. Returns (items, usage, seconds, raw text)."""
    body = {
        "model": "local",
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": note_text}],
        "temperature": 0, "seed": seed, "max_tokens": max_tokens,
        "grammar": GRAMMAR,
    }
    t0 = time.time()
    r = requests.post(f"{BASE_URL}/chat/completions", json=body, timeout=600)
    r.raise_for_status()
    js = r.json()
    secs = time.time() - t0
    raw = js["choices"][0]["message"]["content"]
    try:
        items = json.loads(raw).get("items", [])
    except Exception:   # cut off at max_tokens: keep every complete item before the cut
        items = [{"type": t, "text": x} for t, x in re.findall(r'\{\s*"type":\s*"(\w+)",\s*"text":\s*"([^"]*)"\s*\}', raw)]
    return items, js.get("usage", {}), secs, raw

def redact(text, items):
    """Replace every found span (longest first) with [TYPE]."""
    spans = sorted({(i["type"], i["text"].strip()) for i in items if i.get("text", "").strip()},
                   key=lambda x: -len(x[1]))
    for t, s in spans:
        text = re.sub(re.escape(s), f"[{t}]", text, flags=re.I)
    return text

def hybrid(text, llm_items, regex_items):
    """Hybrid = everything the model found
    + regex for the strict patterns (email, phone, health ID), as a safety net
    + every word of a found name, so a later first-name-only mention is caught too.
    Regex dates are NOT used: any date looks like a birth date to a regex."""
    items = list(llm_items) + [i for i in regex_items if i["type"] in ("EMAIL", "PHONE", "HEALTH_ID")]
    for i in llm_items:
        if i.get("type") == "NAME":
            items += [{"type": "NAME", "text": w} for w in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", i.get("text", ""))]
    return items
