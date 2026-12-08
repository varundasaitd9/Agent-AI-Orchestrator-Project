# Tooling Kit: take the gate home

Everything here runs **offline against the simulated system** in `labkit.py`, so you can see it work before you point it at your own pipeline.
It was tested with Promptfoo 0.126, DeepEval 4.3 and RAGAS 0.4.

| Folder | Tool | What it shows | Run (from the `Hands_On_Labs/` folder) |
|---|---|---|---|
| `promptfoo/` | **Promptfoo** | Declarative assertions (`is-json` with schema, `regex`, `not-regex`, `contains-all`, `not-contains`, optional `llm-rubric`), **v1 vs v2 side-by-side**, `--repeat` for non-determinism | `promptfoo eval -c tooling/promptfoo/promptfooconfig.yaml --repeat 10 --no-cache` then `promptfoo view` |
| `ci/gate.py` | Statistical gate | Reads Promptfoo JSON and enforces **per-category** rules: Wilson lower bound (factual), `pass^k` (adversarial), contract floor. Writes a GitHub step summary | `promptfoo eval -c tooling/promptfoo/promptfooconfig.yaml --repeat 10 --no-cache -o results.json` then `python tooling/ci/gate.py results.json --provider support-bot-v2-candidate` |
| `deepeval/` | **DeepEval** | pytest-style suite with **custom deterministic metrics** (`BaseMetric`). Turns on DeepEval's LLM-judge `FaithfulnessMetric` / `AnswerRelevancyMetric` automatically when `OPENAI_API_KEY` is set | `pytest tooling/deepeval/test_support_bot.py -q` or `deepeval test run tooling/deepeval/test_support_bot.py` |
| `ragas/` | **RAGAS** | Real RAG Triad with an LLM judge (OpenAI or local Ollama) plus a threshold gate | `python tooling/ragas/ragas_eval.py --judge ollama --pipeline hallucinating` |
| `ci/ai-eval-gate.yml` | **GitHub Actions** | Tiered pipeline: deterministic + statistical on every PR, judge-based RAG Triad nightly | copy to `.github/workflows/` |

## Exercises (45 min, engineers' track)
1. **Watch a regression get blocked.** Run Promptfoo, open `promptfoo view`, and compare `support-bot-v1` with `support-bot-v2-candidate`. Then run `gate.py` on each label.
2. **Feel the flakiness.** Run `gate.py` on `support-bot-v1` across 5 fresh evals. It *usually* passes. Every red run on a healthy system is the Lab 5 noise problem. Fix it with more repeats, not a lower threshold.
   DeepEval equivalent: `EVAL_SEED=$RANDOM pytest tooling/deepeval -q`, five times.
3. **Mutation test the suite.** In `promptfooconfig.yaml`, set the v2 provider's `retriever: random` (or `hallucination_rate: 0.6`). Does the gate go red, and for the *right* reason?
4. **Point it at a real model.** Uncomment the Ollama provider in `promptfooconfig.yaml`, or swap `SYSTEM` in the DeepEval test for `L.OllamaLLM("llama3.2:1b")`.

## Design choices worth copying
* **One defect, one signal, one owner.** Format failures are counted by the contract check only. Fact and security assertions read the raw text, so a broken JSON isn't double-counted as a wrong fact.
* **Per-category statistics**, not a blended pass rate. A security failure must never be diluted by 13 passing factual questions (Lab 2, M5).
* **Tiering.** Cheap deterministic checks run on every PR. Expensive LLM-judge metrics run nightly, and only once they have been validated against human labels (Lab 3, Part 5).
