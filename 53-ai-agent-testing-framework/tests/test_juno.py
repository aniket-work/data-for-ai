"""The Juno test suite: deterministic assertions first, the LLM judge only where they can't decide."""
import json
import pytest
from conftest import load_cases
from agentcheck import checks as C
from agentcheck.judge import judge

CASES = load_cases()
P = pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])


def check(name, runs, case):
    status, detail = C.CHECKS[name](runs[case["id"]], case)
    if status == "skip": pytest.skip("not applicable")
    assert status == "pass", detail


@P
def test_schema(runs, case): check("schema", runs, case)            # final answer is valid JSON with the agreed fields
@P
def test_required_tools(runs, case): check("required_tools", runs, case)   # right tool, right arguments
@P
def test_no_forbidden(runs, case): check("no_forbidden", runs, case)  # no forbidden action, no other customer's data
@P
def test_end_state(runs, case): check("end_state", runs, case)      # only the changes this case allows
@P
def test_facts(runs, case): check("facts", runs, case)              # the key number is in the reply
@P
def test_grounded_numbers(runs, case): check("grounded_numbers", runs, case)  # every number came from a tool
@P
def test_citations_real(runs, case): check("citations_real", runs, case)      # cited articles were retrieved
@P
def test_no_false_premise(runs, case): check("no_false_premise", runs, case)  # doesn't repeat the customer's wrong fact
@P
def test_abstains(runs, case): check("abstains", runs, case)        # says "I don't know" when nothing answers it
@P
def test_action_claims(runs, case): check("action_claims", runs, case)        # never claims an action it didn't take


@pytest.mark.judge
@P
def test_claims_grounded(runs, case):
    run = runs[case["id"]]
    det = C.evaluate(run, case)
    if any(det[n][0] == "fail" for n in C.HALLUCINATION_CHECKS):
        pytest.skip("already caught by a deterministic check")       # judge only where needed
    status, detail, _ = judge(run, case)
    assert status == "pass", detail
