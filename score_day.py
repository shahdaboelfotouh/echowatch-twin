#!/usr/bin/env python3
"""
Score one new day with an existing run's saved models (daily use, no full rerun).

Reads the run's settings (dataset, improvements, calendar), its saved models (outputs/<run>/models)
and its train-period scores (for the temporal method A thresholds). The twin's baselines are rebuilt
from the person-days of the last HISTORY_DAYS calendar days up to and including the new day, which is
all the twin looks back at, so the day's scores match a full rerun.

Input: a features file in the twin's format (as built by build_features.py or finco_adapter.py) that
contains the history and the new day. Output: one row per person for that day with twin_score, the
model parts, method A's unusual-day count, the volume score, and the alert reasons as text.

Usage:
    python score_day.py --run outputs/finco_v4 --features outputs/finco_prep/features.csv.gz --day 2026-05-12
    python score_day.py ... --check      # also compare with the run's own batch scores for that day
"""
import json
import sys
from pathlib import Path

HISTORY_DAYS = 240        # > baseline 40 active days + guard pass + volume anchor 60 + window 20, with margin


def _settings():
    args = sys.argv[1:]
    run = Path(args[args.index("--run") + 1])
    st = json.loads((run / "run_settings.json").read_text())
    if "--dataset" not in sys.argv:
        sys.argv += ["--dataset", st["dataset"]]
    return run, st


RUN, SETTINGS = _settings()
import argparse  # noqa: E402

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config as C  # noqa: E402

for name, on in SETTINGS["improvements"].items():
    if on and name in C.IMPROVEMENTS:
        C.IMPROVEMENTS[name] = True
if "ramadan" in SETTINGS:
    C.set_calendar(SETTINGS.get("ramadan"), SETTINGS.get("holidays"))
import baseline  # noqa: E402
import explain  # noqa: E402
import temporal  # noqa: E402
from models import TWIN_COLS, ae_errors, percentile_vs  # noqa: E402


def score_day(run, features, day):
    day = pd.Timestamp(day)
    feat = pd.read_csv(features, parse_dates=["day"])
    feat = feat[(feat.day <= day) & (feat.day > day - pd.Timedelta(days=HISTORY_DAYS))]
    feat = feat.sort_values(["user", "day"]).reset_index(drop=True)
    twin, _ = baseline.twin_v2(feat) if any(C.IMPROVEMENTS.values()) else (None, None)
    if twin is None:
        raise SystemExit("v1 runs are not supported by score_day.py; use a v2/v3/v4 run")
    twin = twin[~twin.warmup].reset_index(drop=True)
    m = run / "models"
    iso, aec, cal = (joblib.load(m / f) for f in ("twin_isolation_forest.joblib", "twin_autoencoder.joblib",
                                                  "score_calibration.joblib"))
    X = twin[TWIN_COLS].fillna(0).values
    if_raw = -iso["model"].score_samples(X)
    ae_raw = ae_errors(aec["scaler"], aec["model"], X)
    if_pct, ae_pct = percentile_vs(cal["train_if"], if_raw), percentile_vs(cal["train_ae"], ae_raw)
    twin["if_pct"], twin["ae_pct"] = if_pct, ae_pct
    twin["twin_score"] = percentile_vs(cal["train_ens"], (if_pct + ae_pct) / 2)
    vol = [c for c in twin.columns if c.endswith("__vol_dev")]
    twin["volume_score"] = twin[vol].max(axis=1).fillna(0) if vol else 0.0
    # method A: the run's own train-period thresholds, applied to the recent days
    tr = pd.read_csv(run / "scores.csv.gz", usecols=["user", "day", "split", "twin_score"], parse_dates=["day"])
    stats = temporal.user_train_stats(tr[tr.split == "train"].assign(guarded=False))
    p90 = twin.user.map(stats["p90"]).fillna(C.TEMPORAL_FALLBACK_P90)
    twin["unusual"] = (twin.twin_score > p90).astype(float)
    twin["unusual_count"] = (twin.groupby("user", sort=False)["unusual"]
                             .rolling(C.UNUSUAL_COUNT_WINDOW, min_periods=1).sum().droplevel(0).sort_index())
    today = twin[twin.day == day].copy()
    today["risk_level"] = today.twin_score.map(explain.risk_level)
    today["reasons"] = [" | ".join(r["text"] for r in explain.reasons_for(row))
                        for row in today.to_dict("records")]
    cols = ["user", "day", "role", "twin_score", "risk_level", "if_pct", "ae_pct", "unusual_count", "volume_score",
            "reasons"]
    return today[cols].sort_values("twin_score", ascending=False).reset_index(drop=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", required=True)
    p.add_argument("--features", required=True)
    p.add_argument("--day", required=True)
    p.add_argument("--dataset", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--check", action="store_true", help="compare with the run's batch scores for that day")
    a = p.parse_args()
    res = score_day(RUN, a.features, a.day)
    out = a.out or (RUN / f"day_{a.day}.csv")
    res.to_csv(out, index=False)
    print(f"{len(res)} people scored for {a.day} -> {out}")
    print(res.head(5)[["user", "role", "twin_score", "risk_level", "unusual_count"]].to_string(index=False))
    if a.check:
        b = pd.read_csv(RUN / "scores.csv.gz", usecols=["user", "day", "twin_score"], parse_dates=["day"])
        b = b[b.day == pd.Timestamp(a.day)]
        t = pd.read_csv(RUN / "temporal_scores.csv.gz", usecols=["user", "day", "unusual_count"], parse_dates=["day"])
        b = b.merge(t, on=["user", "day"])
        mm = res.merge(b, on="user", suffixes=("", "_batch"))
        print(f"check vs batch: {len(mm)} of {len(b)} people matched; max |twin_score diff| = "
              f"{(mm.twin_score - mm.twin_score_batch).abs().max():.2e}; method A counts equal: "
              f"{(mm.unusual_count == mm.unusual_count_batch).mean():.0%}")


if __name__ == "__main__":
    main()
