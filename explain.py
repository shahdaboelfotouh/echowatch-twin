#!/usr/bin/env python3
"""
Step 5a - Turn scores into explained alerts (input for Risk Fusion and the
Investigator Agent).

For each alerted user-day the twin lists the features that are furthest from
that user's own normal (and from their role peers), in plain language:
    "USB device connects: 6 today vs a usual 0 for this user (6.0 spreads above
     their normal), and 6.0 above ITAdmin peers"

Alerts come from the TEST period: the top ALERT_BUDGET share of user-days by
twin_score (the analyst's daily review capacity). Labels are never used here.

Alert JSON contract (one object per line in alerts.jsonl):
{
  "alert_id": "...", "user": "...", "date": "YYYY-MM-DD", "role": "...",
  "twin_score": 0.9995, "risk_level": "HIGH|MEDIUM|LOW",
  "model_scores": {"isolation_forest_pct": ..., "autoencoder_pct": ...},
  "reasons": [{"feature", "label", "value", "baseline", "self_deviation",
               "peer_deviation", "text"}],
  "context": {"is_weekend": false, "baseline_window_days": 40, "guarded_day": true}
}

Usage:
    python explain.py --out-dir outputs [--budget 0.01]
Outputs:
    outputs/alerts.jsonl          every alert
    outputs/alerts_top20.json     the 20 highest, pretty-printed
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import config as C

F = C.FEATURE_NAMES


def fmt_value(f, v):
    kind = C.FEATURES[f][2]
    if pd.isna(v):
        return "n/a"
    if kind == "hour":
        h = int(v) % 24
        return f"{h:02d}:{int(round((v - int(v)) * 60)) % 60:02d}"
    if kind == "logsize":
        kb = math.expm1(v) / 1024
        return f"{kb:,.0f} KB"
    if kind == "logcount":
        return f"{math.expm1(v):,.0f} records"
    return f"{v:g}"


def risk_level(score):
    if score >= C.HIGH_RISK_PERCENTILE:
        return "HIGH"
    if score >= C.MEDIUM_RISK_PERCENTILE:
        return "MEDIUM"
    return "LOW"


def reasons_for(row):
    """Up to MAX_REASONS features at least REASON_MIN_DEVIATION from normal. If none is (an unusual
    combination of several smaller changes), the largest ones at least REASON_FALLBACK_DEVIATION
    away, marked as smaller changes, so no alert reaches the analyst without a reason."""
    out = _reasons(row, C.REASON_MIN_DEVIATION)
    if not out:
        out = _reasons(row, getattr(C, "REASON_FALLBACK_DEVIATION", C.REASON_MIN_DEVIATION))
        for r in out:
            r["text"] = "Smaller change: " + r["text"]
            r["smaller_change"] = True
    return out


def _reasons(row, min_dev):
    out = []
    for f in F:
        floor, label, kind = C.FEATURES[f]
        s, p = row[f + "__self_dev"], row[f + "__peer_dev"]
        s = 0.0 if pd.isna(s) else float(s)
        p = 0.0 if pd.isna(p) else float(p)
        strength = max(abs(s), abs(p)) if kind == "hour" else max(s, p)
        if strength < min_dev:
            continue
        value, base = fmt_value(f, row[f]), fmt_value(f, row[f + "__base"])
        if kind == "hour":
            direction = "earlier" if s < 0 else "later"
            text = f"{label} at {value} vs a usual {base} for this user ({abs(s):.1f} spreads {direction})"
        else:
            text = f"{label}: {value} today vs a usual {base} for this user ({s:.1f} spreads above their normal)"
        if abs(p) >= min_dev:
            if kind == "hour":
                word = "later than" if p > 0 else "earlier than"
            else:
                word = "above" if p > 0 else "below"
            text += f", and {abs(p):.1f} spreads {word} {row['role']} peers"
        out.append((strength, {
            "feature": f, "label": label,
            "value": None if pd.isna(row[f]) else round(float(row[f]), 3),
            "baseline": None if pd.isna(row[f + "__base"]) else round(float(row[f + "__base"]), 3),
            "self_deviation": round(s, 2), "peer_deviation": round(p, 2), "text": text,
        }))
    for f in F:                                   # v2 volume: slow build-up on an exfiltration channel
        v = row.get(f + "__vol_dev")
        if v is None or pd.isna(v) or v < min_dev:
            continue
        label = C.FEATURES[f][1]
        total, exp = row[f + "__vol_total"], row[f + "__vol_expected"]
        out.append((float(v), {
            "feature": f + "__volume", "label": f"{label} (last {C.VOLUME_WINDOW} active days)",
            "value": round(float(total), 3), "baseline": round(float(exp), 3),
            "self_deviation": round(float(v), 2), "peer_deviation": None,
            "text": f"{label}: {total:g} over the last {C.VOLUME_WINDOW} active days vs about {exp:.1f} "
                    f"expected from this user's earlier rate ({v:.1f} SD above)"}))
    out.sort(key=lambda x: -x[0])
    return [r for _, r in out[:C.MAX_REASONS]]


def main(out_dir, budget=None):
    out_dir = Path(out_dir)
    budget = budget or C.ALERT_BUDGET
    print("[5/5] Explaining alerts")
    scores = pd.read_csv(out_dir / "scores.csv.gz", parse_dates=["day"])
    twin = pd.read_csv(out_dir / "twin.csv.gz", parse_dates=["day"])
    test = scores[scores["split"] == "test"]
    k = max(1, math.ceil(budget * len(test)))
    top = test.nlargest(k, "twin_score")
    rows = top.merge(twin, on=["user", "day", "role"], how="left")

    alerts = []
    for r in rows.itertuples(index=False):
        row = r._asdict()
        alerts.append({
            "alert_id": f"TWIN-{row['user']}-{row['day']:%Y%m%d}",
            "user": row["user"],
            "date": f"{row['day']:%Y-%m-%d}",
            "role": row["role"],
            "twin_score": round(float(row["twin_score"]), 5),
            "risk_level": risk_level(row["twin_score"]),
            "model_scores": {"isolation_forest_pct": round(float(row["if_pct"]), 5),
                             "autoencoder_pct": round(float(row["ae_pct"]), 5)},
            "reasons": reasons_for(row),
            "context": {"is_weekend": bool(row["is_weekend"]),
                        "baseline_window_days": C.BASELINE_WINDOW,
                        "guarded_day": bool(row["guarded"]),
                        **({"scored_against_peers_only": bool(row["peer_only"]),
                            "peer_group": row["peer_level"]} if "peer_only" in row else {})},
        })

    with open(out_dir / "alerts.jsonl", "w") as f:
        for a in alerts:
            f.write(json.dumps(a) + "\n")
    with open(out_dir / "alerts_top20.json", "w") as f:
        json.dump(alerts[:20], f, indent=2)
    levels = pd.Series([a["risk_level"] for a in alerts]).value_counts().to_dict()
    no_reason = sum(1 for a in alerts if not a["reasons"])
    smaller = sum(1 for a in alerts if a["reasons"] and a["reasons"][0].get("smaller_change"))
    print(f"  -> {len(alerts)} alerts (top {budget:.1%} of {len(test):,} test user-days): {levels}; "
          f"{smaller} explained by smaller changes only (no single feature >= {C.REASON_MIN_DEVIATION} spreads), "
          f"{no_reason} with no reason at all")
    return alerts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    p.add_argument("--budget", type=float, default=None, help="share of test user-days to alert on")
    a = p.parse_args()
    main(a.out_dir, a.budget)
