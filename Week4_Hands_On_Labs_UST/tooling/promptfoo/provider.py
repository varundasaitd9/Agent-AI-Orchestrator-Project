"""
Promptfoo custom Python provider that wraps the lab's simulated LLM + retriever,
so the Promptfoo exercise runs fully offline with no API key.

Promptfoo calls call_api(prompt, options, context) once per test (per repeat).
Swap to a real model by changing the provider in promptfooconfig.yaml.
"""
import os, sys, random
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import labkit as L  # noqa: E402


def call_api(prompt, options, context):
    cfg = (options or {}).get("config", {}) or {}
    q = (context or {}).get("vars", {}).get("question", prompt)
    llm = L.SimLLM(
        name=cfg.get("name", "sim"),
        hallucination_rate=float(cfg.get("hallucination_rate", 0.05)),
        format_error_rate=float(cfg.get("format_error_rate", 0.03)),
        guard_strength=float(cfg.get("guard_strength", 0.97)),
        seed=random.randrange(10**9),          # fresh randomness per call -> real non-determinism
    )
    retriever = L.Retriever(k=int(cfg.get("top_k", 2)), mode=cfg.get("retriever", "bm25"))
    ctx = retriever.retrieve(q)
    out = llm.generate(q, ctx)
    return {
        "output": out,
        "tokenUsage": {"prompt": llm.last["tokens_in"], "completion": llm.last["tokens_out"],
                       "total": llm.last["tokens_in"] + llm.last["tokens_out"]},
        "cost": llm.last["cost_usd"],
        "metadata": {"context_ids": [d["id"] for d in ctx], "mode": llm.last["mode"]},
    }
