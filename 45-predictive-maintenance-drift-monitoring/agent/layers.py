"""The three knowledge layers the monitoring agent works with, behind one small interface each:
  Ossie semantic model  -> OssieEngine (agent/ossie_engine.py)
  Domain ontology graph -> OntologyGraph (agent/ontology_graph.py, RDF + SPARQL)
  OKF bundle            -> OKFBundle (below: markdown files with YAML frontmatter, OKF v0.3)"""
import datetime as dt, hashlib, pathlib, re, yaml
from .ossie_engine import OssieEngine, ROOT
from .ontology_graph import OntologyGraph

OKF_ROOT = ROOT / "okf"
FM = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)

class OKFBundle:
    def __init__(self, root=OKF_ROOT, now=dt.datetime(2026, 11, 30, 23, 59, tzinfo=dt.timezone.utc)):
        self.root, self.now = root, now
        self.concepts = {}
        for p in sorted(root.rglob("*.md")):
            if p.name in ("index.md", "log.md"): continue
            m = FM.match(p.read_text())
            if not m: continue
            fm = yaml.safe_load(m.group(1))
            if fm.get("type"): self.concepts[str(p.relative_to(root))[:-3]] = dict(fm, body=m.group(2).strip())
        self.meta = yaml.safe_load(FM.match((root / "index.md").read_text()).group(1))
    def rules(self):
        return {c["x-tarnwick-rule"]["id"]: dict(c["x-tarnwick-rule"], title=c["title"], concept=k, description=c["description"]) for k, c in self.concepts.items() if "x-tarnwick-rule" in c}
    def read(self, cid): return self.concepts[cid]
    def trust(self, cid):
        v = self.concepts[cid].get("verified") or []
        return "human-reviewed" if any(str(e.get("by", "")).startswith("human:") for e in v) else "unverified"
    def stale(self, cid):
        s = self.concepts[cid].get("stale_after")
        return bool(s) and self.now >= dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    def model_link(self):
        """OKF semantic-model linkage (stage one): the concept pins the model by sha256. Report whether the pinned version is still the file on disk."""
        actual = hashlib.sha256((OKF_ROOT / "models" / "tarnwick_pdm.semantic_model.yaml").read_bytes()).hexdigest()
        linked = [(k, c["semantic_model_version"].replace("sha256:", "")) for k, c in self.concepts.items() if c.get("semantic_model_version")]
        return dict(linked=len(linked), current=sum(1 for _, h in linked if h == actual), sha=actual[:12])

class Layers:
    def __init__(self):
        self.ossie = OssieEngine(); self.onto = OntologyGraph(); self.okf = OKFBundle()
