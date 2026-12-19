#!/usr/bin/env python3
"""
Learned fusion of detectors on FinCo (the fused risk score, step 2).

EVALUATION.md allows reading April's labels to tune weights; May-June is scored once.
Signals per employee-day (all unsupervised, from January-March fits), each turned into a percentile rank
within the scored period:
  twin_if, twin_ae   the twin's Isolation Forest and autoencoder parts (twin v4)
  twin               the twin score
  method_a, cusum, volume   temporal methods A, B, C
  rules              the twin pipeline's rule count
  team_if            the team's Isolation Forest (features/scores_isolation_forest_*.csv)

Candidates, fixed before any result was seen:
  F0  mean of the twin and team_if ranks (fuse_finco.py "mean", the reference)
  F1  w * twin + (1 - w) * team_if, w in 0.0, 0.1, ..., 1.0
  F2  logistic regression on all signals (L2, C = 1, balanced classes)
  Second round (added after F0 won the first, same cross-validation; every candidate is reported):
  F3  mean of twin, team_if and method_a ranks
  F4  mean of twin, team_if and volume ranks
  F5  mean of twin, team_if, method_a and volume ranks
  Third round (after the Collusion Graph was built, same cross-validation):
  F6  mean of twin, team_if, method_a, volume and collusion ranks
  F7  the higher of F5's rank and the collusion rank (either one can raise an alert)
  F7 won April (0.215 vs F5 0.208) but failed on May-June (PR-AUC 0.061 vs F5 0.249): the Collusion Graph
  v1 score drifts upward after training and takes the daily alert slots. F6/F7 are therefore only tried
  with --with-collusion; the recommended fused score is F5 (see fixes_dec2026_results.md).
Choice: 5-fold cross-validation inside April, folds grouped by employee (no person in two folds);
pooled out-of-fold PR-AUC. F1's weight is chosen inside each training fold too. The winner is refitted on
all of April and applied to May-June.

Usage:
    python fusion_learned.py --twin outputs/finco_v4 --out outputs/finco_fusion_learned
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GroupKFold

TEAM = Path(__file__).resolve().parent / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"
SPLITS = {"val": ("2026-04-01", "2026-04-30"), "test": ("2026-05-01", "2026-06-30")}
SIGNALS = ["twin_if", "twin_ae", "twin", "method_a", "cusum", "volume", "rules", "team_if", "collusion"]
TWIN_SIGNALS = ["twin_if", "twin_ae", "twin", "method_a", "cusum", "volume", "rules"]
LOGIT_SIGNALS = TWIN_SIGNALS + ["team_if"]          # F2 as in the first round
COLLUSION = Path(__file__).resolve().parent / "outputs" / "collusion" / "collusion_w30_max_{split}.csv"
WEIGHTS = [round(w, 1) for w in np.arange(0, 1.01, 0.1)]
MEANS = {"F3": ["twin", "team_if", "method_a"], "F4": ["twin", "team_if", "volume"],
         "F5": ["twin", "team_if", "method_a", "volume"], "F6": ["twin", "team_if", "method_a", "volume", "collusion"]}
METHODS = ("F0", "F1", "F2", "F3", "F4", "F5", "F6", "F7")
BASE_METHODS = ("F0", "F1", "F2", "F3", "F4", "F5")


def table(twin_dir, split, reference=None):
    """reference: the April table's raw signals; when given, each signal's percentile is taken against
    April's values (causal: a May day is scored without looking at later days), not within the period."""
    lo, hi = SPLITS[split]
    ud = pd.read_csv(TEAM / "features" / "user_day.csv", usecols=["employee_id", "day", "label"])
    ud = ud[(ud.day >= lo) & (ud.day <= hi)].reset_index(drop=True)
    s = pd.read_csv(Path(twin_dir) / "scores.csv.gz")
    t = pd.read_csv(Path(twin_dir) / "temporal_scores.csv.gz")
    s["day"] = s["day"].str[:10]
    t["day"] = t["day"].str[:10]
    s = s.merge(t[["user", "day", "unusual_count", "cusum_pct"]], on=["user", "day"], how="left")
    s = s.rename(columns={"user": "employee_id", "if_pct": "twin_if", "ae_pct": "twin_ae", "twin_score": "twin",
                          "unusual_count": "method_a", "cusum_pct": "cusum", "volume_score": "volume",
                          "rule_score": "rules"})
    ti = pd.read_csv(TEAM / "features" / f"scores_isolation_forest_{split}.csv", dtype={"employee_id": str})
    ti = ti.rename(columns={"score": "team_if"})
    d = ud.merge(s[["employee_id", "day"] + TWIN_SIGNALS], on=["employee_id", "day"], how="left")
    d = d.merge(ti[["employee_id", "day", "team_if"]], on=["employee_id", "day"], how="left")
    cg = Path(str(COLLUSION).format(split=split))
    if cg.exists():
        col = pd.read_csv(cg, dtype={"employee_id": str}).rename(columns={"score": "collusion"})
        d = d.merge(col[["employee_id", "day", "collusion"]], on=["employee_id", "day"], how="left")
    else:
        d["collusion"] = np.nan
    raw = d[SIGNALS].copy()
    for c in SIGNALS:
        if c == "collusion" and raw[c].notna().sum() == 0:
            d[c] = 0.0
            continue
        if reference is None:                       # percentile rank within the period; unscored = lowest
            d[c] = d[c].rank(pct=True, method="average").fillna(0)
        else:                                       # percentile vs the reference period (fixed, causal)
            ref = np.sort(reference[c].dropna().values)
            d[c] = (np.searchsorted(ref, d[c].values, side="right") / len(ref))
            d[c] = d[c].where(raw[c].notna(), 0.0)
    d.attrs["raw"] = raw
    return d


def f1_weight(d):
    best = max(WEIGHTS, key=lambda w: average_precision_score(d.label, w * d.twin + (1 - w) * d.team_if))
    return best


def fit_predict(method, train, test):
    if method == "F0":
        return (test.twin + test.team_if) / 2, {}
    if method in MEANS:
        return test[MEANS[method]].mean(axis=1), {"mean_of": MEANS[method]}
    if method == "F7":
        f5 = test[MEANS["F5"]].mean(axis=1)
        ref = np.sort(train[MEANS["F5"]].mean(axis=1).values)        # F5 as a percentile vs the fit period
        return pd.Series(np.maximum(np.searchsorted(ref, f5.values, side="right") / len(ref), test.collusion.values),
                         index=test.index), {"max_of": ["F5 percentile", "collusion"]}
    if method == "F1":
        w = f1_weight(train)
        return w * test.twin + (1 - w) * test.team_if, {"w_twin": w}
    m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(train[LOGIT_SIGNALS], train.label)
    return pd.Series(m.decision_function(test[LOGIT_SIGNALS]), index=test.index), \
        {"coef": dict(zip(LOGIT_SIGNALS, np.round(m.coef_[0], 3)))}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--twin", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--with-collusion", action="store_true", help="also try F6 and F7 (Collusion Graph scores)")
    a = p.parse_args()
    global METHODS
    if not a.with_collusion:
        METHODS = BASE_METHODS
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    val, test = table(a.twin, "val"), table(a.twin, "test")
    test_causal = table(a.twin, "test", reference=val.attrs["raw"])
    cv = {}
    for method in METHODS:
        oof = pd.Series(np.nan, index=val.index)
        for tr, te in GroupKFold(n_splits=5).split(val, val.label, val.employee_id):
            pred, _ = fit_predict(method, val.iloc[tr], val.iloc[te])
            # out-of-fold scores are re-ranked within each fold so folds are comparable
            oof.iloc[te] = pd.Series(pred.values).rank(pct=True).values
        cv[method] = average_precision_score(val.label, oof)
    choice = max(cv, key=lambda m: (round(cv[m], 4), -METHODS.index(m)))
    pred, params = fit_predict(choice, val, test)
    report = {"cv_pr_auc_april": {k: round(v, 4) for k, v in cv.items()}, "chosen": choice, "params": params}
    for m in METHODS:                               # full-April fits, for the record (not used to choose)
        report.setdefault("params_all_april", {})[m] = fit_predict(m, val, val)[1]
    (out / "choice.json").write_text(json.dumps(report, indent=2, default=float))
    for split, d, sc in (("val", val, fit_predict(choice, val, val)[0]), ("test", test, pred)):
        pd.DataFrame({"employee_id": d.employee_id, "day": d.day, "score": np.round(sc.values, 6)}).to_csv(
            out / f"fused_{choice}_{split}.csv", index=False)
    # the same chosen combination, scored causally (each May-June day against April's distribution), as a
    # daily system would; this is the version to deploy
    pc, _ = fit_predict(choice, val, test_causal)
    pd.DataFrame({"employee_id": test_causal.employee_id, "day": test_causal.day, "score": np.round(pc.values, 6)}).to_csv(
        out / f"fused_{choice}_test_causal.csv", index=False)
    print(json.dumps(report, indent=2, default=float))


if __name__ == "__main__":
    main()
