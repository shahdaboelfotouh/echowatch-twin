#!/usr/bin/env python3
"""
Analyst feedback loop, simulated on FinCo.

Each day the analyst reads the k highest-scored employees (5 a day, the team's budget) and marks each
alert real or benign. A SIMULATED analyst is used: the verdict is the employee-day's label, read only for
days that were alerted, one day at a time, as a real analyst would learn it. (A real analyst also makes
mistakes; --error-rate flips that share of verdicts to test robustness.)

Rule ("cleared, unless it gets worse"): after a benign verdict, that employee is not alerted again for
D days unless their score is higher than on the day that was cleared. Real verdicts change nothing
(the case is open; the person stays alertable).

The output is a new score file: suppressed employee-days keep their order among themselves but drop
below every unsuppressed day, so the team's evaluate.py measures the queue the analyst would really see.
D is chosen on April (validation), from D in {7, 14}, against no feedback.

Usage:
    python feedback_sim.py scores.csv --split val --days 7 --out scores_feedback.csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

TEAM = Path(__file__).resolve().parent / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"
SPLITS = {"val": ("2026-04-01", "2026-04-30"), "test": ("2026-05-01", "2026-06-30")}


def simulate(scores, labels, k=5, days=7, error_rate=0.0, seed=42):
    rng = np.random.default_rng(seed)
    d = scores.merge(labels, on=["employee_id", "day"], how="left").fillna({"label": 0})
    d["date"] = pd.to_datetime(d.day)
    cleared = {}                                  # employee -> (until date, cleared score)
    out = []
    for date, g in d.sort_values("date").groupby("date", sort=True):
        g = g.copy()
        sup = np.array([e in cleared and date <= cleared[e][0] and s <= cleared[e][1]
                        for e, s in zip(g.employee_id, g.score)])
        g["suppressed"] = sup
        free = g[~sup].nlargest(k, "score")
        for e, s, y in zip(free.employee_id, free.score, free.label):
            verdict_real = bool(y) != (rng.random() < error_rate)
            if not verdict_real:
                cleared[e] = (date + pd.Timedelta(days=days), s)
        out.append(g)
    g = pd.concat(out)
    lo = g.score.min() - 1.0
    g["score_fb"] = np.where(g.suppressed, lo - (g.score.max() - g.score), g.score)   # below all free days
    return g


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scores")
    p.add_argument("--split", required=True, choices=list(SPLITS))
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--error-rate", type=float, default=0.0)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    lo, hi = SPLITS[a.split]
    lab = pd.read_csv(TEAM / "features" / "user_day.csv", usecols=["employee_id", "day", "label"])
    lab = lab[(lab.day >= lo) & (lab.day <= hi)]
    s = pd.read_csv(a.scores, dtype={"employee_id": str, "day": str})
    g = simulate(s, lab, a.k, a.days, a.error_rate)
    g[["employee_id", "day"]].assign(score=g.score_fb.round(6)).to_csv(a.out, index=False)
    print(f"{a.split}: {int(g.suppressed.sum())} employee-days held back after a benign verdict -> {a.out}")


if __name__ == "__main__":
    main()
