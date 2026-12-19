#!/usr/bin/env python3
"""
Confidence intervals for FinCo detector comparisons (paired employee-level bootstrap).

Alerts are fixed once on the full data (the k highest-scored employees of each day, as in the team's
evaluation/evaluate.py). Then employees are resampled with replacement N times; every detector is
measured on the SAME resample, so differences between detectors are paired. An employee is the
resampling unit because one person's days are not independent of each other.

Reported per detector: PR-AUC and recall of attack days at k alerts a day, with 95% intervals,
and for each pair: the difference, its 95% interval, and the share of resamples in which the first
detector is better.

Usage:
    python finco_ci.py --split test name=path.csv name2=path2.csv ... [--pairs a:b,c:d] [--reps 1000]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

TEAM = Path(__file__).resolve().parent / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"
SPLITS = {"val": ("2026-04-01", "2026-04-30"), "test": ("2026-05-01", "2026-06-30")}


def load(split, files, k):
    lo, hi = SPLITS[split]
    ud = pd.read_csv(TEAM / "features" / "user_day.csv", usecols=["employee_id", "day", "label"])
    ud = ud[(ud.day >= lo) & (ud.day <= hi)].reset_index(drop=True)
    S, A = {}, {}
    for name, path in files.items():
        s = pd.read_csv(path, dtype={"employee_id": str, "day": str})
        d = ud.merge(s[["employee_id", "day", "score"]], on=["employee_id", "day"], how="left")
        d["score"] = d.score.fillna(0.0)
        S[name] = d.score.values
        A[name] = (d.groupby("day").score.rank(ascending=False, method="first") <= k).values
    return ud, S, A


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", help="name=path.csv (employee_id, day, score)")
    p.add_argument("--split", default="test", choices=list(SPLITS))
    p.add_argument("--alerts-per-day", type=int, default=5)
    p.add_argument("--reps", type=int, default=1000)
    p.add_argument("--pairs", default="", help="comma list a:b (difference a - b)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default=None, help="write the tables as markdown to this file")
    a = p.parse_args()
    files = dict(f.split("=", 1) for f in a.files)
    ud, S, A = load(a.split, files, a.alerts_per_day)
    y = ud.label.values
    emp = ud.employee_id.values
    groups = pd.Series(np.arange(len(ud))).groupby(emp).apply(np.array)
    ids = groups.index.values
    rng = np.random.default_rng(a.seed)

    def metrics(idx):
        yy = y[idx]
        if yy.sum() == 0:
            return None
        return {n: (average_precision_score(yy, S[n][idx]), A[n][idx][yy == 1].mean()) for n in S}

    point = metrics(np.arange(len(ud)))
    boots = []
    for _ in range(a.reps):
        pick = rng.choice(ids, size=len(ids), replace=True)
        idx = np.concatenate(groups.loc[pick].values)
        m = metrics(idx)
        if m:
            boots.append(m)
    lines = [f"# FinCo {a.split}: 95% intervals, paired bootstrap over employees ({len(boots)} resamples, "
             f"{a.alerts_per_day} alerts a day)", "",
             "| Detector | PR-AUC | 95% interval | Attack-day recall | 95% interval |", "|---|---|---|---|---|"]
    for n in S:
        ap = np.array([b[n][0] for b in boots]); rc = np.array([b[n][1] for b in boots])
        lines.append(f"| {n} | {point[n][0]:.3f} | {np.quantile(ap, .025):.3f} - {np.quantile(ap, .975):.3f} | "
                     f"{point[n][1]:.1%} | {np.quantile(rc, .025):.1%} - {np.quantile(rc, .975):.1%} |")
    if a.pairs:
        lines += ["", "| Comparison | PR-AUC difference | 95% interval | first better in | "
                      "Recall difference | 95% interval | first better in |", "|---|---|---|---|---|---|---|"]
        for pair in a.pairs.split(","):
            x, z = pair.split(":")
            dap = np.array([b[x][0] - b[z][0] for b in boots]); drc = np.array([b[x][1] - b[z][1] for b in boots])
            lines.append(f"| {x} vs {z} | {point[x][0] - point[z][0]:+.3f} | {np.quantile(dap, .025):+.3f} to "
                         f"{np.quantile(dap, .975):+.3f} | {(dap > 0).mean():.0%} | {point[x][1] - point[z][1]:+.1%} | "
                         f"{np.quantile(drc, .025):+.1%} to {np.quantile(drc, .975):+.1%} | {(drc > 0).mean():.0%} |")
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n")


if __name__ == "__main__":
    main()
