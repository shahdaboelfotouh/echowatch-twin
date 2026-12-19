#!/usr/bin/env python3
"""
Validation-only experiments: every choice is made on the TRAIN period and its
insiders. This script never reads test-period labels or computes test metrics.

Two steps:
  build    run the pipeline (features -> labels -> twin -> models) with the
           first-time features ON, into a separate folder. Stops before
           explain/evaluate, so no test results are produced.
  report   validation table (insiders caught on train-period insiders at the
           1% budget) for: current split budget, +change 1, +change 2, +both.

  change 1 = method A's per-user p90 leaves out twin-guarded days (P90_EXCLUDE_GUARDED)
  change 2 = twin with first-time features (FIRST_TIME_FEATURES)

Caveat: the twin's models and method A's thresholds are fitted on train days,
so these numbers are in-sample and optimistic. All variants share that bias,
so they are used only to compare variants, never as final results.

Usage:
    python validate.py build  --data-dir C:/cert/r4.2 --out-dir outputs/validation/first_time
    python validate.py report --base-dir outputs/r4.2 --first-time-dir outputs/validation/first_time
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import config as C


def build(data_dir, out_dir, only=None, reuse=None):
    C.enable_first_time_features(only)      # must happen before the pipeline modules are imported
    import baseline, build_features, labels, models
    added = [f for f in C.FEATURE_NAMES if f in C.FIRST_TIME_FEATURE_DEFS]
    print(f"[validate] features: {len(C.FEATURE_NAMES)} ({', '.join(added)} added)")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if reuse:
        # features are computed per column independently, so a subset can be taken from an
        # earlier build with all first-time features instead of re-reading the raw logs
        src = Path(reuse)
        feat = pd.read_csv(src / "features.csv.gz")
        feat[["user", "day", "role", "is_weekend"] + C.FEATURE_NAMES].to_csv(
            out_dir / "features.csv.gz", index=False, float_format="%.4f")
        for name in ("labels.csv", "insiders_summary.csv", "primary_pc.csv"):
            (out_dir / name).write_bytes((src / name).read_bytes())
        print(f"[validate] reused features and labels from {src}")
    else:
        build_features.main(data_dir, out_dir)
        labels.main(data_dir, out_dir)
    baseline.main(out_dir)
    models.main(out_dir)
    print("[validate] build done - explain/evaluate deliberately NOT run (they touch the test period)")


def run_combo_seed(v, k, seed):
    from combine import split_budget
    return split_budget(v, k, np.random.default_rng(seed).random(len(v)))[0]


def validation_counts(scores_dir, exclude_guarded):
    """Twin alone, A alone and split budget on TRAIN-period days and insiders only."""
    from combine import priority_rank, run_combo
    from temporal import add_temporal_scores
    d = Path(scores_dir)
    s = pd.read_csv(d / "scores.csv.gz", parse_dates=["day"])
    s = s[s["split"] == "train"]                                      # test rows dropped here
    g = pd.read_csv(d / "twin.csv.gz", parse_dates=["day"], usecols=["user", "day", "guarded"])
    s = s.merge(g, on=["user", "day"], how="left")
    C.P90_EXCLUDE_GUARDED = exclude_guarded
    try:
        s = add_temporal_scores(s)
    finally:
        C.P90_EXCLUDE_GUARDED = False
    lab = pd.read_csv(d / "labels.csv", parse_dates=["day"])
    v = s.merge(lab[["user", "day", "scenario"]].assign(y=1), on=["user", "day"], how="left")
    v = v.fillna({"y": 0, "scenario": 0}).astype({"y": int, "scenario": int})
    v = v.sort_values(["user", "day"]).reset_index(drop=True)
    k = max(1, math.ceil(C.ALERT_BUDGET * len(v)))
    tie = np.random.default_rng(C.RANDOM_SEED).random(len(v))
    flags = {"twin": priority_rank(v["twin_score"].values, tie) <= k,
             "A": priority_rank(v["unusual_count"].values, tie) <= k,
             "split": run_combo("split", v, k, v["unusual_count"].values)[0]}
    rows = {}
    for name, f in flags.items():
        hit = v[f & (v["y"] == 1)]
        r = {"All": hit["user"].nunique()}
        for sc in C.SCENARIOS:
            r[f"S{sc}"] = hit.loc[hit["scenario"] == sc, "user"].nunique()
        r["recall"] = round(len(hit) / int(v["y"].sum()), 4)
        r["seeds"] = ""
        if name == "split":                     # decision standard: spread over 50 tie-break seeds
            caught = [v.loc[run_combo_seed(v, k, sd) & (v["y"] == 1).values, "user"].nunique() for sd in range(50)]
            r["seeds"] = f"{min(caught)}-{max(caught)} (median {np.median(caught):g})"
        rows[name] = r
    totals = {"All": v.loc[v.y == 1, "user"].nunique(),
              **{f"S{sc}": v.loc[(v.y == 1) & (v.scenario == sc), "user"].nunique() for sc in C.SCENARIOS}}
    meta = {"train_days": len(v), "k": k, "malicious_days": int(v["y"].sum()), "train_end": str(v["day"].max().date())}
    return rows, totals, meta


def report(base_dir, first_time_dir, out_csv, no_pc_dir=None):
    variants = [("current split budget", base_dir, False),
                ("+ change 1 (p90 without guarded days)", base_dir, True),
                ("+ change 2 (first-time features)", first_time_dir, False),
                ("+ both", first_time_dir, True)]
    if no_pc_dir and (Path(no_pc_dir) / "scores.csv.gz").exists():
        variants.append(("+ change 2b (first-time, no new_pc_logons)", no_pc_dir, False))
    out, metas = [], []
    for label, d, excl in variants:
        rows, totals, meta = validation_counts(d, excl)
        metas.append(meta)
        for method, r in rows.items():
            out.append({"variant": label, "method": method,
                        **{c: f"{r[c]}/{totals[c]}" for c in ("All", *[f"S{x}" for x in C.SCENARIOS])}, "recall": r["recall"],
                        "split_over_50_seeds": r["seeds"]})
    if any(m != metas[0] for m in metas):
        sys.exit(f"validation sets differ between variants: {metas}")
    t = pd.DataFrame(out)
    t.to_csv(out_csv, index=False)
    m = metas[0]
    print(f"[validate] TRAIN period only: {m['train_days']:,} user-days up to {m['train_end']}, "
          f"{m['malicious_days']} malicious, budget k={m['k']}")
    pd.set_option("display.width", 200)
    print(t.to_string(index=False))
    return t


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    C.add_dataset_arg(b)
    b.add_argument("--data-dir", default=None, help="raw CERT folder (not needed with --reuse-features)")
    b.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR / "validation" / "first_time"))
    b.add_argument("--only", nargs="+", choices=list(C.FIRST_TIME_FEATURE_DEFS), default=None,
                   help="use only these first-time features (default: all)")
    b.add_argument("--reuse-features", default=None,
                   help="take features + labels from an earlier build with ALL first-time features")
    r = sub.add_parser("report")
    C.add_dataset_arg(r)
    r.add_argument("--base-dir", default=str(C.DEFAULT_OUT_DIR / "r4.2"))
    r.add_argument("--first-time-dir", default=str(C.DEFAULT_OUT_DIR / "validation" / "first_time"))
    r.add_argument("--no-pc-dir", default=str(C.DEFAULT_OUT_DIR / "validation" / "first_time_no_pc"))
    r.add_argument("--out-csv", default=str(C.DEFAULT_OUT_DIR / "validation" / "validation_results.csv"))
    a = p.parse_args()
    if a.cmd == "build":
        if not (a.data_dir or a.reuse_features):
            p.error("build needs --data-dir or --reuse-features")
        build(a.data_dir, a.out_dir, a.only, a.reuse_features)
    else:
        Path(a.out_csv).parent.mkdir(parents=True, exist_ok=True)
        report(a.base_dir, a.first_time_dir, a.out_csv, a.no_pc_dir)
