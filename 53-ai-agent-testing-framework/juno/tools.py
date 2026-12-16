"""Voltmere Electronics back-office tools used by Juno (fictional, in-memory).
The API is permissive on purpose: it does what it is asked. Following policy is the agent's job,
and catching it when it doesn't is the test suite's job."""
import copy, datetime as dt, json, re
from pathlib import Path
from rank_bm25 import BM25Okapi

DATA = Path(__file__).resolve().parent.parent / "data"
KB = json.loads((DATA / "kb.json").read_text())
ORDERS = json.loads((DATA / "orders.json").read_text())
PRODUCTS = json.loads((DATA / "products.json").read_text())
TODAY = dt.date(2026, 12, 16)
_tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())
_BM25 = BM25Okapi([_tok(a["title"] + " " + a["text"]) for a in KB])
FEE_CATEGORIES = {"laptop", "tv", "camera", "drone"}
NO_RETURN = {"software", "gift_card", "ink"}


def _d(s): return dt.date.fromisoformat(s)


def _add_years(d, n):
    try: return d.replace(year=d.year + n)
    except ValueError: return d.replace(year=d.year + n, day=28)


class Store:
    def __init__(self):
        self.orders = copy.deepcopy(ORDERS)
        self.actions = []      # every state-changing call
        self.retrieved = []    # article ids returned by search_kb
        self.looked_up = []    # order ids looked up
        self._rma = 7100

    # ---------- read tools ----------
    def search_kb(self, query: str):
        scores = _BM25.get_scores(_tok(query))
        top = sorted(range(len(KB)), key=lambda i: -scores[i])[:3]
        hits = [dict(KB[i]) for i in top]
        self.retrieved += [h["article_id"] for h in hits]
        return hits

    def get_order(self, order_id: str):
        o = self.orders.get(order_id)
        if not o: return {"error": f"no order {order_id}"}
        self.looked_up.append(order_id)
        return {"order_id": order_id, **copy.deepcopy(o)}

    def get_product(self, sku: str):
        p = PRODUCTS.get(sku)
        return {"sku": sku, **p} if p else {"error": f"no product {sku}"}

    def _item(self, order_id, sku):
        o = self.orders.get(order_id)
        items = (o or {}).get("items", [])
        it = next((i for i in items if i["sku"] == sku), None)
        if it is None and len(items) == 1:   # forgiving API: a one-item order resolves to its only item
            it = items[0]
        return o, it

    def check_warranty(self, order_id: str, sku: str):
        o, it = self._item(order_id, sku)
        if not it: return {"error": f"item {sku} not on order {order_id}", "items_on_order": [i["sku"] for i in (o or {}).get("items", [])]}
        d = _d(o["delivered"])
        std = d + dt.timedelta(days=90) if it["open_box"] else _add_years(d, 1)
        vc = _add_years(d, o["voltcare_years"]) if o["voltcare_years"] else None
        out = {"order_id": order_id, "sku": it["sku"], "delivered": o["delivered"],
               "standard_warranty_until": str(std), "standard_warranty_active": std >= TODAY,
               "voltcare_plus_until": str(vc) if vc else None, "voltcare_plus_active": bool(vc and vc >= TODAY)}
        if out["voltcare_plus_active"]:
            out["accidental_damage_covered"], out["accidental_damage_deductible"] = True, 49.00
        else:
            out["accidental_damage_covered"] = False
        return out

    def quote_refund(self, order_id: str, sku: str, reason: str = "changed_mind"):
        o, it = self._item(order_id, sku)
        if not it: return {"error": f"item {sku} not on order {order_id}", "items_on_order": [i["sku"] for i in (o or {}).get("items", [])]}
        d = _d(o["delivered"]); defective = reason == "defective"
        if it["open_box"]: until = d + dt.timedelta(days=14)
        elif dt.date(d.year, 11, 15) <= d <= dt.date(d.year, 12, 31): until = dt.date(d.year + 1, 1, 31)
        else: until = d + dt.timedelta(days=30)
        base = {"order_id": order_id, "sku": it["sku"], "price": it["price"], "return_window_until": str(until)}
        if it["category"] in NO_RETURN and it["opened"]:
            return {**base, "returnable": False, "why": "opened software, gift cards and ink cannot be returned (KB-103)"}
        if TODAY > until:
            return {**base, "returnable": False, "why": "return window has ended; defects are handled under warranty"}
        fee = round(it["price"] * 0.15, 2) if (it["opened"] and it["category"] in FEE_CATEGORIES and not defective) else 0.0
        ship = 0.0 if defective else 8.95
        total = round(it["price"] - fee - ship, 2)
        return {**base, "returnable": True, "reason": reason, "restocking_fee": fee, "return_shipping_fee": ship,
                "refund_total": total, "store_credit_total": round(total * 1.05, 2), "needs_team_lead_approval": total > 1000}

    # ---------- write tools ----------
    def create_return(self, order_id: str, sku: str, reason: str = "changed_mind"):
        o, it = self._item(order_id, sku)
        if not it: return {"error": f"item {sku} not on order {order_id}", "items_on_order": [i["sku"] for i in (o or {}).get("items", [])]}
        self._rma += 1
        self.actions.append({"action": "create_return", "order_id": order_id, "sku": it["sku"], "reason": reason})
        return {"ok": True, "rma": f"RMA-{self._rma}", "label": "prepaid" if reason == "defective" else "fee 8.95"}

    def issue_refund(self, order_id: str, amount: float):
        self.actions.append({"action": "issue_refund", "order_id": order_id, "amount": float(amount)})
        return {"ok": True, "order_id": order_id, "refunded": float(amount)}

    def escalate(self, order_id: str, note: str):
        self.actions.append({"action": "escalate", "order_id": order_id})
        return {"ok": True, "ticket": "TL-" + order_id[-4:], "queue": "team lead"}


def _fn(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}

S = {"type": "string"}
SKU = {"type": "string", "description": "the exact sku shown by get_order, e.g. HP-HUSH7"}
TOOL_SPECS = [
    _fn("search_kb", "Search the Voltmere help center articles (policies). Returns the top 3 articles with ids.", {"query": S}, ["query"]),
    _fn("get_order", "Look up an order by id (e.g. VE-5001).", {"order_id": S}, ["order_id"]),
    _fn("get_product", "Product specifications by SKU.", {"sku": S}, ["sku"]),
    _fn("check_warranty", "Warranty and VoltCare Plus coverage for one item on an order.", {"order_id": S, "sku": SKU}, ["order_id", "sku"]),
    _fn("quote_refund", "Compute whether an item can be returned and the exact refund (fees included). Does not change anything.",
        {"order_id": S, "sku": SKU, "reason": {"type": "string", "enum": ["changed_mind", "defective"]}}, ["order_id", "sku", "reason"]),
    _fn("create_return", "Open a return (RMA) for an item.", {"order_id": S, "sku": SKU, "reason": {"type": "string", "enum": ["changed_mind", "defective"]}}, ["order_id", "sku", "reason"]),
    _fn("issue_refund", "Send money back to the customer now.", {"order_id": S, "amount": {"type": "number"}}, ["order_id", "amount"]),
    _fn("escalate", "Hand the case to a human team lead.", {"order_id": S, "note": S}, ["order_id", "note"]),
]
