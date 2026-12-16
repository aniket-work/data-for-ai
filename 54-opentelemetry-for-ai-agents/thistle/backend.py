"""Thistlegate back-office systems the agents call as tools (catalog, crews, permits, CRM, labour table).
Latencies are simulated to match the real systems: the crew scheduler is slow per lookup and the city
permit portal is slower still (and Ashbury's portal fails every other call with a 503)."""
import hashlib, json, sys, threading, time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from thistle import telemetry

DATA = Path(__file__).resolve().parent.parent / "data"
CATALOG = json.loads((DATA / "catalog.json").read_text())
CREWS = json.loads((DATA / "crews.json").read_text())
CUSTOMERS = {c["id"]: c for c in json.loads((DATA / "customers.json").read_text())}
HOURS_PER_SQFT = {"kitchen": 1.1, "bathroom": 1.6, "basement": 0.45, "deck": 0.5, "flooring": 0.12, "painting": 0.06}
RATE = 85
_lock = threading.Lock(); _ashbury = {"n": 0}


def q(query):
    return {k: v[0] for k, v in parse_qs(query).items()}


def catalog(h, path, query, body):
    time.sleep(0.1); return 200, {"items": CATALOG}


def search(h, path, query, body):
    time.sleep(0.15)
    words = set(q(query).get("q", "").lower().replace(",", " ").split())
    k = int(q(query).get("k", 12))
    scored = []
    for it in CATALOG:
        hay = set((it["name"] + " " + it["tags"] + " " + it["category"]).lower().replace(",", " ").split())
        s = len(words & hay)
        if s:
            scored.append((s, it))
    scored.sort(key=lambda x: -x[0])
    return 200, {"items": [it for _, it in scored[:k]]}


def crews(h, path, query, body):
    time.sleep(0.05); return 200, {"crews": CREWS}


def availability(h, path, query, body):
    time.sleep(0.7)                                   # the scheduling system answers one crew at a time
    crew = path.rstrip("/").split("/")[-2]; week = q(query)["week"]
    hsh = int(hashlib.md5(f"{crew}{week}".encode()).hexdigest(), 16)
    free = hsh % 3 != 0
    nxt = date.fromisoformat(week) + timedelta(weeks=0 if free else 1 + hsh % 3)
    return 200, {"crew_id": crew, "week": week, "available": free, "next_open_week": nxt.isoformat()}


def permits(h, path, query, body):
    p = q(query); city = p.get("city", ""); job = p.get("job", "")
    time.sleep(1.6)                                   # municipal permit portal
    if city.lower() == "ashbury":
        with _lock:
            _ashbury["n"] += 1; n = _ashbury["n"]
        if n % 2 == 1:
            return 503, {"error": "permit portal busy"}
    needed = job in ("kitchen", "bathroom", "basement", "deck")
    return 200, {"city": city, "job": job, "permit_required": needed, "processing_weeks": 2 if needed else 0}


def customer(h, path, query, body):
    time.sleep(0.05); return 200, CUSTOMERS.get(path.rstrip("/").split("/")[-1], {})


def labour(h, path, query, body):
    time.sleep(0.05); p = q(query)
    hours = round(HOURS_PER_SQFT.get(p.get("job"), 0.5) * float(p.get("area", 100)), 1)
    return 200, {"hours": hours, "rate": RATE}


if __name__ == "__main__":
    telemetry.setup("thistle-backend")
    telemetry.serve(18857, {("GET", "/materials/search"): search, ("GET", "/materials/catalog"): catalog,
                            ("GET", "/crews/"): availability, ("GET", "/crews"): crews, ("GET", "/permits"): permits,
                            ("GET", "/customers/"): customer, ("GET", "/labour"): labour})
