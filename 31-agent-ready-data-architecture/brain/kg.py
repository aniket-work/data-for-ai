"""The knowledge graph (Brain zone): connects OKF context, Ossie semantics, documents, approved facts and live entities.

It is a map of meaning and relationships, not a copy of the data: entity rows resolve through vkg_mapping.yaml.
"""
import os, json
import duckdb, httpx, networkx as nx, yaml
from common import ROOT, DATA, FINANCE_DB, OMS_URL
from brain import okf, ossie_engine

MAPPING = yaml.safe_load(open(os.path.join(ROOT, "brain", "vkg_mapping.yaml")))
FACTS = os.path.join(DATA, "facts.json")

def approved_facts():
    return json.load(open(FACTS)) if os.path.exists(FACTS) else []

_NAMES = {}
def _customer_name(cid):
    if cid not in _NAMES:
        try: _NAMES[cid] = (resolve_customer(cid) or {}).get("name", cid)
        except Exception: return cid
    return _NAMES[cid]

def build():
    g = nx.DiGraph()
    g.add_node("org:quillfield", kind="Organization", label="Quillfield Medical Supply")
    for c in okf.concepts():
        n = "okf:" + c["id"]; g.add_node(n, kind=c["type"], label=c["title"], trust=c["trust"], status=c["status"])
        if c["owner"]:
            g.add_node(c["owner"], kind="Team", label=c["owner"].split(":", 1)[1]); g.add_edge(n, c["owner"], rel="owned_by")
        cust = c["frontmatter"].get("x-quillfield-customer")
        if cust:
            g.add_node(f"customer:{cust}", kind="Customer", label=_customer_name(cust)); g.add_edge(n, f"customer:{cust}", rel="about")
        if c["semantic_definition"]:
            m = "ossie:" + c["semantic_definition"].rsplit("/", 1)[1]; g.add_node(m, kind="Ossie metric", label=m[6:]); g.add_edge(n, m, rel="defined_by")
    ds_card = {"invoices": "okf:datasets/finance-invoices", "orders": "okf:datasets/oms-orders", "customers": "okf:datasets/oms-customers"}
    for name, m in ossie_engine.METRICS.items():
        c = ossie_engine.compile_metric(name); g.add_node("ossie:" + name, kind="Ossie metric", label=name)
        g.add_edge("ossie:" + name, ds_card[c["dataset"]], rel="computed_from")
    g.add_edge("okf:metrics/net-revenue", "okf:documents/revenue-recognition-policy", rel="governed_by")
    for cls, spec in MAPPING["classes"].items():
        g.add_node("class:" + cls, kind="Class", label=cls, source=spec["source"]); g.add_edge("class:" + cls, "okf:" + spec["knowledge_card"], rel="described_by")
    for f in approved_facts():
        n = "fact:" + f["id"]; g.add_node(n, kind="Approved fact", label=f"{f['predicate']}: {f['object']}")
        g.add_edge(n, f["entity"], rel="about"); g.add_edge(n, "okf:documents/" + f["document"], rel="extracted_from")
        for metric in ossie_engine.METRICS:   # a contract term that names a certified metric is linked to its formal definition
            if metric.replace("_", " ") in f["evidence"].lower(): g.add_edge(n, "ossie:" + metric, rel="measured_by")
    return g

def resolve_customer(name_or_id):
    """Live lookup through the order system API (the Customer class mapping)."""
    rows = httpx.get(f"{OMS_URL}/customers", timeout=10).json()
    key = name_or_id.strip().lower()
    for r in rows:
        if r["customer_id"].lower() == key or r["name"].lower() == key or key in r["name"].lower(): return r
    return None

def context(entity):
    """Graph-based retrieval: walk the neighborhood of an entity and resolve virtual classes against live sources."""
    cust = resolve_customer(entity)
    if not cust: return {"error": f"no Customer matches '{entity}'"}
    g = build(); node = f"customer:{cust['customer_id']}"
    if node not in g: g.add_node(node, kind="Customer", label=cust["customer_id"])
    docs, facts = [], []
    for u, _, d in g.in_edges(node, data=True):
        nd = g.nodes[u]
        if nd["kind"] == "Approved fact":
            f = next(x for x in approved_facts() if "fact:" + x["id"] == u)
            metrics = [v[6:] for _, v, e in g.out_edges(u, data=True) if e["rel"] == "measured_by"]
            facts.append({"id": f["id"], "term": f["predicate"], "value": f["object"], "evidence": f["evidence"], "source": f["document"],
                          "approved_by": f["approved_by"], "measured_by_metric": metrics[0] if metrics else None,
                          **({"apply_with": {"metric": metrics[0], "customer_id": cust["customer_id"]}} if metrics else {})})
        elif u.startswith("okf:documents/"):
            docs.append(dict(card=u[4:], title=nd["label"], status=nd["status"], trust=nd["trust"]))
    orders = httpx.get(f"{OMS_URL}/orders", params={"customer_id": cust["customer_id"], "status": "booked,shipped"}, timeout=10).json()
    con = duckdb.connect(FINANCE_DB, read_only=True)
    inv = con.execute(MAPPING["classes"]["Invoice"]["query"], [cust["customer_id"]]).fetchone()[0]; con.close()
    return {"entity": {"class": "Customer", "customer_id": cust["customer_id"], "name": cust["name"], "region": cust["region"], "segment": cust["segment"]},
            "resolved_live": {"open_orders (order-management API)": len(orders), "posted_invoices (finance ledger)": inv},
            "documents": docs, "approved_facts": facts,
            "note": "Only human-approved facts are returned. Candidate extractions are never served to agents."}

def graph_json():
    g = build()
    return {"nodes": [dict(id=n, **d) for n, d in g.nodes(data=True)], "edges": [dict(source=u, target=v, rel=d["rel"]) for u, v, d in g.edges(data=True)]}
