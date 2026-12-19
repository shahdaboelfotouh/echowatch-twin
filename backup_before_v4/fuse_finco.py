#!/usr/bin/env python3
"""
Combine the Digital Twin with the team's Isolation Forest on FinCo (a first fused risk score).

The two detectors make different mistakes: on the May-June test the twin caught all 6 temporal
attacks, the Isolation Forest caught more AI-leakage attacks. Three ways of combining them were
fixed before any result was seen; one is chosen on April (validation) by PR-AUC, the main metric of
docs/EVALUATION.md (tie: recall at 5 alerts a day), and only that one is scored on test.

  mean    average of the two percentile ranks
  max     the higher of the two percentile ranks (alert if either detector is very sure)
  split   per day, alternate the twin's and the Isolation Forest's rankings (twin first), so the
          5 daily alerts are shared between them

Percentile ranks are taken over the scored period's own rows, without labels. An employee-day the
twin did not score (warm-up) gets the lowest rank on the twin side.

Usage:
    python fuse_finco.py --twin outputs/finco_v3 --out outputs/finco_fused
    then: evaluation/evaluate.py days outputs/finco_fused/fused_<method>_<split>.csv --split <split>
"""
import argparse
from pathlib import Path

import pandas as pd

TEAM = Path(__file__).resolve().parent / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"
METHODS = ("mean", "max", "split")


def fuse(twin_csv, if_csv, method):
    t = pd.read_csv(twin_csv, dtype={"employee_id": str, "day": str})
    i = pd.read_csv(if_csv, dtype={"employee_id": str, "day": str})
    d = i.merge(t, on=["employee_id", "day"], how="outer", suffixes=("_if", "_twin"))
    d["p_if"] = d["score_if"].rank(pct=True).fillna(0)
    d["p_twin"] = d["score_twin"].rank(pct=True).fillna(0)
    if method == "mean":
        d["score"] = (d.p_if + d.p_twin) / 2
    elif method == "max":
        d["score"] = d[["p_if", "p_twin"]].max(axis=1)
    else:
        r_t = d.groupby("day").p_twin.rank(ascending=False, method="first")
        r_i = d.groupby("day").p_if.rank(ascending=False, method="first")
        pos = pd.concat([2 * r_t - 1, 2 * r_i], axis=1).min(axis=1)     # 1 = best twin, 2 = best IF, ...
        d["score"] = 1.0 / pos
    return d[["employee_id", "day", "score"]]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--twin", required=True, help="folder with finco_scores_<split>_twin.csv (finco_adapter.py export)")
    p.add_argument("--out", required=True)
    p.add_argument("--splits", default="val,test")
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for split in a.splits.split(","):
        for m in METHODS:
            fuse(Path(a.twin) / f"finco_scores_{split}_twin.csv",
                 TEAM / "features" / f"scores_isolation_forest_{split}.csv", m).to_csv(
                out / f"fused_{m}_{split}.csv", index=False)
    print(f"wrote fused_<{'|'.join(METHODS)}>_<split>.csv to {out}")
