"""Pytest wiring: load the test cases and the recorded runs for one agent variant, and save every outcome
to reports/<variant>.json so the regression gate can compare it with the golden baseline.
  pytest tests/ --variant v1            (replays recorded runs: fast and repeatable)
  pytest tests/ --variant v2 -m "not judge"   (deterministic only, no model calls)"""
import json, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
RESULTS = {}


def pytest_addoption(parser):
    parser.addoption("--variant", default="v1"); parser.addoption("--runs", default=None)


def load_cases():
    return [json.loads(l) for l in (ROOT / "dataset" / "suite.jsonl").read_text().splitlines() if l.strip()]


@pytest.fixture(scope="session")
def runs(pytestconfig):
    v = pytestconfig.getoption("variant")
    p = ROOT / (pytestconfig.getoption("runs") or f"runs/{v}.jsonl")
    if not p.exists(): pytest.exit(f"no recorded runs at {p}: run scripts/run_suite.py --variant {v} first", 2)
    return {r["case_id"]: r for r in map(json.loads, p.read_text().splitlines()) if r.get("rep", 0) == 0}


def pytest_configure(config):
    config.addinivalue_line("markers", "judge: uses the LLM judge (slower, costs tokens)")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    rep = (yield).get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.skipped):
        cs = getattr(item, "callspec", None)
        if cs and "case" in cs.params:
            check = item.originalname.replace("test_", "")
            RESULTS.setdefault(cs.params["case"]["id"], {})[check] = rep.outcome


def pytest_sessionfinish(session):
    v = session.config.getoption("variant"); (ROOT / "reports").mkdir(exist_ok=True)
    if RESULTS: (ROOT / "reports" / f"{v}.json").write_text(json.dumps(RESULTS, indent=1, sort_keys=True))
