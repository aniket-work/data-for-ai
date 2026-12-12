"""Stamps the sha256 of the semantic model into every OKF concept that links to it (OKF 'semantic model linkage', stage one)."""
import hashlib, pathlib, re
ROOT = pathlib.Path(__file__).resolve().parent.parent
OKF = ROOT / "okf"
def model_hash(): return hashlib.sha256((OKF / "models" / "tarnwick_pdm.semantic_model.yaml").read_bytes()).hexdigest()
if __name__ == "__main__":
    h = model_hash(); n = 0
    for p in OKF.rglob("*.md"):
        t = p.read_text(); t2 = re.sub(r"semantic_model_version: sha256:\S+", f"semantic_model_version: sha256:{h}", t)
        if t2 != t: p.write_text(t2); n += 1
    print("stamped", n, "concepts with sha256:" + h[:12])
