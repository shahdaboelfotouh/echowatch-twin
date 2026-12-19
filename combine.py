#!/usr/bin/env python3
"""
Combine the Digital Twin with temporal method A (unusual-day count) at a fixed
alert budget, without one detector crowding out the other.

  split  half the queue from the twin's ranking, half from method A's ranking
         (merged by alternating, duplicates skipped)
  dedup  rank by max(twin_score, A percentile); a user alerted on any of their
         previous COMBO_DEDUP_WINDOW active days does not take a new slot
  split3 (v2, when scores have volume_score) a third each from the twin, method A and
         method C (anchored volume on exfiltration channels)

Choosing between them uses ONLY the train period and its insiders as a
validation set (rule in config.py). The test period is never looked at here;
scenario_report.py then runs the chosen combination on test once.

Caveat: the twin's models and method A's per-user thresholds were also fitted
on train days, so validation numbers are in-sample and optimistic for BOTH
candidates alike. They are used only to compare the two, not as results.

Usage:
    python combine.py --out-dir outputs/r4.2
Output:
    <out-dir>/combo_choice.json     validation results for both + the choice
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import config as C
from models import percentile_vs
from temporal import add_temporal_scores


def priority_rank(score, tie):
    """1 = highest score; ties broken by the fixed random `tie` array."""
    order = np.lexsort((tie, -np.asarray(score, float)))
    rank = np.empty(len(order), int)
    rank[order] = np.arange(1, len(order) + 1)
    return rank


def split_budget(period, k, tie):
    """Alternate down the twin and method-A rankings, skipping duplicates, until k alerts."""
    rt = priority_rank(period["twin_score"].values, tie)
    ra = priority_rank(period["unusual_count"].values, tie)
    share = C.COMBO_SPLIT_TWIN_SHARE
    # interleave: twin rank r sits at position r/share, A rank r at r/(1-share)
    merged = np.minimum(rt / share, ra / (1 - share))
    score = -merged                                   # higher = earlier in the merged queue
    flag = np.zeros(len(period), bool)
    flag[np.lexsort((tie, merged))[:k]] = True
    return flag, score


def split3_budget(period, k, tie):
    """A third of the queue each from the twin, method A and method C (volume), merged by alternating."""
    ranks = [priority_rank(period[c].values, tie) for c in ("twin_score", "unusual_count", "volume_score")]
    merged = np.minimum.reduce([r * 3.0 for r in ranks])
    flag = np.zeros(len(period), bool)
    flag[np.lexsort((tie, merged))[:k]] = True
    return flag, -merged


def candidates(period):
    return C.COMBO_CANDIDATES_V2 if "volume_score" in period else C.COMBO_CANDIDATES


def _dedup_alerts(order_rank, R, user_codes, pos, window):
    """Alerts when every row with priority rank <= R is a candidate, after per-user suppression."""
    cand = np.flatnonzero(order_rank <= R)
    cand = cand[np.lexsort((pos[cand], user_codes[cand]))]   # by user, then day
    flag = np.zeros(len(order_rank), bool)
    last_user, last_pos = -1, -10**9
    for i in cand:
        u, p = user_codes[i], pos[i]
        if u != last_user:
            last_user, last_pos = u, -10**9
        if p - last_pos > window:                     # no alert in the previous `window` active days
            flag[i] = True
            last_pos = p
    return flag


def dedup_budget(period, k, tie, a_train):
    """max(twin, A pct) ranking with per-user suppression; fills exactly up to k alerts."""
    a_pct = percentile_vs(a_train, period["unusual_count"].values)
    score = np.maximum(period["twin_score"].values, a_pct)
    rank = priority_rank(score, tie)
    user_codes = pd.factorize(period["user"])[0]
    pos = period.groupby("user", sort=False).cumcount().values   # active-day index (period sorted by user, day)
    lo, hi = 1, len(period)                            # largest R with alerts(R) <= k
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _dedup_alerts(rank, mid, user_codes, pos, C.COMBO_DEDUP_WINDOW).sum() <= k:
            lo = mid
        else:
            hi = mid - 1
    return _dedup_alerts(rank, lo, user_codes, pos, C.COMBO_DEDUP_WINDOW), score


def run_combo(name, period, k, a_train):
    """Return (flags, ranking score) for one combination on one period (rows sorted by user, day)."""
    tie = np.random.default_rng(C.RANDOM_SEED).random(len(period))
    if name == "split":
        return split_budget(period, k, tie)
    if name == "dedup":
        return dedup_budget(period, k, tie, a_train)
    if name == "split3":
        return split3_budget(period, k, tie)
    raise ValueError(name)


def load_period(out_dir, split):
    scores = add_temporal_scores(pd.read_csv(Path(out_dir) / "scores.csv.gz", parse_dates=["day"]))
    a_train = scores.loc[scores["split"] == "train", "unusual_count"].values
    labels = pd.read_csv(Path(out_dir) / "labels.csv", parse_dates=["day"])
    period = scores[scores["split"] == split].merge(
        labels[["user", "day", "scenario"]].assign(y=1), on=["user", "day"], how="left")
    period = period.fillna({"y": 0, "scenario": 0}).astype({"y": int, "scenario": int})
    return period.sort_values(["user", "day"]).reset_index(drop=True), a_train


def main(out_dir):
    out_dir = Path(out_dir)
    # v2 (three_way_split): choose on the separate validation period; v1: on the train period
    period = "val" if "val" in set(pd.read_csv(out_dir / "scores.csv.gz", usecols=["split"])["split"]) else "train"
    print(f"[combine] Choosing the twin + method A combination on the {period.upper()} period only")
    val, a_train = load_period(out_dir, period)
    k = max(1, math.ceil(C.ALERT_BUDGET * len(val)))
    insiders = val.loc[val["y"] == 1, "user"].unique()
    if not len(insiders):
        # nothing to compare on: the selection rule's last tie-break ("split", the simpler one) applies
        print(f"  no insiders in the {period} period -> 'split' by the tie-break rule")
        out = {"validation_period": period, "chosen": "split", "candidates": {},
               "rule": "no insiders in the validation period: tie-break rule -> 'split'"}
        (out_dir / "combo_choice.json").write_text(json.dumps(out, indent=2))
        return "split"
    res = {}
    names = candidates(val)
    for name in names:
        flag, _ = run_combo(name, val, k, a_train)
        hit = val[flag & (val["y"] == 1)]
        res[name] = {"alerts": int(flag.sum()), "insiders_caught": int(hit["user"].nunique()),
                     "insiders": len(insiders), "recall": round(len(hit) / int(val["y"].sum()), 4),
                     "by_scenario": {int(s): f"{hit[hit.scenario == s].user.nunique()}/"
                                             f"{val[(val.y == 1) & (val.scenario == s)].user.nunique()}"
                                     for s in C.SCENARIOS}}
        print(f"  {name:<6} alerts={res[name]['alerts']}  insiders caught={res[name]['insiders_caught']}/"
              f"{len(insiders)}  recall={res[name]['recall']:.3f}  by scenario={res[name]['by_scenario']}")
    # selection rule from config.py: insiders caught, then recall, then the simpler "split"
    chosen = max(names, key=lambda n: (res[n]["insiders_caught"], res[n]["recall"], -names.index(n)))
    out = {"validation_period": period, "budget": C.ALERT_BUDGET, "k": k,
           "validation_user_days": len(val), "validation_malicious_days": int(val["y"].sum()),
           "candidates": res, "chosen": chosen,
           "rule": "most insiders caught, then highest recall, then the simplest: " + ", ".join(names)}
    (out_dir / "combo_choice.json").write_text(json.dumps(out, indent=2))
    print(f"  -> chosen: {chosen}  (saved to combo_choice.json)")
    return chosen


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    a = p.parse_args()
    main(a.out_dir)
