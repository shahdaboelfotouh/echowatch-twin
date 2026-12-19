#!/usr/bin/env python3
"""
Step 2 - Build ground-truth labels from the CERT `answers` folder.

Labels are used ONLY for evaluation, never for training. The Digital Twin is
unsupervised: it learns "normal" without being told who the insiders are.

A user-day is malicious if any event listed in that insider's answer file
happened on that day. If a detail file is missing, every active day between
the insider's start and end dates is used instead (marked approx=1).

Usage:
    python labels.py --data-dir data/r4.2 --out-dir outputs
Outputs:
    outputs/labels.csv            user, day, scenario, approx
    outputs/insiders_summary.csv  one row per insider
"""
import argparse
from pathlib import Path

import pandas as pd

import config as C
from cert_io import parse_dates


def _find_detail(ans_dir, scenario, details):
    expected = ans_dir / f"r{C.DATASET_VERSION}-{scenario}" / details
    if expected.exists():
        return expected
    hits = list(ans_dir.rglob(details))
    return hits[0] if hits else None


def main(data_dir, out_dir):
    data_dir, out_dir = Path(data_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    print("[2/5] Building evaluation labels")
    ans_dir = data_dir / "answers"
    ins_path = ans_dir / "insiders.csv"
    if not ins_path.exists():
        print("  [warn] answers/insiders.csv not found - evaluation will be skipped")
        pd.DataFrame(columns=["user", "day", "scenario", "approx"]).to_csv(out_dir / "labels.csv", index=False)
        return None

    ins = pd.read_csv(ins_path, dtype=str)
    ins = ins[pd.to_numeric(ins["dataset"], errors="coerce") == float(C.DATASET_VERSION)]
    rows = []
    for r in ins.itertuples():
        detail = _find_detail(ans_dir, r.scenario, r.details) if isinstance(r.details, str) else None
        if detail is not None:
            dates, users = [], []
            with open(detail, encoding="utf-8", errors="replace") as f:
                for line in f:
                    parts = line.rstrip("\n").split(",")
                    if len(parts) >= 4:
                        dates.append(parts[2])
                        users.append(parts[3])
            days = parse_dates(pd.Series(dates)).dt.normalize().dropna().unique()
            rows += [(r.user, d, int(r.scenario), 0) for d in days]
        else:
            start, end = parse_dates(pd.Series([r.start, r.end])).dt.normalize()
            rows += [(r.user, d, int(r.scenario), 1) for d in pd.date_range(start, end)]

    labels = pd.DataFrame(rows, columns=["user", "day", "scenario", "approx"]).drop_duplicates(["user", "day"])
    labels.to_csv(out_dir / "labels.csv", index=False)
    summary = labels.groupby("user").agg(scenario=("scenario", "first"), first_day=("day", "min"),
                                         last_day=("day", "max"), malicious_days=("day", "size"))
    summary.to_csv(out_dir / "insiders_summary.csv")
    print(f"  -> {len(summary)} insiders, {len(labels)} malicious user-days "
          f"(scenarios: {summary['scenario'].value_counts().sort_index().to_dict()})")
    return labels


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--data-dir", default=str(C.DEFAULT_DATA_DIR))
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    a = p.parse_args()
    main(a.data_dir, a.out_dir)
