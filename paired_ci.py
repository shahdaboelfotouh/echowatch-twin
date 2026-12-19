#!/usr/bin/env python3
"""
Paired confidence intervals between pipeline runs on the same dataset (CERT r4.2 or SandboxPay).

Each run's test-period twin_score (or another score column) sets its alerts once: the top ALERT_BUDGET of
test person-days. Users are then resampled with replacement; every run is measured on the same resample.
Reported: average precision and insider-day recall at the budget per run, and paired differences.

Usage:
    python paired_ci.py --dataset cert outputs/r4.2_v2lite outputs/r4.2_v3 outputs/r4.2_v4 [--col twin_score]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

import config as C


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("runs", nargs="+")
    p.add_argument("--col", default="twin_score")
    p.add_argument("--reps", type=int, default=1000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default=None)
    a = p.parse_args()
    base = None
    S, A = {}, {}
    for r in a.runs:
        s = pd.read_csv(Path(r) / "scores.csv.gz", usecols=["user", "day", "split", a.col], parse_dates=["day"])
        s = s[s.split == "test"][["user", "day", a.col]]
        if base is None:
            lab = pd.read_csv(Path(r) / "labels.csv", parse_dates=["day"])[["user", "day"]].drop_duplicates()
            base = s[["user", "day"]].merge(lab.assign(y=1), on=["user", "day"], how="left").fillna({"y": 0})
        d = base.merge(s, on=["user", "day"], how="left")
        d[a.col] = d[a.col].fillna(0)
        k = int(np.ceil(C.ALERT_BUDGET * len(d)))
        alert = np.zeros(len(d), bool)
        alert[np.argsort(-d[a.col].values, kind="stable")[:k]] = True
        name = Path(r).name
        S[name], A[name] = d[a.col].values, alert
    y = base.y.values
    groups = pd.Series(np.arange(len(base))).groupby(base.user.values).apply(np.array)
    ids = groups.index.values
    rng = np.random.default_rng(a.seed)

    def m(idx):
        yy = y[idx]
        return {n: (average_precision_score(yy, S[n][idx]), A[n][idx][yy == 1].mean()) for n in S} if yy.sum() else None

    point = m(np.arange(len(y)))
    boots = [b for b in (m(np.concatenate(groups.loc[rng.choice(ids, len(ids))].values)) for _ in range(a.reps)) if b]
    names = list(S)
    L = [f"# {C.DATASET} test, {a.col}: paired bootstrap over users ({len(boots)} resamples, top "
         f"{C.ALERT_BUDGET:.0%})", "", "| Run | AP | 95% interval | Insider-day recall | 95% interval |",
         "|---|---|---|---|---|"]
    for n in names:
        ap = [b[n][0] for b in boots]; rc = [b[n][1] for b in boots]
        L.append(f"| {n} | {point[n][0]:.3f} | {np.quantile(ap, .025):.3f} - {np.quantile(ap, .975):.3f} | "
                 f"{point[n][1]:.1%} | {np.quantile(rc, .025):.1%} - {np.quantile(rc, .975):.1%} |")
    L += ["", "| Comparison | AP difference | 95% interval | later better in | Recall difference | 95% interval |",
          "|---|---|---|---|---|---|"]
    for x, z in zip(names[1:], names[:-1]):
        da = np.array([b[x][0] - b[z][0] for b in boots]); dr = np.array([b[x][1] - b[z][1] for b in boots])
        L.append(f"| {x} vs {z} | {point[x][0] - point[z][0]:+.3f} | {np.quantile(da, .025):+.3f} to "
                 f"{np.quantile(da, .975):+.3f} | {(da > 0).mean():.0%} | {point[x][1] - point[z][1]:+.1%} | "
                 f"{np.quantile(dr, .025):+.1%} to {np.quantile(dr, .975):+.1%} |")
    print("\n".join(L))
    if a.out:
        Path(a.out).write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
