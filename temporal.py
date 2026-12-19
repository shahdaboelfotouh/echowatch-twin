#!/usr/bin/env python3
"""
Temporal detectors on top of the Digital Twin's daily scores (proposal §4.2).

The twin judges one day at a time, so a slow thief who is only "a bit odd" every
day for weeks never reaches the alert queue. These methods add memory. They only
read the twin's scores and never change them.

All settings are in config.py and were fixed before looking at test results.
Per-user statistics come from TRAIN-period days only. Every score is causal:
it uses only today and the user's earlier active days.

  temporal_score  (baseline) mean twin_score over the last TEMPORAL_WINDOW days.
                  Rewards users who are ALWAYS odd, which made it fail on r4.2.
  unusual_count   (A) how many of the user's last UNUSUAL_COUNT_WINDOW days had a
                  twin_score above that user's own train-period 90th percentile
                  (optionally without twin-guarded days: P90_EXCLUDE_GUARDED).
                  Each user is "unusual" ~10% of the time by construction, so
                  chronically erratic users no longer dominate.
  cusum           (B) one-sided CUSUM on the user's standardised twin_score:
                      z_t = (twin_score_t - user train mean) / user train SD
                      S_t = max(0, S_{t-1} + z_t - CUSUM_K)
                  Small but steady excesses add up; normal days drain it back to 0.
  cusum_pct       CUSUM as a percentile vs all train-period CUSUM values.
  twin_temporal   max(twin_score, cusum_pct): alerts on a single loud day OR a
                  slow build-up.

Usage:
    python temporal.py --out-dir outputs/r4.2
Output:
    <out-dir>/temporal_scores.csv.gz
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import config as C
from models import percentile_vs

TEMPORAL_COLS = ["temporal_score", "unusual_count", "cusum", "cusum_pct", "twin_temporal"]


def user_train_stats(scores):
    """Per-user p90, mean and SD of twin_score on train days (fallbacks for short histories)."""
    train = scores[scores["split"] == "train"]
    tr = train.groupby("user")["twin_score"]
    # optional: leave days the twin guarded (too extreme for its own baseline) out of the p90
    p90_rows = train[~train["guarded"].astype(bool)] if C.P90_EXCLUDE_GUARDED else train
    tp = p90_rows.groupby("user")["twin_score"]
    stats = pd.DataFrame({"n": tr.size(), "n_p90": tp.size(), "p90": tp.quantile(C.UNUSUAL_DAY_QUANTILE),
                          "mean": tr.mean(), "sd": tr.std()})
    stats = stats.reindex(scores["user"].unique())
    short = stats["n"].fillna(0) < C.TEMPORAL_MIN_TRAIN_DAYS
    stats.loc[stats["n_p90"].fillna(0) < C.TEMPORAL_MIN_TRAIN_DAYS, "p90"] = C.TEMPORAL_FALLBACK_P90
    stats.loc[short, "mean"] = C.TEMPORAL_FALLBACK_MEAN
    stats.loc[short, "sd"] = C.TEMPORAL_FALLBACK_SD
    stats["sd"] = stats["sd"].clip(lower=C.CUSUM_SD_FLOOR)
    return stats


def _cusum(z, k):
    s, out = 0.0, np.empty(len(z))
    for i, v in enumerate(z):
        s = max(0.0, s + v - k)
        out[i] = s
    return out


def add_temporal_scores(scores):
    """Return scores (sorted by user, day) with the TEMPORAL_COLS added."""
    scores = scores.sort_values(["user", "day"]).reset_index(drop=True)
    g = scores.groupby("user", sort=False)

    scores["temporal_score"] = (g["twin_score"].rolling(C.TEMPORAL_WINDOW, min_periods=1)
                                .mean().droplevel(0).sort_index())

    stats = user_train_stats(scores)
    p90 = scores["user"].map(stats["p90"])
    unusual = (scores["twin_score"] > p90).astype(float)
    scores["unusual_count"] = (unusual.groupby(scores["user"], sort=False)
                               .rolling(C.UNUSUAL_COUNT_WINDOW, min_periods=1).sum()
                               .droplevel(0).sort_index())

    z = (scores["twin_score"] - scores["user"].map(stats["mean"])) / scores["user"].map(stats["sd"])
    cus = np.empty(len(scores))
    for idx in g.indices.values():          # rows are already in day order within each user
        cus[idx] = _cusum(z.values[idx], C.CUSUM_K)
    scores["cusum"] = cus

    train = (scores["split"] == "train").values
    scores["cusum_pct"] = percentile_vs(cus[train], cus)
    scores["twin_temporal"] = np.maximum(scores["twin_score"].values, scores["cusum_pct"].values)
    return scores


def main(out_dir):
    out_dir = Path(out_dir)
    print("[temporal] Building temporal detectors on the twin's daily scores")
    scores = pd.read_csv(out_dir / "scores.csv.gz", parse_dates=["day"])
    scores = add_temporal_scores(scores)
    scores[["user", "day", "split", "twin_score"] + TEMPORAL_COLS].to_csv(
        out_dir / "temporal_scores.csv.gz", index=False, float_format="%.6f")
    print(f"  -> {len(scores):,} user-days scored -> temporal_scores.csv.gz")
    return scores


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    a = p.parse_args()
    main(a.out_dir)
