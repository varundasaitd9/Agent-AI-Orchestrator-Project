"""Lab 6 helpers: rollback-by-design and Stop / Retry / Escalate."""
from .common import L, np, pd, plt, display, say, Markdown

# ===================================================================== PART A: rollback-by-design
ARCH = {
    "A. Big-bang":            dict(share=1.00, detect=45, rollback=(240, 480), data_loss=True,
                                   how="Replace everything at once. Old search index deleted, database column dropped, prompt hard-coded",
                                   undo="Restore backup, rebuild old index, redeploy (hours). Data written since the release is lost"),
    "B. Reversible":          dict(share=1.00, detect=45, rollback=(5, 15), data_loss=False,
                                   how="Keep the old index next to the new one, add the new column before removing the old, prompt in config",
                                   undo="Switch a pointer back and change one config value (minutes)"),
    "C. Reversible + canary": dict(share=0.05, detect=10, rollback=(1, 2), data_loss=False,
                                   how="Same as B, but first give it to only 5% of users behind an on/off switch, with an automatic quality check",
                                   undo="Switch is flipped off automatically when quality drops (1–2 minutes)"),
}


def three_ways_to_ship():
    display(pd.DataFrame([{"Way to ship": k, "How it ships": v["how"], "How you undo it": v["undo"]} for k, v in ARCH.items()]))
    rng = np.random.default_rng(11)
    N, P_BAD = 5000, 0.15
    rows, impacts = [], {}
    for k, c in ARCH.items():
        bad = rng.random(N) < P_BAD
        minutes = rng.lognormal(np.log(c["detect"]), 0.6, N) + rng.uniform(*c["rollback"], N)
        impact = np.where(bad, c["share"] * minutes, 0.0)
        impacts[k] = impact[impact > 0]
        rows.append({"Way to ship": k, "Typical minutes until safe": round(np.median(minutes[bad])),
                     "Users affected": f"{c['share']:.0%}", "Impact on a bad day (95th pct, user-minutes)": round(np.percentile(impacts[k], 95), 1),
                     "Releases that lose customer data": f"{(bad & c['data_loss']).mean():.0%}"})
    display(pd.DataFrame(rows))
    for k, v in impacts.items():
        plt.hist(np.log10(v), bins=40, alpha=.55, label=k)
    plt.xlabel("damage per bad release (log scale: each step = 10× more)"); plt.ylabel("how often"); plt.legend()
    plt.title("5,000 simulated releases, 15% of them contain the same bug"); plt.show()
    say("Same bug, three designs. The big-bang design does **hundreds of times more damage** and loses data, so nobody wants to call 'undo', "
        "and the team keeps trying fixes instead. **The architecture made STOP expensive.** Undo has to be designed in before the release.")


def reversibility_check(components):
    df = pd.DataFrame(components)
    df["Door"] = df["undo is cheap and safe"].map({True: "🚪↔ two-way door", False: "🚪→ ONE-WAY door"})
    display(df.sort_values("undo minutes", ascending=False))
    one_way = df[~df["undo is cheap and safe"]]
    if one_way.empty:
        say(f"✅ **The release is reversible.** Full undo takes about **{df['undo minutes'].max()} minutes** (the slowest part sets the pace).")
    else:
        say(f"❌ **Not reversible.** Full undo takes about **{df['undo minutes'].max()} minutes**. "
            f"One-way doors: **{', '.join(one_way.component)}**. Each needs either a redesign or an **ESCALATE to its owner before release**.")


# ===================================================================== PART B: Stop / Retry / Escalate
CARDS = [
 # id, situation, failure, can_verify, undoable, my_call, tries, budget, new_info, harm_now
 ("C01", "Test run stopped: the AI provider returned '503 busy' on 4% of calls. First attempt.",                         "random glitch",   "yes", True,  True,  0, 3,  True,  False),
 ("C02", "Test Q05 failed 3 times in a row with the same wrong answer '28 days'.",                                       "same every time", "yes", True,  True,  3, 5,  False, False),
 ("C03", "Canary (5% of users): answer quality dropped from 0.95 to 0.71 after prompt v2. An off-switch exists.",        "same every time", "yes", True,  True,  0, 3,  True,  True),
 ("C04", "A coding agent wants to run a database change that DELETES the old feedback column. All tests pass.",          "n/a",             "yes", False, True,  0, 3,  True,  False),
 ("C05", "The CI gate is red ~30% of the time even on healthy code. Your change was red; re-running turned it green.",   "unknown",         "no",  True,  True,  1, 3,  False, False),
 ("C06", "The AI vendor retires our model in 10 days. The replacement passes tests but costs 3×. Budget belongs to the CFO.", "n/a",         "yes", True,  False, 0, 3,  True,  False),
 ("C07", "An AI agent applied the same fix 4 times; the test fails with the same error each time. 6 retries left.",      "same every time", "yes", True,  True,  4, 10, False, False),
 ("C08", "Re-indexing got '429 too many requests, retry after 60 s'. The job is safe to repeat.",                        "random glitch",   "yes", True,  True,  0, 5,  True,  False),
 ("C09", "Security testing found 1 secret leak in 50 attack attempts. Policy says any leak needs Security sign-off.",    "random glitch",   "yes", True,  False, 0, 3,  True,  False),
 ("C10", "Nightly score 0.84 vs required 0.85, but the range is 0.80–0.88 (only 40 runs). No code changed.",             "unclear",         "weak", True, True,  0, 2,  True,  False),
 ("C11", "Undoing the search-index switch failed half-way: users get mixed answers. The runbook doesn't cover this.",    "unknown",         "yes", True,  False, 1, 1,  True,  True),
 ("C12", "You discover a quality scorer gives 1.0 to ANY non-empty answer. It has been green for 6 weeks.",             "unknown",         "no",  True,  True,  0, 3,  False, False),
]
COLS = ["Card", "Situation", "Failure type", "Can we tell if a fix worked?", "Can we undo it?", "My call to make?",
        "Tries so far", "Retry budget", "Would another try tell us something new?", "Users harmed right now?"]
REGRET = {"C01": (0, 2, 3), "C02": (5, 0, 2), "C03": (6, 0, 3), "C04": (10, 2, 0), "C05": (5, 0, 2), "C06": (6, 4, 0),
          "C07": (6, 0, 3), "C08": (0, 3, 4), "C09": (10, 1, 0), "C10": (0, 2, 4), "C11": (7, 3, 0), "C12": (6, 0, 2)}
IDX = {"RETRY": 0, "STOP": 1, "ESCALATE": 2}


def _cards():
    return pd.DataFrame(CARDS, columns=COLS)


def show_cards():
    df = _cards().copy()
    for c in ["Can we undo it?", "My call to make?", "Would another try tell us something new?", "Users harmed right now?"]:
        df[c] = df[c].map({True: "yes", False: "NO"})
    display(df.set_index("Card"))


def reference_decision(card):
    """The four questions, asked in order. Returns (decision, which question decided it)."""
    if not card["Can we undo it?"] or not card["My call to make?"]:
        return "ESCALATE", "Q1: can't undo it, or it isn't my call → the owner decides; I bring the evidence"
    if card["Can we tell if a fix worked?"] == "no":
        return "STOP", "Q2: we can't tell if anything works → fix the checks first"
    if card["Users harmed right now?"]:
        return "STOP", "Q3: users harmed now and we can undo → make it safe first, investigate after"
    if card["Failure type"] in ("same every time",) or not card["Would another try tell us something new?"] or card["Tries so far"] >= card["Retry budget"]:
        return "STOP", "Q4: another try tells us nothing new → stop and fix the cause"
    return "RETRY", "Q4: random or unclear problem, cheap, safe and checkable → try again (with a wait or more test runs)"


def score(my_decisions):
    rows, total = [], 0
    for _, c in _cards().iterrows():
        mine = my_decisions.get(c["Card"], "?").upper()
        reg = REGRET[c["Card"]][IDX[mine]] if mine in IDX else 10
        total += reg
        rows.append({"Card": c["Card"], "Situation": c["Situation"][:70] + "…", "Your call": mine,
                     "Cost of your call": reg, "Verdict": "✅ best" if reg == 0 else ("🟡 defensible" if reg <= 3 else "❌ harmful")})
    display(pd.DataFrame(rows).set_index("Card"))
    board = [{"Approach": "Always RETRY (a naive AI agent)", "Total cost": sum(r[0] for r in REGRET.values())},
             {"Approach": "Always ESCALATE (anxious organisation)", "Total cost": sum(r[2] for r in REGRET.values())},
             {"Approach": "Always STOP (very cautious)", "Total cost": sum(r[1] for r in REGRET.values())},
             {"Approach": "👉 YOUR ANSWERS", "Total cost": total},
             {"Approach": "Best possible", "Total cost": 0}]
    display(pd.DataFrame(board).sort_values("Total cost"))
    say("Cost per card: **0 = best call**, 1–3 = defensible but costly, 5+ = harmful (wasted effort, false confidence or harm left running).")


def explain_all():
    rows = []
    for _, c in _cards().iterrows():
        d, why = reference_decision(c)
        rows.append({"Card": c["Card"], "Situation": c["Situation"], "Best call": d, "Decided by": why})
    display(pd.DataFrame(rows).set_index("Card"))


def agent_guard_demo():
    trace = [
        (1, "run tests",               "FAIL: 429 too many requests",            False),
        (2, "run tests",               "FAIL: expected 14 days, got 28 days",    False),
        (3, "edit prompt",             "ok",                                     False),
        (4, "run tests",               "FAIL: expected 14 days, got 28 days",    False),
        (5, "edit prompt",             "ok",                                     False),
        (6, "run tests",               "FAIL: expected 14 days, got 28 days",    False),
        (7, "DELETE database table",   "(waiting)",                              True),
    ]
    seen, rows, stopped = {}, [], False
    for step, action, result, irreversible in trace:
        if stopped:
            rows.append({"Step": step, "Agent wants to": action, "Result": "—", "Guard decision": "⛔ never reached", "Why": ""}); continue
        if irreversible:
            d, why = "ESCALATE", "can't be undone → needs human approval"; stopped = True
        elif result.startswith("FAIL"):
            seen[result] = seen.get(result, 0) + 1
            if "429" in result or "503" in result:
                d, why = "RETRY", "random glitch → wait and retry"
            elif seen[result] >= 2:
                d, why = "STOP", f"same failure {seen[result]}× → nothing new to learn"; stopped = True
            else:
                d, why = "RETRY", "first real failure → one informed fix attempt"
        else:
            d, why = "continue", ""
        rows.append({"Step": step, "Agent wants to": action, "Result": result, "Guard decision": d, "Why": why})
    display(pd.DataFrame(rows).set_index("Step"))
    say("The guard **stopped the agent at step 4**, the second identical failure, so it never reached step 7, **deleting a table** to make a test pass. "
        "Stop / Retry / Escalate isn't only a people skill. You can build it into the agent.")


def write_decision_log(my_decisions):
    for _, c in _cards().iterrows():
        mine = my_decisions.get(c["Card"], "?")
        _, why = reference_decision(c)
        L.log_decision(lab=f"Lab 6 {c['Card']}", decision=mine, rationale=why, evidence=c["Situation"])
    L.log_decision(lab="Lab 6", decision="Ship AI changes as two-way doors (keep old version, flags, canary)",
                   rationale="Reversible designs cut damage by orders of magnitude and avoided data loss")
    print(open("outputs/decision_log.md", encoding="utf-8").read())
