#!/usr/bin/env python3
"""
Run the whole ECHOWATCH Digital Twin pipeline in one go.

  1. build_features.py  raw logs       -> user-day features
  2. labels.py          answers folder -> evaluation labels
  3. baseline.py        features       -> per-user twin + deviations
  4. models.py          deviations     -> anomaly scores (+ baselines)
  5. explain.py         scores         -> explained alerts (JSON)
     evaluate.py        scores+labels  -> metrics + report.html
     report_card.py     twin+scores    -> daily report card per person per day

Usage:
    python run_pipeline.py                                      # CERT-format synthetic sample (auto-generated)
    python run_pipeline.py --data-dir data/r4.2                 # real CERT r4.2 download
    python run_pipeline.py --dataset fintech                    # simulated fintech company (auto-generated)
    python run_pipeline.py --dataset fintech --regenerate-sample   # rebuild the simulated company first

v2 (design-review improvements, see config.IMPROVEMENTS; results go to outputs/<data>_v2):
    python run_pipeline.py --dataset fintech --improvements all
    python run_pipeline.py --dataset fintech --improvements lite --out-dir outputs/fintech_v2lite   (recommended)
    python run_pipeline.py --dataset fintech --improvements three_way_split --out-dir outputs/fintech_v1_3way
v4 (Dec 2026, recommended): v2-lite + upward_only + context + habit_range  (v3 = without habit_range)
    python run_pipeline.py --dataset cert --data-dir data/r4.2 --improvements v3 --all-steps --out-dir outputs/r4.2_v3
FinCo (the team dataset): see finco_adapter.py
    python finco_adapter.py prepare --out outputs/finco_prep
    python run_pipeline.py --dataset finco --reuse-features outputs/finco_prep --improvements v3 --all-steps --out-dir outputs/finco_v3
    python finco_adapter.py export --out outputs/finco_v3
  --all-steps also runs temporal.py, combine.py, scenario_report.py and cases.py.
"""
import argparse
import json
import time
from pathlib import Path

import config as C
import baseline
import build_features
import evaluate
import explain
import generate_sample_data
import labels
import models
import report_card
import simulate_fintech


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--data-dir", default=None, help=f"folder with logon.csv, device.csv, ... (default: {C.DEFAULT_DATA_DIR.relative_to(C.PROJECT_DIR)})")
    p.add_argument("--out-dir", default=None, help="where results go (default: outputs/<data folder name>)")
    p.add_argument("--regenerate-sample", action="store_true", help="rebuild the default generated data first")
    p.add_argument("--budget", type=float, default=None, help="alert budget, e.g. 0.01 = top 1%%")
    p.add_argument("--improvements", default="none",
                   help=f"v2 improvements: all, lite, v3, v4, none, or a comma list of {', '.join(C.IMPROVEMENTS)}")
    p.add_argument("--reuse-features", default=None,
                   help="take features, labels and primary PCs from an earlier output folder instead of "
                        "re-reading the raw logs (LDAP role/department history is still added from --data-dir)")
    p.add_argument("--ramadan", action="append", default=None, metavar="FIRST:LAST",
                   help="a Ramadan period for the daytype improvement, e.g. 2026-02-19:2026-03-19 (repeatable)")
    p.add_argument("--holidays", default=None, help="comma list of public holidays (YYYY-MM-DD) for daytype")
    p.add_argument("--all-steps", action="store_true",
                   help="also run temporal, combine, scenario_report and cases")
    a = p.parse_args()
    C.enable_improvements(a.improvements)
    # "--ramadan none" / "--holidays none" clear the dataset's calendar
    C.set_calendar(([] if a.ramadan == ["none"] else [r.split(":") for r in a.ramadan]) if a.ramadan else None,
                   ([] if a.holidays == "none" else a.holidays.split(",")) if a.holidays else None)
    v2 = any(C.IMPROVEMENTS.values())

    data_dir = Path(a.data_dir) if a.data_dir else C.DEFAULT_DATA_DIR
    if a.data_dir is None and (a.regenerate_sample or not (data_dir / "logon.csv").exists()):
        if C.FINTECH:
            print("[0/5] Simulating the fintech company (SandboxPay)")
            simulate_fintech.main(data_dir)
        else:
            print("[0/5] Generating synthetic CERT-format sample data")
            generate_sample_data.main(data_dir)
    out_dir = Path(a.out_dir) if a.out_dir else C.DEFAULT_OUT_DIR / (data_dir.name + ("_v2" if v2 else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "run_settings.json").write_text(json.dumps(
        {"dataset": C.DATASET, "data_dir": str(data_dir), "improvements": C.IMPROVEMENTS,
         "ramadan": C.RAMADAN_PERIODS, "holidays": C.PUBLIC_HOLIDAYS}, indent=2))

    t0 = time.time()
    print(f"Dataset: {C.DATASET} ({len(C.FEATURE_NAMES)} features) | data: {data_dir} | results: {out_dir}"
          + (f"\nImprovements on: {', '.join(k for k, v in C.IMPROVEMENTS.items() if v)}" if v2 else ""))
    if a.reuse_features:
        import pandas as pd
        src = Path(a.reuse_features)
        feat = pd.read_csv(src / "features.csv.gz", parse_dates=["day"])
        if (C.on("rebaseline") or C.on("peer_fallback")) and "department" not in feat:
            feat = build_features.add_org_history(feat, data_dir)
            cols = ["user", "day", "role", "is_weekend", "department"]
            feat = feat[cols + [c for c in feat.columns if c not in cols]]
        feat.to_csv(out_dir / "features.csv.gz", index=False, float_format="%.4f")
        for name in ("labels.csv", "insiders_summary.csv", "primary_pc.csv"):
            (out_dir / name).write_bytes((src / name).read_bytes())
        print(f"[1-2/5] Reused features and labels from {src} ({len(feat):,} user-days)")
    else:
        build_features.main(data_dir, out_dir)
        labels.main(data_dir, out_dir)
    baseline.main(out_dir)
    models.main(out_dir)
    explain.main(out_dir, a.budget)
    evaluate.main(out_dir, a.budget, data_label=data_dir.name)
    report_card.main(out_dir)
    if a.all_steps:
        import cases, combine, scenario_report, temporal
        temporal.main(out_dir)
        combine.main(out_dir)
        scenario_report.main(out_dir, a.budget)
        cases.main(out_dir, a.budget)
    print(f"\nDone in {time.time() - t0:.0f}s. Open {out_dir / 'report.html'} for the results"
          f" and {out_dir / 'report_cards.html'} for the daily report cards.")


if __name__ == "__main__":
    main()
