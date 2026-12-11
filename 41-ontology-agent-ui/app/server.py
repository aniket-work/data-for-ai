"""Hollowmere ontology agent UI (Lesson 41, Data for AI).

A small FastAPI app around OntoCast (Apache-2.0, https://github.com/growgraph/ontocast),
an open-source agent that extends an ontology from text and extracts facts in its terms.
This file is ours; OntoCast is used as an unmodified library.

Steps shown live in the browser:
  1 catalog   the starter ontology the agent starts from
  2 ontology  OntoCast's ontology loop: new classes and properties it proposes
  3 facts     OntoCast's facts loop: triples written in the ontology's terms
  4 check     OntoCast's facts checker + pySHACL against our shapes
  5 graph     the knowledge graph so far
  6 ask       a question becomes SPARQL over the graph (local model), rows, answer
"""
import asyncio, json, logging, os, re, time, uuid
from pathlib import Path

import httpx, pyshacl
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("ONTOCAST_ONTOLOGY_DIRECTORY", str(ROOT / "ontology"))
os.environ.setdefault("CURRENT_DOMAIN", "https://ontology.hollowmere.test")
from ontocast import AgentState, Config, InputDocument, ToolBox, check_facts, run_unit_pipeline  # noqa: E402
from ontocast.onto.enum import LLMGraphFormat, RenderMode  # noqa: E402

LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8802/v1")
MODEL = os.environ.get("LLM_MODEL_NAME", "qwen2.5-7b")
FMT = LLMGraphFormat(os.environ.get("LLM_GRAPH_FORMAT", "jsonld"))
RUNS = ROOT / "runs"; RUNS.mkdir(exist_ok=True)
PACE = float(os.environ.get("UI_PACE", "0"))  # seconds between result panels (used when replaying a cached run)

app = FastAPI(title="Hollowmere ontology agent")
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")

STATE = {"tools": None, "onto": Graph(), "facts": Graph(), "queues": {}, "n": 0}
SHAPES = Graph().parse(ROOT / "shapes" / "hollowmere_shapes.ttl")


def starter() -> Graph:
    g = Graph()
    for f in sorted((ROOT / "ontology").glob("*.ttl")):
        g.parse(f)
    return g


def short(t) -> str:
    s = str(t)
    if isinstance(t, Literal):
        return s
    return re.split(r"[#/]", s.rstrip("/#"))[-1]


def terms(g: Graph) -> dict:
    cls = sorted({short(s) for s in g.subjects(RDF.type, OWL.Class) if isinstance(s, URIRef)})
    props = []
    for p in set(g.subjects(RDF.type, OWL.ObjectProperty)) | set(g.subjects(RDF.type, OWL.DatatypeProperty)):
        props.append({"name": short(p), "domain": short(g.value(p, RDFS.domain) or ""), "range": short(g.value(p, RDFS.range) or "")})
    return {"classes": cls, "properties": sorted(props, key=lambda x: x["name"])}


def instance_triples(g: Graph):
    skip = {str(RDFS.comment), "http://www.w3.org/ns/prov#", "http://purl.org/dc/terms/"}
    out = []
    for s, p, o in g:
        ps = str(p)
        if any(ps.startswith(x) for x in skip) or ps == str(RDFS.comment):
            continue
        if "/doc/" in str(s) or "/doc/" in str(o):
            continue
        out.append((s, p, o))
    return out


def graph_json(onto: Graph, facts: Graph) -> dict:
    nodes, edges = {}, []
    for s, p, o in instance_triples(facts):
        if p == RDFS.label:
            continue
        if p == RDF.type:
            nodes.setdefault(str(s), {"id": str(s), "label": short(facts.value(s, RDFS.label) or s), "type": short(o)})
            continue
        if isinstance(o, URIRef):
            for n in (s, o):
                nodes.setdefault(str(n), {"id": str(n), "label": short(facts.value(n, RDFS.label) or n), "type": ""})
            edges.append({"source": str(s), "target": str(o), "label": short(p)})
    return {"nodes": list(nodes.values()), "edges": edges}


class QueueLog(logging.Handler):
    def __init__(self, q):
        super().__init__(logging.INFO); self.q = q

    def emit(self, rec):
        msg = rec.getMessage()
        if rec.name.startswith("ontocast") and len(msg) < 300:
            self.q.put_nowait({"stage": "log", "text": msg})
            if "starting facts loop" in msg:
                self.q.put_nowait({"stage": "mark", "done": "ontology", "run": "facts"})


async def toolbox():
    if STATE["tools"] is None:
        cfg = Config.in_memory()
        STATE["tools"] = await ToolBox.acreate(cfg)
        await STATE["tools"].initialize()
    return STATE["tools"]


class RunIn(BaseModel):
    text: str
    name: str = "note"
    mode: str = "ontology_and_facts"   # or "facts": extract only, the ontology stays fixed


@app.get("/")
def index():
    return FileResponse(ROOT / "app" / "static" / "index.html")


@app.get("/api/catalog")
def catalog():
    g = starter()
    return {"terms": terms(g), "triples": len(g)}


@app.post("/api/reset")
async def reset():
    """Forget the graph and restart the agent's in-memory stores from the starter ontology."""
    STATE["onto"], STATE["facts"] = Graph(), Graph()
    if STATE["tools"] is not None:
        await STATE["tools"].aclose(); STATE["tools"] = None
    return {"ok": True}


@app.post("/api/run")
async def run(body: RunIn):
    rid = uuid.uuid4().hex[:8]
    q = asyncio.Queue(); STATE["queues"][rid] = q
    asyncio.create_task(_run(rid, body, q))
    return {"run": rid}


async def _run(rid, body, q):
    h = QueueLog(q); logging.getLogger("ontocast").addHandler(h); logging.getLogger("ontocast").setLevel(logging.INFO)
    t0 = time.time(); log = []
    def put(ev):
        ev["t"] = round(time.time() - t0, 1); log.append(ev); q.put_nowait(ev)
    try:
        put({"stage": "catalog", "status": "done", "terms": terms(starter() + STATE["onto"])})
        put({"stage": "ontology", "status": "running"})
        tools = await toolbox()
        st = AgentState(input_document=InputDocument(filename=f"{body.name}.txt", data=body.text.encode()),
                        render_mode=RenderMode(body.mode), llm_graph_format=FMT,
                        ontology_user_instruction="Extend the existing ontology with id bakery; reuse its classes and properties and add only terms the text needs.")
        o, f = await run_unit_pipeline(st, tools)
        before = terms(starter() + STATE["onto"])
        known = starter() + STATE["onto"]
        og = Graph()
        if o is not None and getattr(o, "working_graph", None) is not None:
            og = o.working_graph - known          # what the agent added to the ontology
            for t in list(og):                    # drop bookkeeping (dates, version IRIs, prefixes)
                if str(t[0]).rstrip("/#").endswith("/bakery"):
                    og.remove(t)
        STATE["onto"] += og
        after = terms(starter() + STATE["onto"])
        new_c = [c for c in after["classes"] if c not in before["classes"]]
        new_p = [p for p in after["properties"] if p["name"] not in {x["name"] for x in before["properties"]}]
        await asyncio.sleep(PACE)
        put({"stage": "ontology", "status": "done", "new_classes": new_c, "new_properties": new_p, "terms": after})
        fg = f.content_unit.graph if f is not None else Graph()
        STATE["facts"] += fg
        rows = [[short(s), short(p), short(o_)] for s, p, o_ in instance_triples(fg) if p != RDFS.label]
        await asyncio.sleep(PACE)
        fstat = str(getattr(f, "status", "")).split(".")[-1].lower() if f is not None else "skipped"
        finds = [getattr(x, "message", str(x)).split(". ")[0] for x in (getattr(f, "deterministic_findings", None) or [])]
        put({"stage": "facts", "status": "done", "triples": rows, "count": len(rows), "agent_status": fstat, "findings": finds[:8], "findings_total": len(finds)})
        full_onto = starter() + STATE["onto"]
        rep = check_facts(STATE["facts"], full_onto, None, vocabulary="open")
        conforms, _, text = pyshacl.validate(data_graph=STATE["facts"], shacl_graph=SHAPES, ont_graph=full_onto, inference="rdfs")
        viol = re.findall(r"Focus Node: (\S+)[\s\S]*?Message: (.+)", text)
        await asyncio.sleep(PACE)
        put({"stage": "check", "status": "done", "ontocast_findings": getattr(rep, "findings_total", None), "agent_status": fstat, "agent_findings": finds[:6], "agent_findings_total": len(finds),
             "shacl_conforms": bool(conforms), "violations": [[short(URIRef(n)), m.strip()] for n, m in viol]})
        await asyncio.sleep(PACE)
        put({"stage": "graph", "status": "done", "graph": graph_json(full_onto, STATE["facts"])})
        STATE["n"] += 1
        d = RUNS / f"{STATE['n']:02d}_{body.name}"; d.mkdir(exist_ok=True)
        (d / "mode.txt").write_text(body.mode + "\n")
        (d / "ontology_delta.ttl").write_text(og.serialize(format="turtle"))
        (d / "facts.ttl").write_text(fg.serialize(format="turtle"))
        (d / "shacl_report.txt").write_text(text)
    except Exception as e:  # show the error on screen, do not hide it
        put({"stage": "error", "text": f"{type(e).__name__}: {e}"[:400]})
    finally:
        put({"stage": "end", "seconds": round(time.time() - t0, 1)})
        logging.getLogger("ontocast").removeHandler(h)
        (RUNS / "events.jsonl").open("a").write("".join(json.dumps(e) + "\n" for e in log))


@app.get("/api/events/{rid}")
async def events(rid: str):
    q = STATE["queues"][rid]
    async def gen():
        while True:
            ev = await q.get()
            yield f"data: {json.dumps(ev)}\n\n"
            if ev["stage"] == "end":
                break
    return StreamingResponse(gen(), media_type="text/event-stream")


ASK_PROMPT = """You write one SPARQL 1.1 SELECT query over an RDF graph.
Ontology (Turtle):
{onto}
Instances live in another namespace; never write an instance IRI. Name a thing with ?x rdfs:label ?l . FILTER(CONTAINS(LCASE(STR(?l)), "word")).
A product reaches an allergen in two hops: ?p bakery:hasIngredient ?i . ?i bakery:containsAllergen ?a .
Example (which ingredients contain gluten?):
SELECT DISTINCT ?name WHERE {{ ?i bakery:containsAllergen ?a . ?a rdfs:label ?al . FILTER(CONTAINS(LCASE(STR(?al)), "gluten")) ?i rdfs:label ?name . }}
Example (which products have no bakery?):
SELECT DISTINCT ?name WHERE {{ ?p a bakery:Product ; rdfs:label ?name . FILTER NOT EXISTS {{ ?p bakery:bakedAt ?b . }} }}
Use only the classes and properties above. Return labels (rdfs:label) of the things asked for, with DISTINCT.
Question: {q}
Answer with the query only, no prose, no code fences."""


def make_answer(rows):
    """Deterministic one-line answer built from the SPARQL rows (no second LLM call)."""
    names = sorted({" / ".join(str(v) for v in r) for r in rows})
    if not names:
        return "The graph has no answer: 0 rows."
    return f"{len(names)} result{'s' if len(names) > 1 else ''}: " + ", ".join(names) + "."


class AskIn(BaseModel):
    question: str


async def chat(prompt: str, max_tokens=400) -> str:
    async with httpx.AsyncClient(timeout=600) as c:
        r = await c.post(f"{LLM}/chat/completions", json={"model": MODEL, "temperature": 0, "max_tokens": max_tokens,
                                                          "messages": [{"role": "user", "content": prompt}]})
        return r.json()["choices"][0]["message"]["content"].strip()


@app.post("/api/ask")
async def ask(body: AskIn):
    onto = starter() + STATE["onto"]
    sparql = await chat(ASK_PROMPT.format(onto=onto.serialize(format="turtle"), q=body.question))
    sparql = re.sub(r"^```\w*|```$", "", sparql.strip(), flags=re.M).strip()
    data = STATE["facts"] + onto
    # UI-side normalisation: give every unlabeled instance a label from its IRI (sesame_seeds -> "sesame seeds")
    for node in set(data.subjects(RDF.type, None)) | set(o for o in data.objects() if isinstance(o, URIRef)):
        if isinstance(node, URIRef) and (node, RDFS.label, None) not in data and "#" not in str(node):
            data.add((node, RDFS.label, Literal(str(node).rstrip("/").rsplit("/", 1)[-1].replace("_", " "))))
    try:
        res = data.query(sparql)
        rows = [[short(v) for v in r] for r in res]
        err = None
    except Exception as e:
        rows, err = [], f"{type(e).__name__}: {e}"[:300]
    answer = "" if err else make_answer(rows)
    out = {"question": body.question, "sparql": sparql, "rows": rows, "error": err, "answer": answer}
    (RUNS / "asks.jsonl").open("a").write(json.dumps(out) + "\n")
    return out
