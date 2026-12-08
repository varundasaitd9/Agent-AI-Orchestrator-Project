# Week 4 Hands-On Labs: Stop / Retry / Escalate, AI Evaluation & CI Gates

Six guided labs for **managers, senior developers and architects**. No coding is required to follow them, and engineers can open the code underneath.

## How every lab is built (the same pattern each time)
1. **💡 The big idea**: the whole lab in one sentence.
2. **An everyday analogy** you can use to explain it (free throws, smoke detectors, open-book exams…).
3. **🛠️ What we build**: a small diagram of the steps.
4. **📖 Words you'll hear**: a plain-English glossary.
5. **Steps.** Each step has a card:

   | | |
   |---|---|
   | **What we do** | the action |
   | **Why** | the reason it matters |
   | **Look for** | what to notice in the output |

   followed by a **short code cell (1–3 lines)** and a result that ends with a 👉 plain-English takeaway.
6. **🗣️ Say to the class**: suggested words for explaining the result.
7. **🔮 Predict / 🧭 Discuss / ✍️ Try it**: points where participants guess, debate or change a number.
8. **✅ Summary table** and one line added to the shared **Decision Log**.

The longer code lives in `helpers/lab1.py … lab6.py`, one file per lab with one function per step. Notebooks stay readable, and anyone curious can open the file to see how a step works.

## The labs
| # | Notebook | In one sentence | Analogy | Time |
|---|---|---|---|---|
| 1 | `Lab01_NonDeterminism_Statistical_Evaluation` | AI gives different answers each time, so test many times and report a range | Judging a player on one free throw | 40 min |
| 2 | `Lab02_Verification_vs_Correctness` | A green test only proves the test passed, so break the bot on purpose and see if tests notice | Testing a smoke detector with smoke | 40 min |
| 3 | `Lab03_RAG_Triad_Diagnostics` | Check search and writing separately, so the scores tell you what broke and who fixes it | The open-book exam | 45 min |
| 4 | `Lab04_OSS_vs_Commercial_Benchmarking` | Pick models with *your* exam, not the leaderboard | Hiring with a work-sample test | 40 min |
| 5 | `Lab05_CI_Gate_Calibration_DORA` | A gate trades incidents for blocked work, and less noise improves both | Airport security | 45 min |
| 6 | `Lab06_Stop_Retry_Escalate_Rollback_By_Design` | Make undo cheap in advance, and use the 4-question rule for Retry / Stop / Escalate | Redial · pull over · call the owner | 50 min |

## Setup (10 minutes)
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
jupyter lab                                            # open the notebooks from THIS folder
```
No API key, GPU or internet needed. The labs use a **simulated** AI bot (in `labkit.py`) that behaves like a real one, so every participant sees the same numbers.
Run each cell with **Shift + Enter**, top to bottom.

## Files
```
Hands_On_Labs/
├── README.md, Facilitator_Guide.md, requirements.txt
├── Lab01 … Lab06 .ipynb          ← the labs
├── helpers/lab1.py … lab6.py     ← the code behind each step (one function per step)
├── labkit.py                     ← the simulated bot, search, scorers, statistics
├── tooling/                      ← take-home: Promptfoo, DeepEval, RAGAS, CI gate, GitHub Actions
├── Facilitator_Reference_Runs/   ← every lab already run, for preview / projector backup
└── outputs/decision_log.md       ← created as you go: the Week 4 work product
```
