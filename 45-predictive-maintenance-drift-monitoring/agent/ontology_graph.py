"""Turns the ontology YAML (concepts, mappings, relationships) plus the DuckDB rows into a real RDF/OWL graph that SPARQL (rdflib) can query.
Run it to export ontology/tarnwick.ttl (OWL schema + instances) and ontology/tarnwick.jsonld (schema)."""
import pathlib, yaml, duckdb
from rdflib import Graph, Namespace, Literal, RDF, RDFS, OWL, URIRef, XSD

ROOT = pathlib.Path(__file__).resolve().parent.parent
YAML = ROOT / "ontology" / "tarnwick.auto_ontology.yaml"
DB = ROOT / "data" / "tarnwick.duckdb"

class OntologyGraph:
    def __init__(self, yaml_path=YAML, db_path=DB, load_instances=True):
        self.doc = yaml.safe_load(pathlib.Path(yaml_path).read_text())
        self.EX = Namespace(self.doc["base_iri"]); self.ID = Namespace(self.doc["instance_iri"])
        self.concepts = {c["id"]: c for c in self.doc["concepts"]}
        self.rels = {r["name"]: r for r in self.doc["relationships"]}
        self.g = Graph(); self.g.bind("ex", self.EX); self.g.bind("id", self.ID); self.g.bind("owl", OWL); self.g.bind("rdfs", RDFS)
        self._schema()
        self.n_instances = 0
        if load_instances: self._instances(db_path)
    # ---------- schema (OWL classes and object properties)
    def _schema(self):
        EX, g = self.EX, self.g
        g.add((URIRef(self.doc["base_iri"].rstrip("#")), RDF.type, OWL.Ontology))
        for cid, c in self.concepts.items():
            g.add((EX[cid], RDF.type, OWL.Class)); g.add((EX[cid], RDFS.label, Literal(cid))); g.add((EX[cid], RDFS.comment, Literal(c["description"])))
            if c.get("subclass_of"): g.add((EX[cid], RDFS.subClassOf, EX[c["subclass_of"]]))
            for s in c.get("synonyms", []): g.add((EX[cid], EX.synonym, Literal(s)))
            cert = c.get("certification", self.doc["certification_default"])
            g.add((EX[cid], EX.certificationStatus, Literal(cert["status"])))
        for name, r in self.rels.items():
            g.add((EX[name], RDF.type, OWL.ObjectProperty)); g.add((EX[name], RDFS.domain, EX[r["from"]])); g.add((EX[name], RDFS.range, EX[r["to"]]))
            g.add((EX[name], RDFS.comment, Literal(r.get("description", name))))
        for m in self.doc["metrics"]:
            node = EX["metric_" + m["ossie_metric"]]
            g.add((node, RDF.type, EX.OssieMetric)); g.add((node, RDFS.label, Literal(m["ossie_metric"]))); g.add((EX[m["attached_to"]], EX.hasMetric, node))
        for fm in self.doc["failure_modes"]:
            n = self.ID["mode_" + fm["id"]]
            g.add((n, RDF.type, EX.FailureMode)); g.add((n, RDFS.label, Literal(fm["label"]))); g.add((n, EX.componentRole, Literal(fm["component_role"]))); g.add((n, EX.hint, Literal(fm["hint"])))
            for s in fm["first_signs"]: g.add((n, EX.firstSign, Literal(s)))
            for s in fm["later_signs"]: g.add((n, EX.laterSign, Literal(s)))
            for s in fm["not_expected"]: g.add((n, EX.notExpected, Literal(s)))
        for p in ("synonym", "certificationStatus", "hint", "firstSign", "laterSign", "notExpected", "componentRole"): g.add((EX[p], RDF.type, OWL.DatatypeProperty))
    # ---------- instances, materialized through the Mapping element
    def iri(self, cid, key):
        return self.ID[("mode_" if cid == "FailureMode" else cid.lower() + "_") + str(key)]
    def _instances(self, db_path):
        EX, g = self.EX, self.g
        con = duckdb.connect(str(db_path), read_only=True)
        for cid, c in self.concepts.items():
            mp = c.get("mapping")
            if not mp or c.get("virtual"): continue
            attrs = mp.get("attributes", {}); sub = mp.get("subclass_by")
            cols = [mp["key"], mp.get("label", mp["key"])] + list(attrs) + ([sub["column"]] if sub else [])
            for row in con.execute(f"SELECT {', '.join(cols)} FROM {mp['table']}").fetchall():
                d = dict(zip(cols, row)); n = self.iri(cid, d[mp["key"]])
                g.add((n, RDF.type, EX[cid])); g.add((n, RDFS.label, Literal(str(d[mp.get("label", mp["key"])]))))
                if sub: g.add((n, RDF.type, EX[sub["values"][d[sub["column"]]]]))
                for col, prop in attrs.items():
                    v = d[col]
                    if v is not None: g.add((n, EX[prop], Literal(v)))
                self.n_instances += 1
        for name, r in self.rels.items():
            via = r.get("via")
            if not via: continue
            for s, o in con.execute(f"SELECT {via['subject_key']}, {via['object_key']} FROM {via['table']} WHERE {via['subject_key']} IS NOT NULL AND {via['object_key']} IS NOT NULL").fetchall():
                g.add((self.iri(r["from"], s), EX[name], self.iri(r["to"], o)))
        for fm in self.doc["failure_modes"]:     # indicatedBy: failure mode -> sensor classes
            for s in fm["first_signs"] + fm["later_signs"]:
                g.add((self.ID["mode_" + fm["id"]], EX.indicatedBy, EX[s.capitalize() + "Sensor"]))
        con.close()
    # ---------- API used by the agent
    def sparql(self, q):
        res = self.g.query("PREFIX ex: <%s> PREFIX id: <%s> PREFIX rdfs: <%s> " % (self.EX, self.ID, RDFS) + q)
        return [{str(v): (str(row[v]).replace(self.doc["instance_iri"], "").replace(self.doc["base_iri"], "ex:") if row[v] is not None else None) for v in res.vars} for row in res]
    def concept(self, name):
        c = self.concepts[name]
        cert = c.get("certification", self.doc["certification_default"])
        mets = [m["ossie_metric"] for m in self.doc["metrics"] if m["attached_to"] == name]
        return dict(concept=name, description=c["description"], synonyms=c.get("synonyms", []), table=(c.get("mapping") or {}).get("table"), certified=cert["status"], metrics=mets)
    def relation_path(self, a, b):
        """shortest chain of relationship names between two concepts (SPARQL over the schema triples, BFS)."""
        rows = self.sparql("SELECT ?p ?d ?r WHERE { ?p a owl:ObjectProperty ; rdfs:domain ?d ; rdfs:range ?r }")
        edges = [(x["d"].replace("ex:", ""), x["p"].replace("ex:", ""), x["r"].replace("ex:", "")) for x in rows]
        from collections import deque
        q = deque([(a, [])]); seen = {a}
        while q:
            n, path = q.popleft()
            if n == b: return path
            for d, p, r in edges:
                for s, t, fwd in ((d, r, True), (r, d, False)):
                    if s == n and t not in seen: seen.add(t); q.append((t, path + [(d, p, r)]))
        return None
    def export(self):
        self.g.serialize(ROOT / "ontology" / "tarnwick.ttl", format="turtle")
        schema = Graph(); [schema.bind(k, v) for k, v in self.g.namespaces()]
        for t in self.g:
            if str(t[0]).startswith(self.doc["instance_iri"] + ("mode_")) or str(t[0]).startswith(self.doc["base_iri"]) or str(t[0]) == self.doc["base_iri"].rstrip("#"): schema.add(t)
        schema.serialize(ROOT / "ontology" / "tarnwick.jsonld", format="json-ld", indent=1)

if __name__ == "__main__":
    og = OntologyGraph(); og.export()
    print("triples:", len(og.g), "instances:", og.n_instances, "-> ontology/tarnwick.ttl, ontology/tarnwick.jsonld")
