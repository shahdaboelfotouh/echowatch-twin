#!/usr/bin/env python3
"""
Alert cases: one case per person per week, policy breaches first.

A day-level queue repeats the same person on consecutive days and mixes
"unusual" with "unusual AND against a written rule". Analysts stop opening
alerts that are usually false, so this groups and ranks them:

  case      one user, one calendar week (CASE_PERIOD). It is a candidate if any of
            its days has twin_score >= CASE_MIN_SCORE.
  tier      "policy" if any day of the case breaks a rule in POLICY_RULES (config.py,
            examples to replace with your own policies), otherwise "unusual".
  ranking   by the case's highest twin_score ("score only"), or policy cases first
            ("policy first"). Which one is used is chosen on the VALIDATION period
            (more true cases at the capacity; tie or no insiders -> "score only", the
            simpler). Policy-first only helps if the rules are rare among normal staff:
            on the CERT sample the example rules fire on most candidate cases and
            policy-first catches FEWER insiders, so it is not assumed.

Fair comparison: the analyst's unit of work becomes a case, so the day queue
(top ALERT_BUDGET of user-days by twin_score) is grouped into user-weeks too.
Both queues are then compared at the SAME number of cases opened: the number
of user-weeks the day queue touches (and 1/2 of it). Labels are only used to
score the queues, never to build them.

Usage:
    python cases.py --out-dir outputs/fintech_v2 [--budget 0.01]
Outputs:
    <out-dir>/cases.csv            every candidate case of the test period, ranked
    <out-dir>/cases_summary.json   case precision and insiders caught, by period and capacity
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import config as C


def _rank(score, tie, first=None):
    keys = (tie, -np.asarray(score, float)) + ((~np.asarray(first, bool),) if first is not None else ())
    order = np.lexsort(keys)
    rank = np.empty(len(order), int)
    rank[order] = np.arange(1, len(order) + 1)
    return rank


def build_cases(period, policy_cols):
    """Every user-week of one period with its tier, best score and malicious-day count (for scoring only)."""
    p = period.assign(week=period["day"].dt.to_period(C.CASE_PERIOD).astype(str))
    for c in policy_cols:
        p[c] = p[c].gt(0)
    g = p.groupby(["user", "week"], sort=False)
    cases = g.agg(role=("role", "first"), first_day=("day", "min"), last_day=("day", "max"),
                  active_days=("day", "size"), score=("twin_score", "max"),
                  unusual_days=("twin_score", lambda s: int((s >= C.CASE_MIN_SCORE).sum())),
                  in_day_queue=("day_queue", "any"), malicious_days=("y", "sum"),
                  **{c: (c, "any") for c in policy_cols}).reset_index()
    cases["policy_rules"] = cases[policy_cols].apply(lambda r: [C.POLICY_RULES[c] for c in policy_cols if r[c]], axis=1) \
        if policy_cols else [[]] * len(cases)
    cases = cases.drop(columns=policy_cols)
    cases["tier"] = np.where(cases["policy_rules"].str.len() > 0, "policy", "unusual")
    cases["candidate"] = cases["score"] >= C.CASE_MIN_SCORE
    tie = np.random.default_rng(C.RANDOM_SEED).random(len(cases))
    big = np.where(cases["candidate"], 0, 1)                      # non-candidates always rank last
    cases["rank_policy_first"] = _rank(cases["score"] - 2 * big, tie, cases["tier"].eq("policy") & cases["candidate"])
    cases["rank_score_only"] = _rank(cases["score"] - 2 * big, tie)
    return cases


def queue_metrics(opened, insiders):
    true = opened[opened["malicious_days"] > 0]
    return {"cases_opened": len(opened), "true_cases": len(true),
            "case_precision": round(len(true) / len(opened), 4) if len(opened) else None,
            "false_per_true": round((len(opened) - len(true)) / len(true), 1) if len(true) else None,
            "insiders_caught": f"{true['user'].nunique()}/{insiders}",
            "policy_cases_opened": int((opened["tier"] == "policy").sum())}


def main(out_dir, budget=None):
    out_dir = Path(out_dir)
    budget = budget or C.ALERT_BUDGET
    print("[cases] One case per person per week, policy breaches first")
    scores = pd.read_csv(out_dir / "scores.csv.gz", parse_dates=["day"])
    policy_cols = [f for f in C.POLICY_RULES if f in C.FEATURE_NAMES]
    raw = pd.read_csv(out_dir / "twin.csv.gz", parse_dates=["day"], usecols=["user", "day"] + policy_cols)
    labels = pd.read_csv(out_dir / "labels.csv", parse_dates=["day"])
    s = scores.merge(raw, on=["user", "day"], how="left").merge(
        labels[["user", "day"]].assign(y=1), on=["user", "day"], how="left").fillna({"y": 0})

    summary = {"policy_rules": C.POLICY_RULES, "case_period": C.CASE_PERIOD, "case_min_score": C.CASE_MIN_SCORE,
               "budget": budget, "periods": {}}
    for period in [p for p in ("val", "test") if p in set(s["split"])]:
        d = s[s["split"] == period].reset_index(drop=True)
        k = max(1, math.ceil(budget * len(d)))
        tie = np.random.default_rng(C.RANDOM_SEED).random(len(d))
        d["day_queue"] = _rank(d["twin_score"], tie) <= k
        y_days = d.loc[d["day_queue"], "y"]
        cases = build_cases(d, policy_cols)
        insiders = d.loc[d["y"] == 1, "user"].nunique()
        cap = int(cases["in_day_queue"].sum())                     # user-weeks the day queue touches
        res = {"user_days": len(d), "insiders": insiders, "day_alerts": k,
               "day_alert_precision": round(float(y_days.mean()), 4),
               "candidate_cases": int(cases["candidate"].sum()),
               "policy_candidates": int((cases["candidate"] & (cases["tier"] == "policy")).sum()),
               "capacity_cases": cap, "queues": {}}
        for c in (cap, max(1, cap // 2), max(1, cap // 4)):
            res["queues"][c] = {
                "day_queue_grouped": queue_metrics(cases[cases["in_day_queue"]].nlargest(c, "score"), insiders),
                "cases_score_only": queue_metrics(cases[cases["rank_score_only"] <= c], insiders),
                "cases_policy_first": queue_metrics(cases[cases["rank_policy_first"] <= c], insiders)}
        summary["periods"][period] = res
        if period == "val" or "val" not in summary["periods"]:
            q = res["queues"][cap]
            better = insiders and q["cases_policy_first"]["true_cases"] > q["cases_score_only"]["true_cases"]
            summary["chosen_ranking"] = "policy_first" if better else "score_only"
            summary["chosen_on"] = period if period == "val" else "train-free default (no validation period)"
        if period == "test":
            out = cases[cases["candidate"]].sort_values(
                "rank_policy_first" if summary["chosen_ranking"] == "policy_first" else "rank_score_only")
            out.assign(policy_rules=out["policy_rules"].str.join("; ")).drop(
                columns=["malicious_days", "candidate"]).to_csv(out_dir / "cases.csv", index=False)
        print(f"  {period}: {k} day alerts (precision {res['day_alert_precision']:.3f}) touch {cap} user-weeks; "
              f"{res['candidate_cases']} candidate cases ({res['policy_candidates']} policy); insiders {insiders}")
        for c, q in res["queues"].items():
            print(f"    {c:>4} cases opened: " + " | ".join(
                f"{n}: {m['true_cases']} true, {m['false_per_true']} false per true, insiders {m['insiders_caught']}"
                for n, m in q.items()))
    print(f"  ranking used for cases.csv: {summary['chosen_ranking']} (chosen on {summary['chosen_on']})")
    (out_dir / "cases_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    p.add_argument("--budget", type=float, default=None)
    a = p.parse_args()
    main(a.out_dir, a.budget)
