"""The classic baseline: regular expressions. Fast and free, but blind to names and addresses."""
import re

PATTERNS = {
    "EMAIL": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "PHONE": r"\b\d{3}-\d{3}-\d{4}\b",
    "HEALTH_ID": r"\b\d{4}-\d{3}-\d{3}-[A-Z]{2}\b",
    "DOB": r"\b\d{4}-\d{2}-\d{2}\b|\b\d{2}/\d{2}/\d{4}\b|\b\d{1,2} [A-Z][a-z]{2} \d{4}\b",
}

def regex_find(text):
    return [{"type": t, "text": m.group(0)} for t, p in PATTERNS.items() for m in re.finditer(p, text)]
