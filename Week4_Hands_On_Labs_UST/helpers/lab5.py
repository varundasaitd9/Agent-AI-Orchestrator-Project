"""Lab 5 helpers: calibrating the CI gate (DORA change-failure-rate, noise, ratchets, branch topology)."""
from .common import L, np, pd, plt, display, say, pct

# ----------------------------------------------------------------- the simulated change history
_rng = np.random.default_rng(7)
N_PR = 600
TRUE_QUALITY = _rng.beta(16, 2.5, N_PR)                                  # real quality of each change (hidden)
_P_INCIDENT = 1 / (1 + np.exp((TRUE_QUALITY - 0.78) / 0.01))
WOULD_BREAK = _rng.random(N_PR) < _P_INCIDENT                            # would this change break production?
NOISE_PER_TRIAL = 0.09
THRESHOLDS = np.round(np.arange(0.60, 0.99, 0.01), 2)


def gate_scores(trials=1, seed=1):
    """What the CI gate SEES: true quality + measurement noise (less noise with more trials)."""
    r = np.random.default_rng(seed)
    return np.clip(TRUE_QUALITY + r.normal(0, NOISE_PER_TRIAL / np.sqrt(trials), N_PR), 0, 1)


def _metrics(threshold, scores):
    ship = scores >= threshold
    return {"threshold": threshold, "shipped": int(ship.sum()),
            "incidents": int((ship & WOULD_BREAK).sum()),
            "CFR": (ship & WOULD_BREAK).sum() / max(1, ship.sum()),
            "good blocked": int((~ship & ~WOULD_BREAK).sum()),
            "false-block rate": (~ship & ~WOULD_BREAK).sum() / max(1, (~WOULD_BREAK).sum())}


# ----------------------------------------------------------------- Step 1
def show_history():
    print(f"Changes merged in 6 months : {N_PR}")
    print(f"Changes that WOULD break prod if shipped : {WOULD_BREAK.sum()} ({WOULD_BREAK.mean():.1%})")
    fig, ax = plt.subplots(1, 2, figsize=(12, 3.6))
    bins = np.linspace(0.4, 1, 30)
    ax[0].hist(TRUE_QUALITY[~WOULD_BREAK], bins, alpha=.6, label="safe change"); ax[0].hist(TRUE_QUALITY[WOULD_BREAK], bins, alpha=.6, label="would cause an incident")
    ax[0].set_title("The TRUTH (nobody can see this)"); ax[0].set_xlabel("real quality"); ax[0].legend()
    s = gate_scores(1)
    ax[1].hist(s[~WOULD_BREAK], bins, alpha=.6); ax[1].hist(s[WOULD_BREAK], bins, alpha=.6)
    ax[1].set_title("What the CI gate SEES (eval score, 1 run)"); ax[1].set_xlabel("eval score")
    plt.tight_layout(); plt.show()
    say(f"With no gate, **{WOULD_BREAK.mean():.1%} of deployments would fail**: that's the DORA change-failure-rate with no gate. "
        "On the right, the two colours **overlap** because the eval score is noisy. Any threshold will make some mistakes.")


# ----------------------------------------------------------------- Step 2
def try_threshold(threshold=0.80, trials=1):
    m = _metrics(threshold, gate_scores(trials))
    display(pd.DataFrame([{"Gate threshold": threshold, "Changes shipped": m["shipped"], "Caused incidents": m["incidents"],
                           "Change-failure-rate (CFR)": f"{m['CFR']:.1%}", "Good changes blocked": m["good blocked"],
                           "False-block rate": f"{m['false-block rate']:.0%}"}]))
    say(f"At threshold **{threshold}**: {m['incidents']} incidents (CFR {m['CFR']:.1%}) and **{m['good blocked']} good changes blocked** "
        f"({m['false-block rate']:.0%} of all good work waited or got reworked).")


def tradeoff_chart(trials=1):
    df = pd.DataFrame([_metrics(t, gate_scores(trials)) for t in THRESHOLDS])
    plt.plot(df.threshold, df.CFR * 100, label="CFR % (bad changes that shipped)  → Support is unhappy")
    plt.plot(df.threshold, df["false-block rate"] * 100, label="False-block % (good changes stopped) → Developers are unhappy")
    plt.axhspan(0, 15, color="green", alpha=.07, label="≈0–15% CFR band reported by strong DORA performers")
    plt.xlabel("gate threshold (stricter →)"); plt.ylabel("%"); plt.title(f"Moving the threshold trades one mistake for the other ({trials} run per test)")
    plt.legend(fontsize=8); plt.show()
    say("Stricter gate = fewer incidents but more good work blocked. **The threshold alone can't make both teams happy.**")


# ----------------------------------------------------------------- Step 3
def best_threshold(cost_incident=25_000, cost_false_block=1_500, trials=1):
    _best(cost_incident, cost_false_block, trials, show=True)


def _best(cost_incident=25_000, cost_false_block=1_500, trials=1, show=True):
    df = pd.DataFrame([_metrics(t, gate_scores(trials)) for t in THRESHOLDS])
    df["total cost"] = df.incidents * cost_incident + df["good blocked"] * cost_false_block
    b = df.loc[df["total cost"].idxmin()]
    if show:
        plt.plot(df.threshold, df["total cost"] / 1000); plt.axvline(b.threshold, ls="--", c="r")
        plt.xlabel("gate threshold"); plt.ylabel("total cost over 600 changes ($ thousands)")
        plt.title("Total cost = incidents × incident cost + blocked changes × delay cost"); plt.show()
        say(f"**Cheapest threshold: {b.threshold:.2f}** → CFR **{b.CFR:.1%}**, good changes blocked **{b['false-block rate']:.0%}**, "
            f"total cost **${b['total cost']:,.0f}**.")
    return b


# ----------------------------------------------------------------- Step 4
def more_runs_vs_stricter():
    for trials in [1, 3, 5, 20]:
        df = pd.DataFrame([_metrics(t, gate_scores(trials)) for t in THRESHOLDS])
        plt.plot(df["false-block rate"] * 100, df.CFR * 100, "o-", ms=3, label=f"{trials} run(s) per test")
    plt.xlabel("good changes blocked (%)"); plt.ylabel("bad changes shipped, CFR (%)")
    plt.title("Each line = every possible threshold. Closer to the corner = better"); plt.legend(); plt.show()
    rows = []
    for trials in [1, 3, 5, 20]:
        b = _best(trials=trials, show=False)
        rows.append({"Runs per test": trials, "Best threshold": b.threshold, "CFR": f"{b.CFR:.1%}",
                     "Good changes blocked": f"{b['false-block rate']:.0%}", "Total cost": f"${b['total cost']:,.0f}",
                     "Extra CI time per change": f"+{1.5 * (trials - 1):.0f} min"})
    display(pd.DataFrame(rows))
    say("More runs per test **moves the whole line toward the corner**, so fewer incidents *and* fewer blocked changes. "
        "A stricter threshold only slides you along the same line. **Fix the noise before you argue about the threshold.**")


# ----------------------------------------------------------------- Step 5
def boiling_frog(delta=0.02, floor=0.85):
    r = np.random.default_rng(3)
    true = 0.93 - 0.006 * np.arange(25)
    measured = true + r.normal(0, 0.003, 25)
    base, rows = measured[0], []
    for i in range(1, 25):
        rel = measured[i] >= base - delta
        if rel: base = measured[i]
        rows.append({"Change #": i, "Quality": round(true[i], 3),
                     "'No worse than last version' gate": "pass" if rel else "BLOCK",
                     "'Never below 85%' gate": "pass" if measured[i] >= floor else "BLOCK"})
    df = pd.DataFrame(rows)
    plt.plot(df["Change #"], df.Quality * 100, "o-"); plt.axhline(floor * 100, c="r", ls="--", label="fixed floor 85%")
    plt.ylabel("quality %"); plt.xlabel("change #"); plt.title("25 small changes, each 0.6 points worse than the last"); plt.legend(); plt.show()
    display(df.tail(6))
    rb, ab = (df.iloc[:, 2] == "BLOCK").sum(), (df.iloc[:, 3] == "BLOCK").sum()
    say(f"The 'no worse than last time' gate blocked **{rb}** changes while quality slid from 93% to 79%. "
        f"The fixed floor blocked **{ab}**. **Use both**: the relative gate catches sudden drops, the floor stops slow drift.")


# ----------------------------------------------------------------- Step 6
TOPOLOGIES = {
    "Trunk-based + feature flags":  dict(age=0.3, batch=1,  flags=True,  how="tiny changes merged daily; bad feature switched off with a flag"),
    "Short-lived branches":         dict(age=2.0, batch=4,  flags=False, how="branches live ~2 days; a few changes per release"),
    "Long-lived feature branches":  dict(age=10,  batch=15, flags=False, how="branches live ~2 weeks; big merges"),
    "Release branch + code freeze": dict(age=14,  batch=40, flags=False, how="everything bundled into one big release"),
}


def topology_comparison(team_size=8, changes_per_dev_per_week=5):
    r = np.random.default_rng(0)
    rows = []
    for name, c in TOPOLOGIES.items():
        merges = team_size * changes_per_dev_per_week * 26
        concurrent = team_size * min(1, c["age"] / 2) + 1
        conflict_hours = merges * (1 - np.exp(-0.03 * c["age"] * concurrent)) * 1.75     # avg 1.75 h per conflict
        find = 10 + 15 * np.log2(c["batch"] + 1)
        if c["flags"]:
            safe = find + 2
        else:
            safe = find + 25 + 60 * (1 - np.exp(-0.05 * c["age"] * c["batch"] / 4)) + 20 * np.log2(c["batch"] + 1)
        rows.append({"How the team works": name, "In plain words": c["how"],
                     "Hours lost to merge conflicts (6 months)": round(conflict_hours),
                     "Minutes from alarm to safe state": round(safe),
                     "Innocent changes rolled back with the bad one": c["batch"] - 1 if not c["flags"] else 0})
    df = pd.DataFrame(rows)
    display(df)
    plt.barh(df["How the team works"], df["Minutes from alarm to safe state"]); plt.xlabel("minutes from alarm to safe state")
    plt.title("How fast can you undo a bad change?"); plt.gca().invert_yaxis(); plt.show()
    say("When undoing takes **minutes and affects nobody else**, people decide to STOP early. When it takes **hours and rolls back 39 colleagues' work**, "
        "people hesitate and escalate, and the release gets stuck (a *frozen window*). **How you branch decides how fast you can decide.**")
