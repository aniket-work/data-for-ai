"""Local side-by-side demo: Raw Text-to-SQL vs a Semantic-Layer agent.

    python app/server.py      # then open http://127.0.0.1:8727
"""
import json
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.agents import ask_raw, ask_semantic  # noqa: E402
from agent.semantic_layer import LAYER  # noqa: E402
from checks.compare import QUESTIONS, compare, verified  # noqa: E402

TRUTH = verified()
STATIC = Path(__file__).parent / "static"


def tables_of(r):
    if r.get("parts"):
        return [p["result"] for p in r["parts"]]
    return [r["result"]] if r.get("result") else []


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(STATIC), **k)

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/meta":
            return self._json({"questions": QUESTIONS, "verified": TRUTH, "owner": LAYER["owner"],
                               "certified": LAYER["certified"], "version": LAYER["version"],
                               "metrics": {k: v["label"] for k, v in LAYER["metrics"].items()}})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/ask":
            return self._json({"error": "not found"}, 404)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        q, agent, qid = body.get("question", ""), body.get("agent", "semantic"), body.get("qid")
        r = ask_raw(q) if agent == "raw" else ask_semantic(q)
        if r.get("refused"):
            r["check"] = {"status": "refused", "text": "Refused: not a governed metric"}
        elif r.get("error"):
            r["check"] = {"status": "error", "text": f"Query failed after {r.get('attempts', 1)} attempts"}
        elif qid in TRUTH:
            r["check"] = compare(qid, tables_of(r), TRUTH[qid])
        return self._json(r)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8727
    print(f"Halcyon Cloud Text-to-SQL demo on http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
