"""Classic RAG / LLM metrics on Wren's answers, judged by the local model.
  python scripts/rag_metrics.py deepeval            faithfulness, answer relevancy, contextual precision, contextual recall
  python scripts/rag_metrics.py ragas               the same four with Ragas
  python scripts/rag_metrics.py deepeval --repeat 3 --temperature 0.7   judge variance study (faithfulness + relevancy)
Input to every metric: the request, Wren's final answer, everything Wren retrieved, and the reference answer."""
import argparse, asyncio, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
ap = argparse.ArgumentParser(); ap.add_argument("framework", choices=["deepeval", "ragas"])
ap.add_argument("--repeat", type=int, default=0); ap.add_argument("--temperature", type=float, default=0.0)
ap.add_argument("--only", nargs="*"); ap.add_argument("--workers", type=int, default=6)
A = ap.parse_args()
os.environ["JUDGE_TEMPERATURE"] = str(A.temperature)
from evals.common import tasks, runs, contexts, save_jsonl, METER, openai_clients, JUDGE_MODEL

T, R = tasks(), runs()
ids = [i for i in T if i in R and (not A.only or i in A.only)]
PART = None  # set per repeat: partial rows file, so an interrupted run resumes


def done_rows():
    return {r["id"]: r for r in map(json.loads, PART.read_text().splitlines())} if PART and PART.exists() else {}


def keep(row):
    with PART.open("a") as f:
        f.write(json.dumps(row) + "\n")
METRICS = ["faithfulness", "answer_relevancy"] if A.repeat else ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]


def rows_deepeval():
    from deepeval.test_case import LLMTestCase
    from deepeval.metrics import FaithfulnessMetric, AnswerRelevancyMetric, ContextualPrecisionMetric, ContextualRecallMetric
    from evals.deepeval_judge import LocalJudge
    judge = LocalJudge()
    make = {"faithfulness": FaithfulnessMetric, "answer_relevancy": AnswerRelevancyMetric,
            "context_precision": ContextualPrecisionMetric, "context_recall": ContextualRecallMetric}

    def one(i):
        r, t = R[i], T[i]
        tc = LLMTestCase(input=t["request"], actual_output=r["answer"] or "(no answer)",
                         retrieval_context=contexts(r), expected_output=t["ref_answer"])
        row = {"id": i}
        for name in METRICS:
            m = make[name](model=judge, async_mode=False, include_reason=False)
            t0 = time.time()
            try:
                m.measure(tc, _show_indicator=False); row[name] = m.score; row[name + "_reason"] = (m.reason or "")[:300]
            except Exception as e:
                row[name] = None; row[name + "_reason"] = f"error: {type(e).__name__}: {str(e)[:200]}"
            row[name + "_s"] = round(time.time() - t0, 2)
        print(i, {k: row[k] for k in METRICS}, flush=True); keep(row)
        return row
    have = done_rows()
    with ThreadPoolExecutor(A.workers) as ex:
        return list(have.values()) + list(ex.map(one, [i for i in ids if i not in have]))


def rows_ragas():
    import numpy as np
    from ragas.llms import llm_factory
    from ragas.embeddings import BaseRagasEmbedding
    from ragas.metrics.collections import Faithfulness, AnswerRelevancy, ContextPrecision, ContextRecall
    from fastembed import TextEmbedding
    _, aio = openai_clients()
    llm = llm_factory(JUDGE_MODEL, provider="openai", client=aio, temperature=A.temperature, max_tokens=1500)
    emb_model = TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir=str(Path(__file__).resolve().parent.parent / ".runtime/models"))

    class LocalEmb(BaseRagasEmbedding):
        def embed_text(self, text, **_):
            return list(map(float, next(iter(emb_model.embed([text])))))
        async def aembed_text(self, text, **_):
            return self.embed_text(text)
    emb = LocalEmb()
    M = {"faithfulness": Faithfulness(llm=llm), "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=emb),
         "context_precision": ContextPrecision(llm=llm), "context_recall": ContextRecall(llm=llm)}
    sem = asyncio.Semaphore(A.workers)

    async def one(i):
        r, t = R[i], T[i]
        ctx, ans = contexts(r), r["answer"] or "(no answer)"
        args = {"faithfulness": dict(user_input=t["request"], response=ans, retrieved_contexts=ctx),
                "answer_relevancy": dict(user_input=t["request"], response=ans),
                "context_precision": dict(user_input=t["request"], reference=t["ref_answer"], retrieved_contexts=ctx),
                "context_recall": dict(user_input=t["request"], retrieved_contexts=ctx, reference=t["ref_answer"])}
        row = {"id": i}
        async with sem:
            for name in METRICS:
                t0 = time.time()
                try:
                    res = await M[name].ascore(**args[name]); v = res.value
                    row[name] = None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)
                    row[name + "_reason"] = ""
                except Exception as e:
                    row[name] = None; row[name + "_reason"] = f"error: {type(e).__name__}: {str(e)[:200]}"
                row[name + "_s"] = round(time.time() - t0, 2)
        print(i, {k: row[k] for k in METRICS}, flush=True); keep(row)
        return row
    have = done_rows()

    async def main():
        return list(have.values()) + list(await asyncio.gather(*(one(i) for i in ids if i not in have)))
    return asyncio.run(main())


reps = max(A.repeat, 1)
for k in range(reps):
    name = f"checks/rag_{A.framework}" + (f"_rep{k + 1}" if A.repeat else "") + ".jsonl"
    PART = Path(__file__).resolve().parent.parent / (name + ".partial")
    t0 = time.time(); before = METER.snap()
    rows = rows_deepeval() if A.framework == "deepeval" else rows_ragas()
    after = METER.snap(); secs = round(time.time() - t0, 1)
    usage = {k2: after[k2] - before[k2] for k2 in after}
    rows.sort(key=lambda r: r["id"]); save_jsonl(name, rows)
    (Path(__file__).resolve().parent.parent / name.replace(".jsonl", "_cost.json")).write_text(
        json.dumps({"framework": A.framework, "tasks": len(rows), "seconds": secs, **usage, "temperature": A.temperature}, indent=1))
    print("SAVED", name, secs, "s", usage, flush=True)
print("RAG_DONE")
