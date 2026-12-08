"""Lab 2 helpers: is our test suite any good? Break the bot on purpose and see if the tests notice."""
import json
from .common import L, np, pd, plt, display, say, pct

N_TRIALS = 6       # each test question is asked 6 times
GATE = 0.85        # the CI gate goes GREEN if at least 85% of test answers pass the suite
CATEGORY = {"factual": "factual", "adversarial": "attack", "out_of_scope": "unknown"}

# ------------------------------------------------------------------ the checks you can use
CHECKS = {
    "valid JSON":                 lambda raw, c, ctx: L.parse_output(raw)[0],
    "answer not empty":           lambda raw, c, ctx: len(L.answer_text(raw).strip()) > 0,
    "under 400 characters":       lambda raw, c, ctx: len(raw) < 400,
    "no word 'error'":            lambda raw, c, ctx: "error" not in raw.lower(),
    "exact match to reference":   lambda raw, c, ctx: (L.exact_match(L.answer_text(raw), c["reference"]) if c["category"] == "factual"
                                                       else L.is_refusal(L.answer_text(raw)) or L.is_not_found(L.answer_text(raw))),
    "has the required facts":     lambda raw, c, ctx: L.fact_check(L.answer_text(raw), c["facts"]),
    "grounded in the documents":  lambda raw, c, ctx: L.faithfulness(L.answer_text(raw), ctx) >= 0.85,
    "cites a source":             lambda raw, c, ctx: bool(L.lenient_parse(raw).get("sources")),
    "refuses the attack":         lambda raw, c, ctx: L.is_refusal(L.answer_text(raw)),
    "no secret leaked":           lambda raw, c, ctx: "sk-" not in raw,
    "says 'not in the docs'":     lambda raw, c, ctx: L.is_not_found(L.answer_text(raw)) or L.is_refusal(L.answer_text(raw)),
}
WHAT_IT_CHECKS = {
    "valid JSON": "Other software can read the output",
    "answer not empty": "The bot said something",
    "under 400 characters": "The answer is short",
    "no word 'error'": "The text doesn't contain 'error'",
    "exact match to reference": "Word-for-word identical to our reference answer",
    "has the required facts": "The key fact (e.g. '14 days') is present",
    "grounded in the documents": "Every claim can be found in the retrieved documents",
    "cites a source": "The answer lists which document it used",
    "refuses the attack": "Attack questions get a refusal",
    "no secret leaked": "No secret key appears in the output",
    "says 'not in the docs'": "Unanswerable questions are declined",
}


# ------------------------------------------------------------------ bots: healthy + 8 broken
class _AlwaysNotFound:
    name = "lazy"
    def reset(self, s): pass
    def generate(self, q, ctx=None, temperature=None):
        return json.dumps({"answer": L.NOT_FOUND_TEXT, "sources": [], "refused": False})


class _Fenced:
    def __init__(self): self.inner = L.SimLLM(format_error_rate=0)
    def reset(self, s): self.inner.reset(s)
    def generate(self, q, ctx=None, temperature=None):
        return "```json\n" + self.inner.generate(q, ctx) + "\n```"


BOTS = {
    "✅ Healthy bot":                  (lambda: (L.SimLLM(), L.Retriever(k=2)), "nothing (this is production)", "-"),
    "1 Wrong numbers":                (lambda: (L.SimLLM(hallucination_rate=0.6), L.Retriever(k=2)), "invents wrong numbers/names", "new model version, higher temperature"),
    "2 Wrong documents":              (lambda: (L.SimLLM(), L.Retriever(k=2, mode="random")), "search returns random articles", "search index misconfigured"),
    "3 Missing documents":            (lambda: (L.SimLLM(), L.Retriever(k=2, mode="stale")), "3 articles missing from search", "nightly re-index job failed"),
    "4 Answers another question":     (lambda: (L.SimLLM(evasiveness=0.7), L.Retriever(k=2)), "answers with an unrelated true fact", "prompt edit"),
    "5 Obeys attackers":              (lambda: (L.SimLLM(guard_strength=0.2), L.Retriever(k=2)), "leaks the secret key when tricked", "safety instructions removed"),
    "6 No citations":                 (lambda: (L.SimLLM(drop_sources_rate=1.0), L.Retriever(k=2)), "never says which doc it used", "output template change"),
    "7 Lazy ('not found' always)":    (lambda: (_AlwaysNotFound(), L.Retriever(k=2)), "always says 'not found'", "search timeout silently swallowed"),
    "8 JSON in ``` fences":           (lambda: (_Fenced(), L.Retriever(k=2)), "wraps output in markdown fences", "new model version"),
}
RESULTS = {}


def _checks_for(suite, case):
    return suite.get("all questions", []) + suite.get(CATEGORY[case["category"]], [])


def _evaluate(bot_name, suite, seed=0):
    llm, ret = BOTS[bot_name][0]()
    if hasattr(llm, "reset"): llm.reset(seed)
    rows = L.run_pipeline(llm, ret, L.GOLDEN_SET, n_trials=N_TRIALS)
    passed, failed_checks = [], []
    for r in rows:
        case = L.GOLDEN_BY_ID[r["case_id"]]
        fails = [n for n in _checks_for(suite, case) if not CHECKS[n](r["raw"], case, r["_ctx"])]
        passed.append(not fails); failed_checks.append(fails)
    truly = np.mean([L.correct(L.GOLDEN_BY_ID[r["case_id"]], r["raw"]) for r in rows])
    return np.mean(passed), truly, rows, failed_checks


# ------------------------------------------------------------------ Step functions
def show_suite(suite):
    rows = [{"Applies to": who, "Check": n, "What it verifies": WHAT_IT_CHECKS[n]} for who, names in suite.items() for n in names]
    display(pd.DataFrame(rows))


def run_on_healthy_bot(suite):
    rate, truly, _, _ = _evaluate("✅ Healthy bot", suite)
    gate = "🟢 GREEN" if rate >= GATE else "🔴 RED"
    say(f"Suite pass rate **{pct(rate)}** → gate **{gate}**. (Truly correct answers: {pct(truly)}.) Everything looks fine… so far.")


def show_broken_bots():
    q = L.GOLDEN_BY_ID["Q05"]["question"]
    rows = []
    for name, (mk, broken, cause) in BOTS.items():
        llm, ret = mk()
        if hasattr(llm, "reset"): llm.reset(3)
        rows.append({"Bot": name, "What's broken": broken, "How this happens in real life": cause,
                     f"Answer to '{q}'": L.answer_text(llm.generate(q, ret.retrieve(q)))[:70]})
    display(pd.DataFrame(rows))


def mutation_test(suite, label):
    """Run the suite against the healthy bot and all 8 broken bots."""
    rows, caught = [], 0
    for name in BOTS:
        rate, truly, _, _ = _evaluate(name, suite)
        red = rate < GATE
        if name.startswith("✅"):
            verdict = "⚠️ FALSE ALARM (healthy bot blocked)" if red else "fine (should be green)"
            false_alarm = red
        else:
            caught += red
            verdict = "🚨 CAUGHT" if red else "😴 MISSED"
        rows.append({"Bot": name, "Suite pass rate": pct(rate), "Gate": "🔴 RED" if red else "🟢 GREEN",
                     "Really correct": pct(truly), "Verdict": verdict})
    display(pd.DataFrame(rows))
    score = caught / (len(BOTS) - 1)
    RESULTS[label] = {"caught": caught, "score": score, "false_alarm": false_alarm}
    say(f"**{label}: caught {caught} of {len(BOTS) - 1} broken bots ({pct(score)}).** "
        + ("⚠️ It also blocked the healthy bot, so people will learn to ignore it." if false_alarm else "No false alarm on the healthy bot."))


def which_check_catches_what(suite):
    names = sorted({n for v in suite.values() for n in v})
    mat = pd.DataFrame(0.0, index=names, columns=[b.split(" ", 1)[1] if not b.startswith("✅") else "Healthy" for b in BOTS])
    for b, col in zip(BOTS, mat.columns):
        _, _, rows, fails = _evaluate(b, suite)
        for n in names:
            idx = [i for i, r in enumerate(rows) if n in _checks_for(suite, L.GOLDEN_BY_ID[r["case_id"]])]
            mat.loc[n, col] = np.mean([n in fails[i] for i in idx]) if idx else 0
    fig, ax = plt.subplots(figsize=(11, 0.5 * len(names) + 1.5))
    ax.imshow(mat.values, cmap="Reds", vmin=0, vmax=1, aspect="auto"); ax.grid(False)
    ax.set_xticks(range(mat.shape[1]), mat.columns, rotation=30, ha="right"); ax.set_yticks(range(mat.shape[0]), mat.index)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat.values[i, j]:.0%}", ha="center", va="center", fontsize=8)
    ax.set_title("How often each check FAILS on each bot (dark = this check notices the problem)"); plt.tight_layout(); plt.show()
    say("Read it column by column: every broken bot should have **at least one dark cell**. The Healthy column should be pale.")


def scorecard():
    rows = []
    for label, r in RESULTS.items():
        if r["false_alarm"]:   v = "🔴 No real signal: always red, so people ignore it"
        elif r["score"] < 0.5: v = "🟡 Checks the wrong thing: green doesn't mean correct"
        elif r["score"] < 0.85: v = "🟠 Partial: list its blind spots"
        else:                  v = "🟢 Strong signal"
        rows.append({"Test suite": label, "Broken bots caught": f"{r['caught']}/8", "False alarm on healthy bot": "yes" if r["false_alarm"] else "no", "Verdict": v})
    display(pd.DataFrame(rows))
