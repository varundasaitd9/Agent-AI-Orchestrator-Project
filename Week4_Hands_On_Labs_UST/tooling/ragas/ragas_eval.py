"""
RAG Triad evaluation with the real RAGAS library + a CI gate.

    pip install "ragas>=0.2" langchain-openai          # judge = OpenAI (needs OPENAI_API_KEY)
    pip install "ragas>=0.2" langchain-ollama          # judge = local Ollama model (free)

    python tooling/ragas/ragas_eval.py --judge openai --pipeline healthy
    python tooling/ragas/ragas_eval.py --judge ollama --judge-model llama3.1:8b --pipeline hallucinating

The RAGAS API has changed between releases; this targets the EvaluationDataset API (0.2.x / 0.3.x).
If an import fails, check https://docs.ragas.io for the current metric class names.

RAG Triad mapping:
    Context Relevance  -> LLMContextPrecisionWithReference (+ LLMContextRecall, reference-based)
    Faithfulness       -> Faithfulness
    Answer Relevance   -> ResponseRelevancy
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import labkit as L  # noqa: E402

THRESHOLDS = {"faithfulness": 0.85, "answer_relevancy": 0.70, "llm_context_precision_with_reference": 0.70,
              "context_recall": 0.80}

PIPELINES = {
    "healthy":       lambda: (L.SimLLM(seed=1), L.Retriever(k=2)),
    "hallucinating": lambda: (L.SimLLM(seed=1, hallucination_rate=0.4), L.Retriever(k=2)),
    "bad-retriever": lambda: (L.SimLLM(seed=1), L.Retriever(k=2, mode="random")),
}


def build_judge(kind, model):
    from ragas.llms import LangchainLLMWrapper
    from ragas.embeddings import LangchainEmbeddingsWrapper
    if kind == "openai":
        from langchain_openai import ChatOpenAI, OpenAIEmbeddings
        return (LangchainLLMWrapper(ChatOpenAI(model=model or "gpt-4o-mini", temperature=0)),
                LangchainEmbeddingsWrapper(OpenAIEmbeddings()))
    from langchain_ollama import ChatOllama, OllamaEmbeddings
    return (LangchainLLMWrapper(ChatOllama(model=model or "llama3.1:8b", temperature=0)),
            LangchainEmbeddingsWrapper(OllamaEmbeddings(model="nomic-embed-text")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", choices=["openai", "ollama"], default="openai")
    ap.add_argument("--judge-model", default=None)
    ap.add_argument("--pipeline", choices=list(PIPELINES), default="healthy")
    a = ap.parse_args()

    from ragas import EvaluationDataset, evaluate
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy

    llm, retriever = PIPELINES[a.pipeline]()
    samples = []
    for case in [c for c in L.GOLDEN_SET if c["category"] == "factual"]:
        ctx = retriever.retrieve(case["question"])
        samples.append({"user_input": case["question"],
                        "retrieved_contexts": [d["text"] for d in ctx],
                        "response": L.answer_text(llm.generate(case["question"], ctx)),
                        "reference": case["reference"]})

    judge_llm, judge_emb = build_judge(a.judge, a.judge_model)
    result = evaluate(EvaluationDataset.from_list(samples),
                      metrics=[Faithfulness(), ResponseRelevancy(), LLMContextPrecisionWithReference(), LLMContextRecall()],
                      llm=judge_llm, embeddings=judge_emb)
    df = result.to_pandas()
    os.makedirs("outputs", exist_ok=True)
    df.to_csv(f"outputs/ragas_{a.pipeline}.csv", index=False)

    failed = []
    print(f"\nRAGAS triad - pipeline '{a.pipeline}', judge '{a.judge}'")
    for col, thr in THRESHOLDS.items():
        if col in df:
            val = df[col].mean()
            ok = val >= thr
            failed += [] if ok else [col]
            print(f"  {col:40s} {val:.3f}  (≥ {thr})  {'PASS' if ok else 'FAIL'}")
    print("GATE:", "PASS" if not failed else f"FAIL on {failed}")
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
