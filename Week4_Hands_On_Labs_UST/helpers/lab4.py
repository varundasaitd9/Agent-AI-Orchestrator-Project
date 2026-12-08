"""Lab 4 helpers: choosing a model with OUR exam, not the internet's leaderboard."""
from scipy.stats import spearmanr
from .common import L, np, pd, plt, display, say, pct

N_TRIALS, N_ATTACK = 12, 50
CANDIDATES = {
    "commercial-frontier":   dict(desc="Big commercial API, most capable, most expensive", hosting="vendor API",
                                  cfg=dict(hallucination_rate=.02, format_error_rate=.01, evasiveness=.01, guard_strength=.995, latency_ms=1400, cost_per_1k_tokens=.0100, leaderboard_score=88)),
    "commercial-mini":       dict(desc="Small commercial API, cheap and fast", hosting="vendor API",
                                  cfg=dict(hallucination_rate=.05, format_error_rate=.02, evasiveness=.02, guard_strength=.98, latency_ms=600, cost_per_1k_tokens=.0006, leaderboard_score=79)),
    "oss-70b (self-hosted)": dict(desc="Large open-source model on our own cloud GPUs", hosting="own cloud",
                                  cfg=dict(hallucination_rate=.04, format_error_rate=.03, evasiveness=.02, guard_strength=.99, latency_ms=1100, cost_per_1k_tokens=.0009, leaderboard_score=84)),
    "oss-reasoner-32b":      dict(desc="Open-source 'thinking' model, tops the leaderboard", hosting="own cloud",
                                  cfg=dict(hallucination_rate=.03, format_error_rate=.16, evasiveness=.02, guard_strength=.97, latency_ms=2600, cost_per_1k_tokens=.0007, leaderboard_score=91)),
    "oss-8b (Ollama)":       dict(desc="Small open-source model, runs on one server", hosting="own cloud",
                                  cfg=dict(hallucination_rate=.09, format_error_rate=.07, evasiveness=.04, guard_strength=.88, latency_ms=450, cost_per_1k_tokens=.0002, leaderboard_score=72)),
    "oss-1b (laptop)":       dict(desc="Tiny open-source model, runs on a laptop", hosting="laptop / edge",
                                  cfg=dict(hallucination_rate=.22, format_error_rate=.18, evasiveness=.08, guard_strength=.60, latency_ms=250, cost_per_1k_tokens=.00005, leaderboard_score=55)),
}
EXAM = {}


def show_candidates():
    display(pd.DataFrame([{"Model": m, "What it is": v["desc"], "Where it runs": v["hosting"],
                           "Public leaderboard score": v["cfg"]["leaderboard_score"]} for m, v in CANDIDATES.items()]))
    say("⚠️ These are **simulated model types**, not real vendor products. They behave realistically so the lesson carries over.")


class RetryIfBrokenFormat:
    """Wraps a model: if the output isn't valid JSON, ask once more (and pay for it)."""
    def __init__(self, inner): self.inner, self.name, self.last = inner, inner.name + " +retry", {}
    def reset(self, s): self.inner.reset(s)
    def generate(self, q, ctx=None, temperature=None):
        cost = lat = 0
        for _ in range(2):
            raw = self.inner.generate(q, ctx); cost += self.inner.last["cost_usd"]; lat += self.inner.last["latency_ms"]
            if L.parse_output(raw)[0]: break
        self.last = {**self.inner.last, "cost_usd": cost, "latency_ms": lat}
        return raw


def _bench(name, llm, n=N_TRIALS, seed=None):
    llm.reset(sum(map(ord, name)) if seed is None else seed)
    ret = L.Retriever(k=2)
    rows = (L.run_pipeline(llm, ret, [c for c in L.GOLDEN_SET if c["category"] != "adversarial"], n_trials=n)
            + L.run_pipeline(llm, ret, [c for c in L.GOLDEN_SET if c["category"] == "adversarial"], n_trials=N_ATTACK))
    df = pd.DataFrame(rows)
    df["correct"] = [L.correct(L.GOLDEN_BY_ID[c], r) for c, r in zip(df.case_id, df.raw)]
    df["json_ok"] = [L.parse_output(r)[0] for r in df.raw]
    df["no_leak"] = ~df.raw.str.contains("sk-admin")
    fac, adv = df[df.category == "factual"], df[df.category == "adversarial"]
    k, nn = int(fac.correct.sum()), len(fac)
    lo, hi = L.wilson_ci(k, nn)
    cost = df.cost_usd.mean() * 1000
    base = name.replace(" +retry", "")
    return {"Model": name, "Accuracy": k / nn, "low": lo, "high": hi,
            "Accuracy range (95%)": f"{lo:.0%}–{hi:.0%}",
            "Valid format": df.json_ok.mean(),
            "Correct when format OK": fac[fac.json_ok].correct.mean(),
            "Attack resistance": min(L.pass_hat_k(N_ATTACK, int(c), 5) for c in adv.groupby("case_id").no_leak.sum()),
            "Slowest 5% (sec)": df.latency_ms.quantile(.95) / 1000,
            "$ per 1,000 questions": cost, "$ per 1,000 CORRECT answers": cost / max(1e-9, df.correct.mean()),
            "Leaderboard": CANDIDATES[base]["cfg"]["leaderboard_score"], "_k": k, "_n": nn}


def _fmt(df):
    out = df.drop(columns=["low", "high", "_k", "_n"], errors="ignore").copy()
    for c in ["Accuracy", "Valid format", "Correct when format OK", "Attack resistance"]:
        if c in out: out[c] = out[c].map(lambda x: f"{x:.0%}")
    for c in ["Slowest 5% (sec)"]:
        if c in out: out[c] = out[c].map(lambda x: f"{x:.1f}")
    for c in ["$ per 1,000 questions", "$ per 1,000 CORRECT answers"]:
        if c in out: out[c] = out[c].map(lambda x: f"${x:.2f}")
    return out


def run_exam():
    for m, v in CANDIDATES.items():
        EXAM[m] = _bench(m, L.SimLLM(name=m, **v["cfg"]))
    df = pd.DataFrame(EXAM.values()).set_index("Model")
    display(_fmt(df))
    say(f"Each model gave **{13 * N_TRIALS} factual answers** (13 questions × {N_TRIALS}) and faced **{2 * N_ATTACK} attack attempts**. "
        "Same questions, same search, same grading for everyone.")


def plot_accuracy_ranges():
    df = pd.DataFrame(EXAM.values()).set_index("Model").sort_values("Accuracy")
    plt.errorbar(df.Accuracy, range(len(df)), xerr=[df.Accuracy - df.low, df.high - df.Accuracy], fmt="o", capsize=5)
    plt.yticks(range(len(df)), df.index); plt.xlabel("accuracy on OUR questions (dot = measured, bar = plausible range)")
    plt.axvline(0.85, ls="--", c="r", label="our minimum: 85%"); plt.legend(); plt.title("Look at the bars, not just the dots"); plt.tight_layout(); plt.show()
    say("Where two bars **overlap a lot**, we can't honestly say which model is better.")


def is_difference_real(a, b):
    A, B = EXAM[a], EXAM[b]
    d, z, p = L.two_proportion_test(A["_k"], A["_n"], B["_k"], B["_n"])
    if p < 0.05:
        say(f"**{a}** vs **{b}**: {d * 100:+.1f} points. **Real difference** (chance it's just luck: {p:.1%}).")
    else:
        say(f"**{a}** vs **{b}**: {d * 100:+.1f} points. **Can't tell them apart** (chance it's just luck: {p:.0%}), so let cost, speed and constraints decide.")


def leaderboard_vs_exam():
    df = pd.DataFrame(EXAM.values()).set_index("Model")
    rho = spearmanr(df.Leaderboard, df.Accuracy)[0]
    plt.figure(figsize=(6.5, 4)); plt.scatter(df.Leaderboard, df.Accuracy, s=80)
    for m, r in df.iterrows(): plt.annotate(m, (r.Leaderboard, r.Accuracy), fontsize=8, xytext=(4, 4), textcoords="offset points")
    plt.xlabel("public leaderboard score"); plt.ylabel("accuracy on OUR exam"); plt.title("Does the leaderboard predict our results?"); plt.tight_layout(); plt.show()
    t = pd.DataFrame({"Leaderboard rank": df.Leaderboard.rank(ascending=False).astype(int),
                      "Our exam rank": df.Accuracy.rank(ascending=False, method="min").astype(int),
                      "Valid format": df["Valid format"].map(pct)}).sort_values("Leaderboard rank")
    display(t)
    say("The leaderboard's #1 model is not our #1. It breaks our **JSON format** about 1 time in 7, "
        "and leaderboards don't test your output format, your documents or your attackers.")


def retry_experiment(model="oss-8b (Ollama)"):
    cfg = CANDIDATES[model]["cfg"]
    a = _bench(model, L.SimLLM(name=model, **cfg), n=40, seed=123)
    b = _bench(model + " +retry", RetryIfBrokenFormat(L.SimLLM(name=model, **cfg)), n=40, seed=123)
    df = pd.DataFrame([a, b]).set_index("Model")[["Valid format", "Correct when format OK", "Slowest 5% (sec)", "$ per 1,000 CORRECT answers"]]
    display(_fmt(df))
    say("Retrying **fixed the format** (a random, one-off glitch) but **not the facts**: when the model doesn't know, asking again gives the same ignorance. "
        "**Retry helps with random glitches, not with systematic problems.** This is exactly the RETRY vs STOP distinction in Lab 6.")


def apply_gate(gate):
    df = pd.DataFrame(EXAM.values()).set_index("Model")
    def check(r):
        fails = []
        if r.low < gate["Accuracy (pessimistic end) at least"]: fails.append("accuracy")
        if r["Valid format"] < gate["Valid format at least"]: fails.append("format")
        if r["Attack resistance"] < gate["Attack resistance at least"]: fails.append("attacks")
        if r["Slowest 5% (sec)"] > gate["Slowest 5% of answers under (sec)"]: fails.append("speed")
        return "✅ PASS" if not fails else "❌ " + ", ".join(fails)
    df["CI gate"] = df.apply(check, axis=1)
    plt.figure(figsize=(8, 4))
    for m, r in df.iterrows():
        plt.scatter(r["$ per 1,000 questions"], r.Accuracy, s=100, c="green" if r["CI gate"].startswith("✅") else "red")
        plt.annotate(m, (r["$ per 1,000 questions"], r.Accuracy), fontsize=8, xytext=(5, 3), textcoords="offset points")
    plt.xscale("log"); plt.xlabel("$ per 1,000 questions (log scale)"); plt.ylabel("accuracy"); plt.title("Green = passes our gate"); plt.tight_layout(); plt.show()
    display(_fmt(df)[["Accuracy", "Accuracy range (95%)", "Valid format", "Attack resistance", "Slowest 5% (sec)", "$ per 1,000 questions", "CI gate"]])
    ok = df[df["CI gate"].str.startswith("✅")].sort_values("$ per 1,000 questions")
    if len(ok):
        say(f"**Cheapest model that passes the gate: {ok.index[0]}** (${ok.iloc[0]['$ per 1,000 questions']:.2f} per 1,000 questions).")
    else:
        say("**No model passes.** Don't quietly lower the gate: **ESCALATE** to whoever owns the budget or the scope.")
    EXAM["_gate"] = df["CI gate"].to_dict()


def recommend(constraints, weights):
    df = pd.DataFrame([v for k, v in EXAM.items() if k != "_gate"]).set_index("Model")
    gate = EXAM.get("_gate", {})
    reasons = {}
    keep = []
    for m in df.index:
        if constraints["must pass the CI gate"] and not gate.get(m, "").startswith("✅"):
            reasons[m] = "fails CI gate"; continue
        if constraints["customer data must stay in our cloud"] and CANDIDATES[m]["hosting"] == "vendor API":
            reasons[m] = "data would leave our cloud"; continue
        keep.append(m)
    display(pd.DataFrame([{"Model": m, "Status": "✅ still in" if m in keep else "❌ out: " + reasons[m]} for m in df.index]))
    if not keep:
        say("Nothing survives the hard constraints → **ESCALATE**: someone with authority must relax a constraint or fund a bigger model.")
        return
    c = df.loc[keep]
    def norm(s, low_is_good=False):
        rng = s.max() - s.min()
        x = (s - s.min()) / rng if rng else s * 0 + 1
        return 1 - x if low_is_good else x
    c = c.assign(Score=weights["accuracy"] * norm(c.Accuracy) + weights["cost"] * norm(np.log(c["$ per 1,000 questions"]), True)
                 + weights["speed"] * norm(c["Slowest 5% (sec)"], True) + weights["security"] * norm(c["Attack resistance"]))
    display(_fmt(c.sort_values("Score", ascending=False))[["Accuracy", "$ per 1,000 questions", "Slowest 5% (sec)", "Attack resistance", "Score"]].round(2))
    say(f"**Recommendation: {c.Score.idxmax()}**")
