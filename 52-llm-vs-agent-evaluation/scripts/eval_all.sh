#!/usr/bin/env bash
# Every evaluation, one after the other, on the same recorded run (used for the lesson numbers).
cd "$(dirname "$0")/.."
PY=.runtime/venv/bin/python
[ -f checks/agent_checks.jsonl ] || $PY scripts/agent_checks.py > checks/agent_checks.txt; echo CHECKS_DONE
[ -f checks/rag_deepeval_cost.json ] || $PY scripts/rag_metrics.py deepeval; echo DE_RAG_DONE
[ -f checks/agent_deepeval_cost.json ] || $PY scripts/agent_metrics_deepeval.py; echo DE_AGENT_DONE
[ -f checks/braintrust_cost.json ] || $PY scripts/braintrust_eval.py; echo BT_DONE2
[ -f checks/rag_ragas_cost.json ] || $PY scripts/rag_metrics.py ragas; echo RAGAS_DONE
$PY scripts/rag_metrics.py deepeval --repeat 3 --temperature 0.7 --only T03 T04 T12 T17 && echo VARIANCE_DONE
echo ALL_EVALS_DONE
