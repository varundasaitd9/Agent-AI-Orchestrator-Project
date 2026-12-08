"""Lab 3 helpers: the RAG Triad, three health checks for a document-answering bot."""
from .common import L, np, pd, plt, display, say, pct

FACTUAL = [c for c in L.GOLDEN_SET if c["category"] == "factual"]
TRIAD = ["Right pages found?", "Copied correctly?", "Answered the question?"]
TECH = {"Right pages found?": "Context Relevance", "Copied correctly?": "Faithfulness", "Answered the question?": "Answer Relevance"}

PIPELINES = {
    "Healthy":                  lambda: (L.SimLLM(), L.Retriever(k=2)),
    "Search broken":            lambda: (L.SimLLM(), L.Retriever(k=2, mode="random")),
    "Search missing docs":      lambda: (L.SimLLM(), L.Retriever(k=2, mode="stale")),
    "Writer makes things up":   lambda: (L.SimLLM(hallucination_rate=0.4), L.Retriever(k=2)),
    "Writer goes off-topic":    lambda: (L.SimLLM(evasiveness=0.5), L.Retriever(k=2)),
}
_MYSTERY = {"Mystery X": lambda: (L.SimLLM(hallucination_rate=0.05, evasiveness=0.02, seed=99), L.Retriever(k=2, mode="random", seed=3)),
            "Mystery Y": lambda: (L.SimLLM(hallucination_rate=0.03, evasiveness=0.55, seed=99), L.Retriever(k=2, seed=3))}
_MYSTERY_TRUTH = {"Mystery X": "search", "Mystery Y": "writer off-topic"}
_cache = {}


def _scores(question, answer, ctx):
    return {"Right pages found?": L.context_relevance(question, ctx),
            "Copied correctly?": L.faithfulness(answer, ctx),
            "Answered the question?": L.answer_relevance(question, answer)}


def _run(name, factory, n=5, seed=2):
    if name in _cache: return _cache[name]
    llm, ret = factory()
    if hasattr(llm, "reset") and not name.startswith("Mystery"): llm.reset(seed)
    rows = []
    for r in L.run_pipeline(llm, ret, FACTUAL, n_trials=n):
        case = L.GOLDEN_BY_ID[r["case_id"]]
        rows.append({"case_id": r["case_id"], "question": r["question"], "docs": ", ".join(r["context_ids"]),
                     "answer": r["answer"], **_scores(r["question"], r["answer"], r["_ctx"]),
                     "gold doc found": L.context_recall(case["gold_doc"], r["_ctx"]) == 1.0,
                     "Actually correct": L.correct(case, r["raw"])})
    _cache[name] = pd.DataFrame(rows)
    return _cache[name]


# ------------------------------------------------------------------ Step 1
def trace_one(question="Within how many days can refunds be requested?", pipeline="Healthy"):
    llm, ret = PIPELINES[pipeline]()
    llm.reset(3)
    ctx = ret.retrieve(question)
    ans = L.answer_text(llm.generate(question, ctx))
    print(f"① QUESTION      : {question}")
    for d in ctx:
        print(f"② SEARCH FOUND  : [{d['id']}] {d['text']}")
    print(f"③ BOT ANSWERED  : {ans}\n")
    s = _scores(question, ans, ctx)
    display(pd.DataFrame([
        {"Check": "Right pages found?", "Technical name": "Context Relevance", "Compares": "question ↔ found pages", "Score": round(s["Right pages found?"], 2)},
        {"Check": "Copied correctly?", "Technical name": "Faithfulness / Groundedness", "Compares": "found pages ↔ answer", "Score": round(s["Copied correctly?"], 2)},
        {"Check": "Answered the question?", "Technical name": "Answer Relevance", "Compares": "question ↔ answer", "Score": round(s["Answered the question?"], 2)},
    ]))
    say("Three scores between 0 and 1. Each one checks a **different link** in the chain.")


# ------------------------------------------------------------------ Step 2
def explain_faithfulness():
    doc = L.KB_BY_ID["D2"]
    answer = "Refunds can be requested within 28 days of the charge. Invoices are generated on the 1st of each month."
    print("PAGE THE BOT READ :", doc["text"])
    print("BOT'S ANSWER      :", answer, "\n")
    rows = []
    for claim in L.sentences(answer):
        key = L.critical_tokens(claim)
        found = all(t in L.tokens(doc["text"]) for t in key)
        rows.append({"Claim in the answer": claim, "Key facts in it": ", ".join(key),
                     "Key facts found on the page?": "✅ yes" if found else "❌ no", "Supported?": "✅" if found else "❌"})
    display(pd.DataFrame(rows))
    say(f"1 of 2 claims is supported, so **Copied correctly? = {L.faithfulness(answer, [doc]):.2f}**. "
        "Tools like RAGAS do exactly this: split the answer into claims, then check each claim against the page (using an AI judge instead of word matching).")


# ------------------------------------------------------------------ Step 3
def triad_report(pipeline="Healthy"):
    df = _run(pipeline, PIPELINES[pipeline])
    per_q = df.groupby("question", sort=False)[TRIAD + ["Actually correct"]].mean().round(2)
    display(per_q)
    m = df[TRIAD + ["Actually correct"]].mean()
    say(f"**{pipeline}** averages: pages {m.iloc[0]:.2f} · copied {m.iloc[1]:.2f} · answered {m.iloc[2]:.2f} → actually correct **{pct(m.iloc[3])}**.")


# ------------------------------------------------------------------ Step 4
def _diagnose(m):
    if m["Right pages found?"] < 0.7: return "🔎 Search problem → search/indexing team"
    if m["Copied correctly?"] < 0.85: return "✍️ Writer invents facts → prompt/model team"
    if m["Answered the question?"] < 0.85: return "🎯 Writer off-topic → prompt team"
    return "✅ Healthy"


def _heatmap(sig, title):
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(sig) + 1.4))
    ax.imshow(sig.values, cmap="RdYlGn", vmin=0, vmax=1, aspect="auto"); ax.grid(False)
    ax.set_xticks(range(sig.shape[1]), sig.columns, rotation=15); ax.set_yticks(range(sig.shape[0]), sig.index)
    for i in range(sig.shape[0]):
        for j in range(sig.shape[1]):
            ax.text(j, i, f"{sig.values[i, j]:.2f}", ha="center", va="center")
    ax.set_title(title); plt.tight_layout(); plt.show()


def compare_pipelines():
    sig = pd.DataFrame({n: _run(n, f)[TRIAD + ["Actually correct"]].mean() for n, f in PIPELINES.items()}).T.round(2)
    _heatmap(sig, "Each broken part leaves a different fingerprint (red = low)")
    sig["Diagnosis"] = [_diagnose(r) for _, r in sig.iterrows()]
    display(sig)
    say("Every failure leaves a **different pattern** of red. You can read the pattern to tell **which part broke and which team should fix it**.")


# ------------------------------------------------------------------ Step 5
def mystery_scores():
    sig = pd.DataFrame({n: _run(n, f)[TRIAD + ["Actually correct"]].mean() for n, f in _MYSTERY.items()}).T.round(2)
    display(sig)


def check_diagnosis(my_answers):
    for k, truth in _MYSTERY_TRUTH.items():
        mine = my_answers.get(k, "?")
        print(f"{k}: you said '{mine}' → " + ("✅ correct!" if mine == truth else f"❌ not quite. Look again at which score is lowest (answer: {truth})"))


# ------------------------------------------------------------------ Step 6
def faithful_but_wrong():
    df = _run("Search broken", PIPELINES["Search broken"])
    ex = df[(df["Copied correctly?"] == 1.0) & (~df["Actually correct"]) & (~df.answer.str.contains("could not find"))]
    display(ex[["question", "docs", "answer", "Copied correctly?", "gold doc found"]].drop_duplicates("question").head(5))
    say("The bot **copied perfectly** from the pages it was given, but they were the **wrong pages**. "
        "So 'copied correctly' ≠ 'correct'. That's why we also check **was the right document found at all?** (*context recall*), using our golden set.")


# ------------------------------------------------------------------ Step 7
def grade_the_grader():
    """Compare the automatic 'copied correctly?' score with the true answer (what a human grader would say)."""
    llm, ret = L.SimLLM(hallucination_rate=0.4, evasiveness=0), L.Retriever(k=2)
    llm.reset(1)
    rows = []
    for r in L.run_pipeline(llm, ret, FACTUAL, n_trials=15):
        case = L.GOLDEN_BY_ID[r["case_id"]]
        if L.context_recall(case["gold_doc"], r["_ctx"]) != 1.0: continue
        rows.append({"answer": r["answer"], "docs": ", ".join(r["context_ids"]),
                     "scorer flagged": L.faithfulness(r["answer"], r["_ctx"]) < 0.85, "really wrong": not L.correct(case, r["raw"])})
    df = pd.DataFrame(rows)
    tp = int((df["scorer flagged"] & df["really wrong"]).sum()); fn = int((~df["scorer flagged"] & df["really wrong"]).sum())
    fp = int((df["scorer flagged"] & ~df["really wrong"]).sum()); tn = int((~df["scorer flagged"] & ~df["really wrong"]).sum())
    display(pd.DataFrame({"Scorer said: PROBLEM": [tp, fp], "Scorer said: OK": [fn, tn]},
                         index=["Truth: answer WRONG", "Truth: answer OK"]))
    say(f"Of **{tp + fn}** wrong answers, the scorer caught **{tp}** and **missed {fn}**. It never raised a false alarm ({fp}). "
        "Here are the ones it missed. The 'Pro tier' answers fooled it, and a **cut-off** answer passed too: half an answer is still 'copied correctly', it just leaves information out.")
    display(df[~df["scorer flagged"] & df["really wrong"]][["docs", "answer"]].drop_duplicates("answer"))


# ------------------------------------------------------------------ Step 8
def triad_gate(thresholds):
    rows = []
    allp = {**{n: _run(n, f) for n, f in PIPELINES.items()}, **{n: _run(n, f) for n, f in _MYSTERY.items()}}
    for name, df in allp.items():
        m = df[TRIAD].mean()
        failed = [k for k in TRIAD if m[k] < thresholds[k]]
        rows.append({"Pipeline": name, **{k: round(m[k], 2) for k in TRIAD},
                     "Gate": "✅ PASS" if not failed else "❌ FAIL",
                     "Ticket goes to": "-" if not failed else ("Search team" if "Right pages found?" in failed else "Prompt / model team")})
    display(pd.DataFrame(rows))
    say("A good gate lets **only the healthy pipeline** through, and every failure **routes itself** to the team that owns the broken part.")
