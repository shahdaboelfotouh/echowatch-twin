#!/usr/bin/env python3
"""
Extra evaluation - per-scenario metrics, the temporal baseline, and missed insiders.

Run after run_pipeline.py. Reads scores/labels/twin from the output folder and
does NOT change any of the main results; it only adds a breakdown.

Per scenario s, the test set is every benign test user-day plus the malicious
user-days of scenario s. Recall @ budget uses the SAME global alert budget as
evaluate.py (top ALERT_BUDGET share of all test user-days), so the numbers show
what share of each scenario lands in the analyst's real queue.

Temporal methods (built in temporal.py, settings fixed in config.py, NOT tuned
on the test data): the 14-day rolling-mean baseline, (A) unusual-day count,
(B) CUSUM, and the twin + temporal combination max(twin_score, CUSUM percentile).

Usage:
    python scenario_report.py --out-dir outputs/r4.2
Outputs:
    <out-dir>/scenario_metrics.csv   every method x scenario
    <out-dir>/missed_insiders.csv    test insiders the twin missed, with reasons
    <out-dir>/insider_split.csv      which period each insider's malicious days fall in
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

import config as C
from combine import priority_rank, run_combo
from temporal import add_temporal_scores

F = C.FEATURE_NAMES
METHODS = [
    ("ECHOWATCH Digital Twin (IF + AE)", "twin_score"),
    ("Twin + Isolation Forest only", "if_pct"),
    ("Twin + Autoencoder only", "ae_pct"),
    (f"Temporal baseline ({C.TEMPORAL_WINDOW}-day rolling twin)", "temporal_score"),
    (f"Temporal A: unusual-day count ({C.UNUSUAL_COUNT_WINDOW} days)", "unusual_count"),
    (f"Temporal B: CUSUM (k={C.CUSUM_K})", "cusum"),
    ("Twin + temporal: max(twin, CUSUM pct)", "twin_temporal"),
    ("Baseline: rule-based", "rule_score"),
    ("Baseline: global Isolation Forest (no twin)", "global_if_score"),
]
TWIN = METHODS[0][0]
COMBO_NAMES = {"split": "Twin + A: split budget (0.5% + 0.5%)",
               "dedup": "Twin + A: user dedup (14 days)",
               "split3": "Twin + A + C (volume): split budget (1/3 each)"}


def flag_and_rank(test, k):
    """Top-k flags and ranks per method; ties broken randomly with a fixed seed (as in evaluate.py)."""
    tie = np.random.default_rng(C.RANDOM_SEED).random(len(test))
    for _, col in METHODS:
        order = np.lexsort((tie, -test[col].values))
        flag = np.zeros(len(test), bool)
        flag[order[:k]] = True
        rank = np.empty(len(test), int)
        rank[order] = np.arange(1, len(test) + 1)
        test[col + "__flag"], test[col + "__rank"] = flag, rank
    return test


def scenario_table(test):
    rows = []
    for scen in ["all", *C.SCENARIOS]:
        sub = test if scen == "all" else test[(test["y"] == 0) | (test["scenario"] == scen)]
        pos = sub[sub["y"] == 1]
        if pos.empty:
            continue
        for name, col in METHODS:
            caught = pos.loc[pos[col + "__flag"], "user"].nunique()
            rows.append({"scenario": scen, "method": name,
                         "roc_auc": round(roc_auc_score(sub["y"], sub[col]), 4),
                         "average_precision": round(average_precision_score(sub["y"], sub[col]), 4),
                         "recall_at_budget": round(pos[col + "__flag"].mean(), 4),
                         "insiders_caught": caught, "insiders_in_test": pos["user"].nunique(),
                         "malicious_days": len(pos)})
    return pd.DataFrame(rows)


def missed_insiders(test, twin):
    pos = test[test["y"] == 1].merge(twin, on=["user", "day"], how="left", suffixes=("", "_twin"))
    caught_by = {name: set(pos.loc[pos[col + "__flag"], "user"]) for name, col in METHODS}
    rows = []
    for u, g in pos.groupby("user"):
        if u in caught_by[TWIN]:
            continue
        best = g.loc[g["twin_score__rank"].idxmin()]
        dev = {f: max(0.0 if pd.isna(best[f + "__self_dev"]) else best[f + "__self_dev"],
                      0.0 if pd.isna(best[f + "__peer_dev"]) else best[f + "__peer_dev"]) for f in F}
        top = sorted(dev.items(), key=lambda x: -x[1])[:3]
        rows.append({"user": u, "scenario": int(g["scenario"].iloc[0]), "role": best["role"],
                     "malicious_test_days": len(g), "best_rank": int(best["twin_score__rank"]),
                     "best_twin_score": round(float(best["twin_score"]), 4), "best_day": str(best["day"].date()),
                     "top_deviations": ", ".join(f"{f}={v:.1f}" for f, v in top),
                     "caught_by_other_methods": "; ".join(n for n in caught_by if u in caught_by[n]) or "-"})
    cols = ["user", "scenario", "role", "malicious_test_days", "best_rank", "best_twin_score", "best_day",
            "top_deviations", "caught_by_other_methods"]
    return pd.DataFrame(rows, columns=cols).sort_values(["scenario", "best_rank"])


def tie_break_range(test, k, out_dir, seeds=50):
    """Split-budget result over `seeds` random tie-breaks (same check as validation in validate.py)."""
    from combine import split_budget
    rows = []
    for sd in range(seeds):
        f = split_budget(test, k, np.random.default_rng(sd).random(len(test)))[0]
        hit = test[f & (test["y"] == 1).values]
        rows.append({"seed": sd, "All": hit["user"].nunique(),
                     **{f"S{s}": hit.loc[hit["scenario"] == s, "user"].nunique() for s in C.SCENARIOS},
                     "recall": len(hit) / int(test["y"].sum())})
    r = pd.DataFrame(rows)
    r.to_csv(out_dir / "split_tie_break_range.csv", index=False)
    print(f"  split budget over {seeds} tie-breaks (test): "
          + "  ".join(f"{c} {r[c].min()}-{r[c].max()} (median {r[c].median():g})" for c in ("All", *[f"S{x}" for x in C.SCENARIOS]))
          + f"  recall {r['recall'].min():.3f}-{r['recall'].max():.3f} (median {r['recall'].median():.3f})")
    return r


def main(out_dir, budget=None):
    out_dir = Path(out_dir)
    budget = budget or C.ALERT_BUDGET
    print("[extra] Per-scenario evaluation + temporal baseline")
    scores = pd.read_csv(out_dir / "scores.csv.gz", parse_dates=["day"])
    labels = pd.read_csv(out_dir / "labels.csv", parse_dates=["day"])
    scores = add_temporal_scores(scores)
    lab = labels[["user", "day", "scenario"]].assign(y=1)
    scores = scores.merge(lab, on=["user", "day"], how="left").fillna({"y": 0, "scenario": 0})
    scores[["y", "scenario"]] = scores[["y", "scenario"]].astype(int)
    test = scores[scores["split"] == "test"].reset_index(drop=True)
    k = max(1, math.ceil(budget * len(test)))
    if "volume_score" in test:          # v2: temporal method C (anchored volume on exfiltration channels)
        METHODS.insert(7, (f"Temporal C: volume vs anchored rate ({C.VOLUME_WINDOW} days)", "volume_score"))
    test = flag_and_rank(test, k)

    # the twin + A combination chosen on the TRAIN period by combine.py (run once on test here).
    # ROC-AUC / AP use its ranking score; recall and insiders caught use its actual alert queue.
    choice = out_dir / "combo_choice.json"
    if choice.exists():
        chosen = json.loads(choice.read_text())["chosen"]
        a_train = scores.loc[scores["split"] == "train", "unusual_count"].values
        flag, score = run_combo(chosen, test, k, a_train)
        test["combo_score"], test["combo_score__flag"] = score, flag
        test["combo_score__rank"] = priority_rank(score, np.random.default_rng(C.RANDOM_SEED).random(len(test)))
        METHODS.append((COMBO_NAMES[chosen] + f" [chosen on {json.loads(choice.read_text())['validation_period']}]", "combo_score"))
        if chosen == "split":
            tie_break_range(test, k, out_dir)

    table = scenario_table(test)
    table.to_csv(out_dir / "scenario_metrics.csv", index=False)

    where = (labels.merge(scores[["user", "day", "split"]], on=["user", "day"], how="left")
             .fillna({"split": "no_activity"}).groupby(["user", "scenario"])["split"]
             .value_counts().unstack(fill_value=0).reset_index())
    where.to_csv(out_dir / "insider_split.csv", index=False)

    twin = pd.read_csv(out_dir / "twin.csv.gz", parse_dates=["day"])
    missed = missed_insiders(test, twin)
    missed.to_csv(out_dir / "missed_insiders.csv", index=False)

    show = table.assign(caught=table["insiders_caught"].astype(str) + "/" + table["insiders_in_test"].astype(str))
    pd.set_option("display.width", 220)
    print(f"  test user-days={len(test):,}  budget={budget:.1%} (k={k})  malicious test days={int(test['y'].sum())}")
    print(show[["scenario", "method", "roc_auc", "average_precision", "recall_at_budget", "caught"]]
          .to_string(index=False))
    print(f"\n  {len(missed)} test insiders missed by the twin at the budget -> missed_insiders.csv")
    if len(missed):
        print(missed.to_string(index=False))
    return table


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    p.add_argument("--budget", type=float, default=None)
    a = p.parse_args()
    main(a.out_dir, a.budget)
