"""Loads the three layers: Apache Ossie semantic model, Apache Ossie ontology (+ mapping), and the OKF bundle."""
import pathlib, re, yaml
from collections import deque

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"; OKF = ROOT / "okf"

class SemanticModel:
    def __init__(self, path=MODELS / "larkhaven_profitability.semantic_model.yaml"):
        self.doc = yaml.safe_load(path.read_text())
        self.name = self.doc["name"]
        self.datasets = {d["name"]: d for d in self.doc["datasets"]}
        self.ds_metrics = {}  # metric -> (dataset, sql)
        for d in self.doc["datasets"]:
            for m in d.get("metrics", []):
                self.ds_metrics[m["name"]] = (d["name"], m["expression"]["sql"])
        self.model_metrics = {m["name"]: m for m in self.doc.get("metrics", [])}
    def table(self, ds):
        return self.datasets[ds]["source"].split(".")[-1]
    def describe(self):
        mm = {k: v["expression"]["sql"] for k, v in self.model_metrics.items()}
        dm = {k: f"{d}: {s}" for k, (d, s) in self.ds_metrics.items()}
        return {"model": self.name, "model_metrics": mm, "dataset_metrics": dm}

class Ontology:
    def __init__(self, path=MODELS / "larkhaven.ontology.yaml", mapping=MODELS / "larkhaven.mapping.yaml"):
        self.doc = yaml.safe_load(path.read_text())
        self.concepts = {c["concept"]: c for c in self.doc["ontology"] if c.get("type") == "EntityType"}
        self.edges = []  # (from, rel, to, verbalization)
        for c, d in self.concepts.items():
            for r in d.get("relationships", []):
                to = r["roles"][0]["concept"]
                if to in self.concepts:
                    self.edges.append((c, r["name"], to, r["verbalizes"][0]))
        self.mapping = yaml.safe_load(mapping.read_text())
        self.maps = {}
        for cm in self.mapping["concept_mappings"]:
            ex = cm["object_mappings"][0]["referent_mappings"][0]["expression"]
            self.maps[cm["concept"]] = ex
    def path(self, a, b):
        adj = {}
        for f, r, t, v in self.edges:
            adj.setdefault(f, []).append((t, v)); adj.setdefault(t, []).append((f, v))
        q = deque([(a, [])]); seen = {a}
        while q:
            n, p = q.popleft()
            if n == b: return p
            for t, v in adj.get(n, []):
                if t not in seen: seen.add(t); q.append((t, p + [(n, t, v)]))
        return None
    def graph(self):
        return {"nodes": list(self.concepts), "edges": [dict(source=f, target=t, label=r) for f, r, t, _ in self.edges]}

FM = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)
class OKFBundle:
    def __init__(self, root=OKF):
        self.root = root; self.concepts = {}
        for p in sorted(root.rglob("*.md")):
            if p.name in ("index.md", "log.md"): continue
            m = FM.match(p.read_text())
            if not m: continue
            fm = yaml.safe_load(m.group(1))
            if fm.get("type"): self.concepts[str(p.relative_to(root))] = dict(fm, body=m.group(2).strip())
        idx = FM.match((root / "index.md").read_text())
        self.meta = yaml.safe_load(idx.group(1))
    def rules(self):
        return {c["x-larkhaven-rule"]["id"]: dict(c["x-larkhaven-rule"], title=c["title"], path=k)
                for k, c in self.concepts.items() if "x-larkhaven-rule" in c}
    def trust(self, path):
        c = self.concepts[path]; v = c.get("verified") or []
        return "human-reviewed" if any(str(e.get("by", "")).startswith("human:") for e in v) else "unverified"
    def guidance(self):
        return self.concepts["skills/answer-profitability-question.md"]["body"]
