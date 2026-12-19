#!/usr/bin/env python3
"""
Compare pipeline variants (e.g. v1 vs v2) on the validation AND test periods, with
user-level bootstrap confidence intervals, plus a PAIRED bootstrap of the difference
between the first two variants (the same resampled users score both, so the shared
luck of which insiders happen to be in the sample cancels out).

All variants must use three_way_split, so the periods are the same. Decisions about
which variant to keep are made on the validation rows; test rows are reported once.

Methods compared per variant: the twin alone, twin + method A "split" budget, and
(v2 with volume) twin + A + C "split3". combine.py picks one of them on validation.

Usage:
    python compare.py --dirs outputs/fintech_v1_3way outputs/fintech_v2 --names v1 v2 \\
                      --out outputs/fintech_v2/comparison.csv
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

import config as C
from combine import priority_rank, split3_budget, split_budget
from temporal import add_temporal_scores

QUEUE_OF = {"split": "twin + A split", "split3": "twin + A + C split3"}   # combine.py name -> method here
METRICS = ("insiders_caught_share", "recall_at_budget", "precision_at_budget", "average_precision")


def load(d):
    s = add_temporal_scores(pd.read_csv(Path(d) / "scores.csv.gz", parse_dates=["day"]))
    lab = pd.read_csv(Path(d) / "labels.csv", parse_dates=["day"])
    s = s.merge(lab[["user", "day"]].assign(y=1), on=["user", "day"], how="left").fillna({"y": 0})
    return s.astype({"y": int}).sort_values(["user", "day"]).reset_index(drop=True)


def queues(s, period):
    """(period rows, {method: (flags, ranking score)}) at the alert budget."""
    t = s[s["split"] == period].reset_index(drop=True)
    k = max(1, math.ceil(C.ALERT_BUDGET * len(t)))
    tie = np.random.default_rng(C.RANDOM_SEED).random(len(t))
    out = {"twin": (priority_rank(t["twin_score"].values, tie) <= k, t["twin_score"].values)}
    flag, score = split_budget(t, k, tie)
    out["twin + A split"] = (flag, score)
    if "volume_score" in t:
        out["twin + A + C split3"] = split3_budget(t, k, tie)
    return t, out


def per_user(t, flag):
    g = pd.DataFrame({"user": t["user"], "y": t["y"], "f": flag, "tp": flag & (t["y"] == 1)}).groupby("user")
    return g.agg(pos=("y", "sum"), n_flag=("f", "sum"), tp=("tp", "sum"))


def stats(pu, draw, y, s, idx_of):
    p = pu.iloc[draw]
    ins = (p["pos"] > 0).sum()
    if ins == 0:
        return None
    idx = np.concatenate([idx_of[u] for u in p.index])
    return {"insiders_caught_share": ((p["tp"] > 0).sum()) / ins,
            "recall_at_budget": p["tp"].sum() / p["pos"].sum(),
            "precision_at_budget": p["tp"].sum() / max(1, p["n_flag"].sum()),
            "average_precision": average_precision_score(y[idx], s[idx])}


def main(dirs, names, out):
    names = names or [Path(d).name for d in dirs]
    data = {n: load(d) for n, d in zip(names, dirs)}
    rows, diffs = [], []
    a = (1 - C.CI_LEVEL) / 2
    for period in ("val", "test"):
        prepared = {}
        for n, s in data.items():
            if period not in set(s["split"]):
                raise SystemExit(f"{n} has no {period} period - run it with --improvements including three_way_split")
            t, q = queues(s, period)
            prepared[n] = (t, q)
        users = sorted(set.intersection(*[set(t["user"]) for t, _ in prepared.values()]))
        rng = np.random.default_rng(C.RANDOM_SEED)
        draws = [rng.integers(0, len(users), len(users)) for _ in range(C.BOOTSTRAP_REPS)]
        boot = {}
        for n, (t, q) in prepared.items():
            t = t[t["user"].isin(users)].reset_index(drop=True)
            idx_of = {u: g.index.values for u, g in t.groupby("user")}
            for m, (flag, score) in q.items():
                keep = prepared[n][0]["user"].isin(users).values
                f, sc = flag[keep], score[keep]
                pu = per_user(t, f).reindex(users)
                full = stats(pu, np.arange(len(users)), t["y"].values, sc, idx_of)
                bs = [stats(pu, d, t["y"].values, sc, idx_of) for d in draws]
                bs = pd.DataFrame([b for b in bs if b is not None])
                boot[(n, m)] = bs
                ins = int((pu["pos"] > 0).sum())
                rows.append({"period": period, "variant": n, "method": m,
                             "insiders_caught": f"{int((pu['tp'] > 0).sum())}/{ins}",
                             **{k: round(full[k], 4) if full else None for k in METRICS},
                             **{k + "_ci": (f"{bs[k].quantile(a):.3f}-{bs[k].quantile(1 - a):.3f}" if len(bs) else "-")
                                for k in METRICS}})
        if len(names) >= 2:
            for m in set(prepared[names[0]][1]) & set(prepared[names[1]][1]):
                b0, b1 = boot[(names[0], m)], boot[(names[1], m)]
                if not len(b0) or len(b0) != len(b1):
                    continue
                for k in ("insiders_caught_share", "average_precision"):
                    d = b1[k].values - b0[k].values
                    diffs.append({"period": period, "method": m, "metric": k,
                                  "difference": f"{names[1]} - {names[0]}",
                                  "mean": round(float(d.mean()), 4),
                                  "ci": f"{np.quantile(d, a):+.3f} to {np.quantile(d, 1 - a):+.3f}",
                                  "share_of_resamples_better": round(float((d > 0).mean()), 3)})
            # the queue each variant would actually run: the combination combine.py chose on validation
            chosen = {n: QUEUE_OF.get(json.loads((Path(d) / "combo_choice.json").read_text())["chosen"])
                      for n, d in zip(names, dirs) if (Path(d) / "combo_choice.json").exists()}
            if names[0] in chosen and chosen[names[0]]:
                for n in names[1:]:
                    if not chosen.get(n):
                        continue
                    b0, b1 = boot[(names[0], chosen[names[0]])], boot[(n, chosen[n])]
                    if not len(b0) or len(b0) != len(b1):
                        continue
                    for k in ("insiders_caught_share", "recall_at_budget", "average_precision"):
                        d = b1[k].values - b0[k].values
                        diffs.append({"period": period, "method": f"chosen: {chosen[n]} vs {chosen[names[0]]}",
                                      "metric": k, "difference": f"{n} - {names[0]}",
                                      "mean": round(float(d.mean()), 4),
                                      "ci": f"{np.quantile(d, a):+.3f} to {np.quantile(d, 1 - a):+.3f}",
                                      "share_of_resamples_better": round(float((d > 0).mean()), 3)})
    table, dt = pd.DataFrame(rows), pd.DataFrame(diffs)
    pd.set_option("display.width", 250)
    print(f"Alert budget {C.ALERT_BUDGET:.1%}; {int(C.CI_LEVEL * 100)}% CIs from {C.BOOTSTRAP_REPS} user-level bootstrap resamples")
    print(table[["period", "variant", "method", "insiders_caught", "insiders_caught_share_ci", "recall_at_budget",
                 "precision_at_budget", "average_precision", "average_precision_ci"]].to_string(index=False))
    if len(dt):
        print("\nPaired difference (same resampled users for both variants):")
        print(dt.to_string(index=False))
    if out:
        table.to_csv(out, index=False)
        dt.to_csv(str(out).replace(".csv", "_paired_diff.csv"), index=False)
    return table, dt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--dirs", nargs="+", required=True)
    p.add_argument("--names", nargs="+", default=None)
    p.add_argument("--out", default=None)
    a = p.parse_args()
    main(a.dirs, a.names, a.out)
