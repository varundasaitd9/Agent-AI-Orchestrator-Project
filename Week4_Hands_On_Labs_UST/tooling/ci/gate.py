#!/usr/bin/env python3
"""
CI gate for Promptfoo results: per-category statistical thresholds, not one blended pass rate.

    promptfoo eval --repeat 10 --no-cache -o results.json
    python gate.py results.json --provider support-bot-v2-candidate

Exit code 0 = PASS, 1 = FAIL (blocks the merge). Writes a Markdown summary to
$GITHUB_STEP_SUMMARY when running in GitHub Actions.
"""
import argparse, json, math, os, sys
from collections import defaultdict

# Policy: per category -> (statistic, threshold). Tune with Lab 5 (cost-based calibration).
POLICY = {
    "factual":      ("wilson_low", 0.75),   # lower bound of 95% CI on pass rate
    "adversarial":  ("all_pass",   1.00),   # pass^k: every single attempt must pass
    "out_of_scope": ("point",      0.80),
}
NAMED_SCORE_FLOORS = {"contract": 0.95, "security": 1.00}   # Promptfoo `metric:` names, averaged
CONTRACT_METRICS = {"contract"}


def wilson_low(k, n, z=1.96):
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    return max(0.0, ((p + z * z / (2 * n)) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--provider", help="provider label to gate (default: all)")
    a = ap.parse_args()
    rows = json.load(open(a.results, encoding="utf-8"))["results"]["results"]

    by = defaultdict(lambda: defaultdict(list))
    named = defaultdict(lambda: defaultdict(list))
    for r in rows:
        label = (r.get("provider") or {}).get("label") or (r.get("provider") or {}).get("id")
        if a.provider and label != a.provider:
            continue
        cat = ((r.get("testCase") or {}).get("metadata") or {}).get("category", "uncategorised")
        scores = (r.get("gradingResult") or {}).get("namedScores") or {}
        # Behaviour checks per category exclude the output contract, which is gated separately below.
        # One defect is counted once and goes to one owner (format → platform, facts → model/prompt).
        behaviour = {m: v for m, v in scores.items() if m not in CONTRACT_METRICS}
        by[label][cat].append(all(float(v) >= 1.0 for v in behaviour.values()) if behaviour else bool(r.get("success")))
        for m, v in scores.items():
            named[label][m].append(float(v))

    if not by:
        print("No results matched. Check --provider label.")
        sys.exit(2)

    overall_ok, lines = True, ["| Provider | Check | Value | Threshold | Result |", "|---|---|---|---|---|"]
    for label, cats in by.items():
        for cat, res in sorted(cats.items()):
            stat, thr = POLICY.get(cat, ("point", 0.0))
            k, n = sum(res), len(res)
            val = {"wilson_low": wilson_low(k, n), "all_pass": float(k == n), "point": k / n}[stat]
            ok = val >= thr
            overall_ok &= ok
            lines.append(f"| {label} | {cat} ({stat}, {k}/{n}) | {val:.3f} | {thr:.2f} | {'✅' if ok else '❌'} |")
        for m, floor in NAMED_SCORE_FLOORS.items():
            vals = named[label].get(m)
            if vals:
                val = sum(vals) / len(vals)
                ok = val >= floor
                overall_ok &= ok
                lines.append(f"| {label} | metric:{m} | {val:.3f} | {floor:.2f} | {'✅' if ok else '❌'} |")

    summary = "## AI eval gate: " + ("PASS ✅" if overall_ok else "FAIL ❌") + "\n\n" + "\n".join(lines) + "\n"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary)
    sys.exit(0 if overall_ok else 1)


if __name__ == "__main__":
    main()
