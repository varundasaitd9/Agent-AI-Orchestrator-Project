# Facilitator Guide: Week 4 Hands-On Labs

## 1. Before the session
- [ ] Participants install `requirements.txt` and open Lab 1. The first cell should print **Ready ✓**.
- [ ] **Pair people:** one engineer runs the cells, one manager or architect leads the 🔮 / 🧭 discussions. Swap at each break.
- [ ] Open `Facilitator_Reference_Runs/` to preview every result. They're already run, so you can also project them if a laptop fails.

## 2. How to run each step (same rhythm every time, about 3–5 min per step)
1. **Read the card aloud** (What we do / Why / Look for).
2. If there's a 🔮, **take guesses first** and write them on the board.
3. **Run the cell.** Point at the "Look for" item in the output.
4. **Read the 👉 takeaway**, then use the 🗣️ line in your own words.
5. On a 🧭, **stop for discussion.** This is where managers learn most.

## 3. Explaining each lab in 60 seconds
| Lab | Say this | The one number to remember |
|---|---|---|
| **1 · Testing AI that changes its answers** | "Ask the bot the same question 20 times and you get 11 different outputs, one with a wrong number. One test proves nothing. Test many times, count, and give a range. And a 'sounds similar' score can pass a wrong answer." | One-run comparisons miss a real regression **43%** of the time |
| **2 · Are our tests any good?** | "Our tests were green for six weeks. We built 8 broken bots, and the tests caught only 1. Green didn't mean correct. A good suite catches broken bots *and* stays green on the healthy one." | Old suite caught **1 of 8** |
| **3 · RAG Triad** | "Like an open-book exam: did they open the right page, copy it correctly, answer the question asked? Each failure turns a different score red, which tells us which team fixes it." | Each broken part has a **different fingerprint** |
| **4 · Choosing a model** | "Don't hire on the university ranking, give a work-sample test. The leaderboard #1 model breaks our output format. Choose the **cheapest model that passes our gate** within our data rules." | Leaderboard **#1 → #4** on our exam |
| **5 · Setting the CI gate** | "Like airport security: stricter means fewer incidents but more good work blocked. Business costs choose the threshold, but the real fix is a better scanner: run each test more times." | 1 → 5 runs cuts blocked good changes **42% → 11%** |
| **6 · Undo by design + Stop/Retry/Escalate** | "If undo takes hours and loses data, nobody stops a bad release. Design undo in. Then ask four questions in order: can I undo it and is it my call → can I tell if a fix works → is anyone harmed now → will another try teach me something new?" | Big-bang release: **hundreds of times** more damage than a canary |

## 4. Agendas
**Full (≈ 5 h):** Lab 1 (40) · Lab 2 (40) · break · Lab 3 (45) · Lab 4 (40) · lunch · Lab 5 (45) · Lab 6 (50) · wrap-up (15): each pair reads out one Decision Log line they'd defend to their CTO.
**Short (≈ 3 h):** Lab 1 steps 2, 3, 4, 6 · Lab 2 all · Lab 3 steps 1, 4, 5 · Lab 5 steps 2–4 · Lab 6 steps 3–6.
**Engineers' extra (45 min):** `tooling/README.md` (Promptfoo, DeepEval, RAGAS, GitHub Actions gate).

## 5. Answer keys
**Lab 1 · Step 4 (pass@k or pass^k?)** Code assistant with 5 suggestions → **pass@k** (a human picks) · Customer refund bot → **pass^k** (every reply counts) · 6-step agent → **pass^k** (0.95⁶ ≈ 74%).

**Lab 2 · Step 3 (sort the checks)** valid JSON 🟡 · answer not empty 🔴 · under 400 characters 🟡 · no word 'error' 🔴.

**Lab 3 · Step 5 (mystery bots)** X = **search** (first score collapsed) · Y = **writer off-topic** (only the third score dropped).

**Lab 6 · Step 4 (best calls)**, which reach a total cost of 0:
```python
MY_DECISIONS = {"C01": "RETRY", "C02": "STOP", "C03": "STOP", "C04": "ESCALATE", "C05": "STOP", "C06": "ESCALATE",
                "C07": "STOP", "C08": "RETRY", "C09": "ESCALATE", "C10": "RETRY", "C11": "ESCALATE", "C12": "STOP"}
```
The best 10 minutes of the day is the **ordering** debate in Step 5: why authority and undo come first, and why verification comes before retrying.

## 6. Expected results (default settings)
| Lab · Step | You should see |
|---|---|
| 1 · 2 | 11 different outputs from 20 identical questions, including one "120 requests" (wrong) |
| 1 · 3 | Exact match 50% · Valid JSON 90% · Has fact 95% · Sounds similar 100% (it passes the wrong answer) |
| 1 · 5 | 90% from 10 tests = "somewhere between 60% and 98%"; about 184 runs to prove ≥ 85% |
| 1 · 6 | Single-run comparison says v2 is fine 43% of the time; proper test: v2 is about 8 points worse → block |
| 1 · 7 | v2 fails "factual correct"; **v1 (live) also fails** attacks/unknown questions → escalate |
| 2 · 3 | Old suite: 1 of 8 caught (only the ``` fences) |
| 2 · 4 | Word-for-word suite: 8 of 8 caught **and** healthy bot blocked (false alarm) |
| 2 · 5 | Strong suite: 8 of 8, no false alarm (bot 5 only just caught) |
| 3 · 4 | Search broken: first score ≈ 0.36 · Writer makes things up: second ≈ 0.65 · Off-topic: third ≈ 0.58 |
| 3 · 7 | Scorer caught 66 of 73 wrong answers, no false alarms; misses include "SAML on the **Pro** tier" |
| 4 · 4 | Leaderboard #1 `oss-reasoner-32b` ranks #4 on our exam, valid format 86% |
| 4 · 5 | Retry: valid format 94% → 100%, correctness unchanged |
| 4 · 6–7 | Cheapest passing model: commercial-mini. With the data rule on: **oss-70b (self-hosted)** |
| 5 · 1 | 13.5% of changes would break production with no gate |
| 5 · 3 | Best threshold 0.87: CFR 1.0%, but 42% of good changes blocked |
| 5 · 5 | "No worse than last time" blocked 0 changes over a 14-point slide; the fixed floor caught it |
| 5 · 6 | Alarm → safe: about 27 min (trunk + flags) vs about 282 min (release branch) |
| 6 · 1 | Damage on a bad day: big-bang ≈ 540 vs canary ≈ 1.4; big-bang loses data in 15% of releases |
| 6 · 4 | Starting answers cost 46; always-retry 61; always-stop 17; best 0 |

## 7. Troubleshooting
| Problem | Fix |
|---|---|
| `No module named helpers` / `labkit` | Start Jupyter **from the `Hands_On_Labs` folder** |
| Numbers differ from §6 | A cell ran twice or out of order → *Kernel → Restart & Run All* |
| Tables look cramped | Widen the browser window or zoom out |
