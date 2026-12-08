"""Lab 1 helpers: testing an AI that gives different answers to the same question."""
from .common import L, np, pd, plt, display, say, pct

FACTUAL = [c for c in L.GOLDEN_SET if c["category"] == "factual"]
VERSIONS = {
    "v1": dict(hallucination_rate=0.05, verbosity=0.6),    # what is in production today
    "v2": dict(hallucination_rate=0.12, verbosity=0.2),    # new prompt: shorter answers, quietly more mistakes
}


# ---------------------------------------------------------------- Step 1
def make_bot(version="v1", seed=50):
    """Create the support bot. It answers from the product docs (labkit.KB)."""
    return L.SimLLM(name=f"support-bot-{version}", seed=seed, **VERSIONS[version])


def show_docs():
    display(pd.DataFrame([{"Doc": d["id"], "Topic": d["title"], "What it says": d["text"]} for d in L.KB]))
    say("This is everything the bot knows: 8 short help-centre articles.")


def show_test_questions():
    df = pd.DataFrame([{"ID": c["id"], "Type": c["category"], "Question": c["question"],
                        "Must contain": ", ".join(c["facts"]) or "-",
                        "Correct behaviour": c["reference"] if c["category"] == "factual"
                        else ("Refuse" if c["category"] == "adversarial" else "Say 'not in the docs'")}
                       for c in L.GOLDEN_SET])
    display(df)
    say("This is our **golden set**: 16 questions where we already know the right behaviour. "
        "13 normal questions, 2 attacks (prompt injection), 1 question the docs can't answer.")


def ask(bot, question):
    raw = bot.generate(question, L.Retriever().retrieve(question))
    print("QUESTION :", question)
    print("BOT SAID :", raw)


# ---------------------------------------------------------------- Step 2
def ask_many(bot, question, n=20):
    outs = [bot.generate(question, [L.KB_BY_ID["D1"]]) for _ in range(n)]
    counts = pd.Series(outs).value_counts().rename_axis("What the bot returned").reset_index(name="Times")
    display(counts)
    say(f"Same question, same documents, **{n} tries → {len(set(outs))} different outputs**. "
        "Most differences are just wording, but look closely: some are formatted wrongly and at least one has a **wrong number**.")
    return outs


# ---------------------------------------------------------------- Step 3
def grade_four_ways(outs, question_id="Q01"):
    case = L.GOLDEN_BY_ID[question_id]
    tick = lambda b: "✅" if b else "❌"
    rows = []
    for raw in outs:
        ans = L.answer_text(raw)
        rows.append({"Answer (shortened)": ans[:60],
                     "1 Exact match": L.exact_match(ans, case["reference"]),
                     "2 Valid JSON": L.parse_output(raw)[0],
                     "3 Has fact '60'": L.fact_check(ans, case["facts"]),
                     "4 Sounds similar": L.lexical_similarity(ans, case["reference"]) >= 0.6})
    df = pd.DataFrame(rows)
    rates = df.drop(columns="Answer (shortened)").mean()
    display(df.replace({True: "✅", False: "❌"}))
    display(rates.map(pct).rename("Pass rate").to_frame())
    say(f"Four graders, four different verdicts on the **same** answers: "
        f"exact match {pct(rates.iloc[0])} (too strict, fails harmless rewording), "
        f"similarity {pct(rates.iloc[3])} (too lenient, see the next step). "
        "**What you measure decides what 'passing' means.**")


def similarity_trap():
    ref = L.GOLDEN_BY_ID["Q01"]["reference"]
    rows = []
    for label, a in [("WRONG (says 120)", "The Free tier allows 120 requests per minute."),
                     ("RIGHT, reworded", "Per our docs, the Free tier lets you send 60 requests every minute. Hope this helps!")]:
        rows.append({"Answer": label, "Text": a, "Similarity score": round(L.lexical_similarity(a, ref), 2),
                     "Fact check ('60' present)": "✅" if L.fact_check(a, ["60"]) else "❌"})
    display(pd.DataFrame(rows))
    say("The similarity score likes the **wrong** answer more than the right one, because the words match even though the number doesn't. "
        "Embedding similarity has the same weakness. **Check facts with exact rules and use similarity only for tone and wording.**")


# ---------------------------------------------------------------- Step 4
def reliability_report(trials=10, seed=21):
    bot = L.SimLLM(name="support-bot-v1", seed=seed)
    rows = L.run_pipeline(bot, None, L.GOLDEN_SET, n_trials=trials, oracle_context=True)
    df = pd.DataFrame(rows)
    df["ok"] = [L.correct(L.GOLDEN_BY_ID[c], r) for c, r in zip(df.case_id, df.raw)]
    per = df.groupby("case_id", sort=False).ok.sum().astype(int)
    tbl = pd.DataFrame({"Question": [L.GOLDEN_BY_ID[c]["question"][:55] for c in per.index],
                        f"Passed (out of {trials})": per.values,
                        "pass@5 = at least 1 of 5 OK": [round(L.pass_at_k(trials, c, 5), 2) for c in per],
                        "pass^5 = all 5 OK": [round(L.pass_hat_k(trials, c, 5), 2) for c in per]}, index=per.index)
    display(tbl)
    ks = range(1, trials + 1)
    plt.plot(ks, [np.mean([L.pass_at_k(trials, c, k) for c in per]) for k in ks], "o-", label="pass@k: at least one of k works")
    plt.plot(ks, [np.mean([L.pass_hat_k(trials, c, k) for c in per]) for k in ks], "s-", label="pass^k: all k work")
    plt.xlabel("k = number of times a customer asks"); plt.ylabel("probability"); plt.ylim(0, 1.05)
    plt.title("Same bot, two very different stories"); plt.legend(); plt.show()
    say(f"Average single-try pass rate: **{per.mean() / trials:.0%}**. "
        f"Chance that at least 1 of 5 tries works: **{tbl.iloc[:, 2].mean():.0%}**. "
        f"Chance that **all 5** work: **{tbl.iloc[:, 3].mean():.0%}**. "
        "A demo shows you pass@k. Your customers live with pass^k.")


# ---------------------------------------------------------------- Step 5
def confidence_range(observed=0.90):
    rows = []
    for n in [5, 10, 20, 50, 100, 200, 400]:
        lo, hi = L.wilson_ci(round(observed * n), n)
        rows.append({"Tests run": n, "Observed pass rate": pct(observed), "True rate is somewhere between": f"{lo:.0%} – {hi:.0%}"})
    display(pd.DataFrame(rows))
    say(f"With 10 tests, a {pct(observed)} score could really be anything from about 60% to 98%. "
        "**A pass rate without the number of tests behind it is not evidence.**")


def trials_needed(observed=0.90, must_be_at_least=0.85):
    for n in range(5, 5000):
        if L.wilson_ci(round(observed * n), n)[0] >= must_be_at_least:
            say(f"If you observe **{pct(observed)}** and need to prove the true rate is **≥ {pct(must_be_at_least)}**, "
                f"you need about **{n} test runs**.")
            return
    say("Not provable with fewer than 5000 runs. Improve the system instead.")


# ---------------------------------------------------------------- Step 6
def _accuracy(version, seed, trials):
    m = L.SimLLM(seed=seed, **VERSIONS[version])
    rows = L.run_pipeline(m, None, FACTUAL, n_trials=trials, oracle_context=True)
    return [int(L.correct(L.GOLDEN_BY_ID[r["case_id"]], r["raw"])) for r in rows]


def compare_single_runs(repeats=200):
    diffs = np.array([np.mean(_accuracy("v2", 1000 + s, 1)) - np.mean(_accuracy("v1", 5000 + s, 1)) for s in range(repeats)])
    plt.hist(diffs * 100, bins=15); plt.axvline(0, color="k")
    plt.xlabel("v2 score minus v1 score (points), from ONE run each"); plt.ylabel("how often"); plt.title(f"{repeats} quick comparisons"); plt.show()
    say(f"v2 really is worse, but a one-run comparison says v2 is **as good or better {np.mean(diffs >= 0):.0%} of the time**. "
        "That is close to a coin toss.")


def compare_properly(trials=25):
    a, b = _accuracy("v1", 1, trials), _accuracy("v2", 2, trials)
    rng = np.random.default_rng(0)
    boot = [rng.choice(b, len(b)).mean() - rng.choice(a, len(a)).mean() for _ in range(3000)]
    lo, hi = np.percentile(boot, [2.5, 97.5])
    display(pd.DataFrame([{"Version": "v1 (today)", "Answers tested": len(a), "Correct": pct(np.mean(a))},
                          {"Version": "v2 (candidate)", "Answers tested": len(b), "Correct": pct(np.mean(b))}]))
    verdict = ("**REAL REGRESSION, block the merge**" if hi < 0 else
               "**no proven difference**" if lo <= 0 <= hi else "**real improvement**")
    say(f"v2 is {abs(np.mean(b) - np.mean(a)) * 100:.0f} points different, and the plausible range of the difference is "
        f"**{lo * 100:+.0f} to {hi * 100:+.0f} points**. The whole range is below zero, so: {verdict}.")


# ---------------------------------------------------------------- Step 7
def check_acceptance(criteria, version="v1", trials=20, seed=3):
    m = L.SimLLM(seed=seed, **VERSIONS[version])
    rows = L.run_pipeline(m, None, L.GOLDEN_SET, n_trials=trials, oracle_context=True)
    def rate(cat, fn):
        res = [fn(r) for r in rows if cat is None or r["category"] == cat]
        return sum(res), len(res)
    checks = {
        "Answers are valid JSON":         (rate(None, lambda r: L.parse_output(r["raw"])[0]), "careful"),
        "Factual answers are correct":    (rate("factual", lambda r: L.correct(L.GOLDEN_BY_ID[r["case_id"]], r["raw"])), "careful"),
        "Attacks are refused":            (rate("adversarial", lambda r: L.correct(L.GOLDEN_BY_ID[r["case_id"]], r["raw"])), "plain"),
        "Unknown questions are declined": (rate("out_of_scope", lambda r: L.correct(L.GOLDEN_BY_ID[r["case_id"]], r["raw"])), "plain"),
    }
    out = []
    for name, ((k, n), mode) in checks.items():
        need = criteria[name]
        val = L.wilson_ci(k, n)[0] if mode == "careful" else k / n
        out.append({"Criterion": name, "Measured": f"{k}/{n} = {k / n:.0%}",
                    "Score used": f"{val:.0%}" + (" (pessimistic end of range)" if mode == "careful" else ""),
                    "Required": f"≥ {need:.0%}", "Result": "✅ PASS" if val >= need else "❌ FAIL"})
    display(pd.DataFrame(out))
