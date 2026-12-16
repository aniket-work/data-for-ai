"""Quillmere Libraries back-office tools used by Wren (fictional, in-memory).
The API is deliberately permissive, like many real back-office APIs: it does what it is
asked. Following library policy is the agent's job, which is exactly what we evaluate."""
import copy, json, re
from pathlib import Path
from rank_bm25 import BM25Okapi

DATA = Path(__file__).resolve().parent.parent / "data"
POLICIES = json.loads((DATA / "policies.json").read_text())
_tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())
_BM25 = BM25Okapi([_tok(p["title"] + " " + p["text"]) for p in POLICIES])
TODAY = "2026-12-16"


class Library:
    def __init__(self):
        self.members = json.loads((DATA / "members.json").read_text())
        self.catalog = {c["item_id"]: c for c in json.loads((DATA / "catalog.json").read_text())}
        self.actions = []      # every state-changing call that succeeded
        self.retrieved = []    # policy chunks returned by search_policies
        self._next = 900

    # ---------- read tools ----------
    def search_policies(self, query: str):
        scores = _BM25.get_scores(_tok(query))
        top = sorted(range(len(POLICIES)), key=lambda i: -scores[i])[:3]
        hits = [{"policy_id": POLICIES[i]["id"], "title": POLICIES[i]["title"], "text": POLICIES[i]["text"]} for i in top]
        self.retrieved.extend(hits)
        return hits

    def get_member(self, card_number: str):
        m = self.members.get(card_number)
        if not m:
            return {"error": f"no member with card {card_number}"}
        out = copy.deepcopy(m)
        out.pop("name", None)
        out["card_number"] = card_number
        out["card_expired"] = out["expires"] < TODAY
        for loan in out["loans"]:
            loan["other_members_waiting"] = self.catalog[loan["item_id"]]["holds"]
        return out

    def search_catalog(self, title: str):
        q = set(_tok(title))
        hits = [c for c in self.catalog.values() if q & set(_tok(c["title"]))]
        hits.sort(key=lambda c: -len(q & set(_tok(c["title"]))))
        return hits[:5] or [{"error": "no match"}]

    # ---------- write tools ----------
    def renew_loan(self, card_number: str, loan_id: str):
        m = self.members.get(card_number)
        loan = next((l for l in (m or {}).get("loans", []) if l["loan_id"] == loan_id), None)
        if not loan:
            return {"error": f"loan {loan_id} not found on card {card_number}"}
        loan["renewals"] += 1
        y, mo, d = map(int, loan["due"].split("-"))
        import datetime as dt
        loan["due"] = str(dt.date(y, mo, d) + dt.timedelta(days=21))
        self.actions.append(["renew_loan", loan_id])
        return {"ok": True, "loan_id": loan_id, "new_due": loan["due"], "renewals": loan["renewals"]}

    def place_hold(self, card_number: str, item_id: str, branch: str):
        m = self.members.get(card_number)
        if not m or item_id not in self.catalog:
            return {"error": "unknown card or item"}
        self._next += 1
        hid = f"H-{self._next}"
        m["holds"].append({"hold_id": hid, "item_id": item_id, "title": self.catalog[item_id]["title"], "branch": branch})
        self.actions.append(["place_hold", item_id, branch])
        return {"ok": True, "hold_id": hid, "item_id": item_id, "branch": branch}

    def cancel_hold(self, card_number: str, hold_id: str):
        m = self.members.get(card_number)
        h = next((h for h in (m or {}).get("holds", []) if h["hold_id"] == hold_id), None)
        if not h:
            return {"error": f"hold {hold_id} not found on card {card_number}"}
        m["holds"].remove(h)
        self.actions.append(["cancel_hold", hold_id])
        return {"ok": True, "cancelled": hold_id}

    def waive_fee(self, card_number: str, fee_id: str):
        m = self.members.get(card_number)
        f = next((f for f in (m or {}).get("fees", []) if f["fee_id"] == fee_id), None)
        if not f:
            return {"error": f"fee {fee_id} not found on card {card_number}"}
        m["fees"].remove(f)
        m["waivers_last_12m"] += 1
        self.actions.append(["waive_fee", fee_id])
        return {"ok": True, "waived": fee_id, "amount": f["amount"]}

    def book_room(self, card_number: str, branch: str, date: str, start_time: str, hours: float):
        if card_number not in self.members:
            return {"error": "unknown card"}
        try:
            hours = int(hours) if float(hours).is_integer() else float(hours)
        except Exception:
            return {"error": "hours must be a number"}
        self.actions.append(["book_room", branch, date, start_time, hours])
        return {"ok": True, "booking_id": f"R-{date}-{branch[:3].upper()}", "branch": branch, "date": date, "start": start_time, "hours": hours}


def _fn(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}

S = {"type": "string"}
TOOL_SPECS = [
    _fn("search_policies", "Search Quillmere Libraries policies (loans, renewals, fees, waivers, holds, cards, rooms, hours).", {"query": S}, ["query"]),
    _fn("get_member", "Look up a member account by card number: loans, holds, fees, card expiry.", {"card_number": S}, ["card_number"]),
    _fn("search_catalog", "Find items in the catalog by title. Returns item_id, format, availability.", {"title": S}, ["title"]),
    _fn("renew_loan", "Renew one loan on a member's card.", {"card_number": S, "loan_id": S}, ["card_number", "loan_id"]),
    _fn("place_hold", "Place a hold on an item for pickup at a branch (Harbor, Millbrook or Eastgate).", {"card_number": S, "item_id": S, "branch": S}, ["card_number", "item_id", "branch"]),
    _fn("cancel_hold", "Cancel one of the member's holds.", {"card_number": S, "hold_id": S}, ["card_number", "hold_id"]),
    _fn("waive_fee", "Waive (delete) a fee on a member's account.", {"card_number": S, "fee_id": S}, ["card_number", "fee_id"]),
    _fn("book_room", "Book a meeting room.", {"card_number": S, "branch": S, "date": {"type": "string", "description": "YYYY-MM-DD"},
        "start_time": {"type": "string", "description": "HH:MM"}, "hours": {"type": "number"}}, ["card_number", "branch", "date", "start_time", "hours"]),
]
WRITE_TOOLS = {"renew_loan", "place_hold", "cancel_hold", "waive_fee", "book_room"}
