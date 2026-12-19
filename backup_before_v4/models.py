#!/usr/bin/env python3
"""
Step 4 - Anomaly models on top of the Digital Twin, plus the two baselines
the proposal promises to compare against.

Time split (never random): the first TRAIN_FRACTION of dates (after the twin's
warm-up) is the training period; everything later is the test period. Models
only ever see training-period data while fitting.

Models
  Twin + Isolation Forest   - "how easy is this day to isolate from normal days?"
  Twin + Autoencoder        - a small neural net learns to rebuild normal days;
                              days it rebuilds badly are unusual
  ECHOWATCH twin_score      - average of the two, as a percentile vs training
                              days (0.99 = more unusual than 99% of normal days)
Baselines
  Rule-based                - fixed thresholds (after-hours logon, USB above the
                              company-wide 99th percentile, leak sites, ...)
  Global Isolation Forest   - same algorithm on raw features, with NO per-user
                              twin. This isolates what the twin itself adds.

v2 improvements (config.IMPROVEMENTS):
  three_way_split  train / validation / test periods (SPLIT_FRACTIONS). Models fit on train;
                   choices between variants are made on validation; test is read once.
  retrain          from the end of the train period, both models are refitted every
                   RETRAIN_EVERY_DAYS on the previous RETRAIN_HISTORY_DAYS of days that were
                   not flagged. twin_score_static keeps the fitted-once score for comparison.
                   drift_monitor.csv: monthly alert rate and PSI for both.
  volume           NOT a model input (a 20-day build-up smeared over days breaks method A's
                   unusual-day count). Written as volume_score = the largest volume distance
                   that day; temporal method C, combined in combine.py ("split3").

Usage:
    python models.py --out-dir outputs
Outputs:
    outputs/scores.csv.gz        every scored user-day with all model scores
    outputs/models/*.joblib      fitted models
    outputs/split.json           train/test dates
"""
import argparse
import json
import time
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neural_network import MLPRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.preprocessing import StandardScaler

import config as C

F = C.FEATURE_NAMES
TWIN_COLS = [f + "__self_dev" for f in F] + [f + "__peer_dev" for f in F]


def twin_cols(twin):
    """Model input columns: self and peer distances (volume distances are a separate detector)."""
    return TWIN_COLS


def percentile_vs(train_scores, scores):
    """Fraction of training scores <= each score (0..1, higher = more unusual)."""
    ref = np.sort(np.asarray(train_scores))
    return np.searchsorted(ref, scores, side="right") / len(ref)


def time_split(twin):
    ready = twin[~twin["warmup"]]
    days = np.sort(ready["day"].unique())
    if C.FIXED_SPLIT:
        train_end, val_end = (np.datetime64(d) for d in C.FIXED_SPLIT)
        period = np.where(twin["day"] <= train_end, "train", np.where(twin["day"] <= val_end, "val", "test"))
    elif C.on("three_way_split"):
        f_train, f_val, _ = C.SPLIT_FRACTIONS
        train_end = days[max(0, int(len(days) * f_train) - 1)]
        val_end = days[max(0, int(len(days) * (f_train + f_val)) - 1)]
        period = np.where(twin["day"] <= train_end, "train", np.where(twin["day"] <= val_end, "val", "test"))
    else:
        train_end = val_end = days[max(0, int(len(days) * C.TRAIN_FRACTION) - 1)]
        period = np.where(twin["day"] <= train_end, "train", "test")
    split = np.where(twin["warmup"], "warmup", period)
    return pd.Series(split, index=twin.index), pd.Timestamp(train_end), pd.Timestamp(val_end)


def fit_isolation_forest(X_train, seed):
    model = IsolationForest(n_estimators=300, max_samples=min(4096, len(X_train)),
                            random_state=seed, n_jobs=-1)
    return model.fit(X_train)


def fit_autoencoder(X_train, seed):
    scaler = StandardScaler().fit(X_train)
    Z = scaler.transform(X_train)
    if len(Z) > C.AE_MAX_TRAIN_ROWS:
        Z = Z[np.random.default_rng(seed).choice(len(Z), C.AE_MAX_TRAIN_ROWS, replace=False)]
    ae = MLPRegressor(hidden_layer_sizes=C.AE_HIDDEN_LAYERS, activation="relu", alpha=1e-4,
                      learning_rate_init=1e-3, max_iter=200, early_stopping=True,
                      n_iter_no_change=8, random_state=seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        ae.fit(Z, Z)
    return scaler, ae


def ae_errors(scaler, ae, X):
    Z = scaler.transform(X)
    return ((ae.predict(Z) - Z) ** 2).mean(axis=1)


def fit_and_score(X, fit_mask, seed, calib_mask=None):
    """Fit IF + AE on X[fit_mask]; return percentile scores of every row vs the calibration rows
    (default: the fit rows)."""
    ref = fit_mask if calib_mask is None else calib_mask
    iso = fit_isolation_forest(X[fit_mask], seed)
    if_raw = -iso.score_samples(X)
    scaler, ae = fit_autoencoder(X[fit_mask], seed)
    ae_raw = ae_errors(scaler, ae, X)
    if_pct = percentile_vs(if_raw[ref], if_raw)
    ae_pct = percentile_vs(ae_raw[ref], ae_raw)
    ens = (if_pct + ae_pct) / 2
    return {"iso": iso, "scaler": scaler, "ae": ae, "if_raw": if_raw, "ae_raw": ae_raw,
            "if_pct": if_pct, "ae_pct": ae_pct, "ens": ens, "twin_score": percentile_vs(ens[ref], ens)}


def retrain_schedule(scored, X, base, seed):
    """Refit every RETRAIN_EVERY_DAYS after train, on recent days the model in force did not flag."""
    day = scored["day"].values
    train = (scored["split"] == "train").values
    cut = 1 - C.ALERT_BUDGET
    out = {k: base[k].copy() for k in ("twin_score", "if_pct", "ae_pct", "if_raw", "ae_raw")}
    flagged = base["twin_score"] >= cut
    model_id = np.where(train, 0, -1)
    start = pd.Timestamp(day[train].max()) + pd.Timedelta(days=1)
    last = pd.Timestamp(day.max())
    blocks = []
    while start <= last:
        end = start + pd.Timedelta(days=C.RETRAIN_EVERY_DAYS)
        block = (day >= np.datetime64(start)) & (day < np.datetime64(end))
        recent = (day >= np.datetime64(start - pd.Timedelta(days=C.RETRAIN_HISTORY_DAYS))) & (day < np.datetime64(start))
        hist = recent & ~flagged
        # fit on unflagged days only, but calibrate on ALL recent days: calibrating on a set with
        # its top 1% removed would push every later day up and flood the queue
        r = fit_and_score(X, hist, seed, calib_mask=recent)
        for k in out:
            out[k][block] = r[k][block]
        flagged[block] = r["twin_score"][block] >= cut      # these days stay out of the next fit
        model_id[block] = len(blocks) + 1
        blocks.append({"model": len(blocks) + 1, "from": str(start.date()), "to": str((end - pd.Timedelta(days=1)).date()),
                       "fit_rows": int(hist.sum()), "ae_iterations": int(r["ae"].n_iter_)})
        start = end
    return out, model_id, blocks


def psi(score):
    """Population stability index of percentile scores vs uniform(0, 1), i.e. vs the model's training days."""
    counts = np.histogram(np.clip(score, 0, 1), bins=np.linspace(0, 1, 11))[0]
    actual = np.clip(counts / max(1, counts.sum()), 1e-4, None)
    return float(((actual - 0.1) * np.log(actual / 0.1)).sum())


def drift_monitor(out):
    """Monthly alert rate and PSI for the fitted-once and (if present) retrained twin."""
    rows = []
    cut = 1 - C.ALERT_BUDGET
    cols = [("fitted once", "twin_score_static"), ("retrained", "twin_score")] if "twin_score_static" in out \
        else [("fitted once", "twin_score")]
    for month, g in out.groupby(out["day"].dt.to_period("M")):
        for model, col in cols:
            rate = float((g[col] >= cut).mean())
            p = psi(g[col].values)
            rows.append({"month": str(month), "model": model, "period": "/".join(sorted(g["split"].unique())),
                         "user_days": len(g), "alert_rate": round(rate, 4),
                         "alert_rate_vs_budget": round(rate / C.ALERT_BUDGET, 2), "psi": round(p, 3),
                         "warning": "yes" if rate > C.DRIFT_ALERT_RATE_RATIO * C.ALERT_BUDGET or p > C.DRIFT_PSI_WARN
                         else ""})
    return pd.DataFrame(rows)


def rule_scores(raw, train_mask):
    """Simple rule-based baseline: count how many classic red-flag rules fire."""
    p99 = lambda f: max(1.0, float(raw.loc[train_mask, f].quantile(0.99)))
    if C.FINCO:
        rules = {
            "after_hours_share_above_p99": raw["after_hours_share"] > raw.loc[train_mask, "after_hours_share"].quantile(0.99),
            "unregistered_usb": raw["usb_unregistered"] > 0,
            "personal_cloud_upload": raw["cloud_uploads"] > 0,
            "db_query_without_ticket": raw["db_queries_no_ticket"] > 0,
            "external_msgs_above_p99": raw["external_msgs"] > p99("external_msgs"),
            "rows_exported_above_p99": raw["log_rows_exported"] > p99("log_rows_exported"),
            "ai_digit_runs": raw["ai_ext_digit_runs"] > 0,
        }
        return pd.DataFrame(rules).sum(axis=1).astype(float), list(rules)
    rules = {
        "after_hours_logon": raw["after_hours_logons"] > 0,
        "usb_above_p99": raw["usb_connects"] > p99("usb_connects"),
        "file_copies_above_p99": raw["file_copies"] > p99("file_copies"),
        "leak_or_cloud_site": raw["cloud_upload_visits"] > 0,
        "job_sites_above_p99": raw["job_site_visits"] > p99("job_site_visits"),
        "external_rcpt_above_p99": raw["external_recipients"] > p99("external_recipients"),
        "hacking_site": raw["hacking_site_visits"] > 0,
    }
    if C.FINTECH:
        # fintech policy-style rules
        rules.update({
            "restricted_without_ticket": raw["no_ticket_restricted"] > 0,
            "export_above_p99": raw["log_records_exported"] > p99("log_records_exported"),
            "clones_above_p99": raw["repo_clones"] > p99("repo_clones"),
            "fast_approvals_above_p99": raw["fast_approvals"] > p99("fast_approvals"),
        })
    return pd.DataFrame(rules).sum(axis=1).astype(float), list(rules)


def global_matrix(raw):
    X = raw[F].astype(float).copy()
    counts = [f for f in F if C.FEATURES[f][2] == "count"]
    X[counts] = np.log1p(X[counts])
    X["is_weekend"] = raw["is_weekend"]
    return X.fillna(0).values


def main(out_dir):
    out_dir = Path(out_dir)
    t0 = time.time()
    print("[4/5] Training anomaly models")
    twin = pd.read_csv(out_dir / "twin.csv.gz", parse_dates=["day"])
    split, train_end, val_end = time_split(twin)
    scored = twin[split != "warmup"].copy()
    scored["split"] = split[split != "warmup"]
    tr = (scored["split"] == "train").values
    n_val = int((scored["split"] == "val").sum())
    print(f"  train: {tr.sum():,} user-days up to {train_end:%Y-%m-%d}"
          + (f" | validation: {n_val:,} up to {val_end:%Y-%m-%d}" if n_val else "")
          + f" | test: {int((scored['split'] == 'test').sum()):,} user-days")

    cols = twin_cols(scored)
    X = scored[cols].fillna(0).values
    seed = C.RANDOM_SEED

    base = fit_and_score(X, tr, seed)
    iso, scaler, ae = base["iso"], base["scaler"], base["ae"]
    if_raw, ae_raw, ens = base["if_raw"], base["ae_raw"], base["ens"]
    if_pct, ae_pct, twin_score = base["if_pct"], base["ae_pct"], base["twin_score"]
    blocks = []
    if C.on("retrain"):
        re, model_id, blocks = retrain_schedule(scored, X, base, seed)
        if_pct, ae_pct, if_raw, ae_raw, twin_score = re["if_pct"], re["ae_pct"], re["if_raw"], re["ae_raw"], re["twin_score"]
        print(f"  retrained {len(blocks)} times (every {C.RETRAIN_EVERY_DAYS} days, on the previous "
              f"{C.RETRAIN_HISTORY_DAYS} days minus flagged ones)")

    rule, rule_names = rule_scores(scored, tr)
    G = global_matrix(scored)
    giso = fit_isolation_forest(G[tr], seed)
    global_if = -giso.score_samples(G)

    out = scored[["user", "day", "role", "split"]].copy()
    out["twin_score"] = twin_score
    if C.on("retrain"):
        out["twin_score_static"] = base["twin_score"]
        out["model_id"] = model_id
    out["if_pct"] = if_pct
    out["ae_pct"] = ae_pct
    out["if_raw"] = if_raw
    out["ae_raw"] = ae_raw
    vol = [c for c in scored.columns if c.endswith("__vol_dev")]
    if vol:
        out["volume_score"] = scored[vol].max(axis=1).fillna(0).values
    out["rule_score"] = rule.values
    out["global_if_score"] = global_if
    out.to_csv(out_dir / "scores.csv.gz", index=False, float_format="%.6f")
    drift = drift_monitor(out)
    drift.to_csv(out_dir / "drift_monitor.csv", index=False)
    warn = drift[(drift["warning"] == "yes") & (drift["model"] == drift["model"].iloc[-1])]
    if len(warn):
        print(f"  [drift] {len(warn)} month(s) over {C.DRIFT_ALERT_RATE_RATIO:g}x the alert budget or PSI > "
              f"{C.DRIFT_PSI_WARN}: {', '.join(warn['month'])} -> drift_monitor.csv")

    mdir = out_dir / "models"
    mdir.mkdir(exist_ok=True)
    joblib.dump({"model": iso, "columns": cols}, mdir / "twin_isolation_forest.joblib")
    joblib.dump({"scaler": scaler, "model": ae, "columns": cols}, mdir / "twin_autoencoder.joblib")
    joblib.dump({"model": giso}, mdir / "global_isolation_forest.joblib")
    joblib.dump({"train_if": np.sort(if_raw[tr]), "train_ae": np.sort(ae_raw[tr]), "train_ens": np.sort(ens[tr])},
                mdir / "score_calibration.joblib")
    with open(out_dir / "split.json", "w") as f:
        json.dump({"train_end": str(train_end.date()),
                   "train_rows": int(tr.sum()), "test_rows": int((scored["split"] == "test").sum()),
                   **({"val_end": str(val_end.date()), "val_rows": n_val} if n_val else {}),
                   "improvements": [k for k, v in C.IMPROVEMENTS.items() if v],
                   "model_inputs": len(cols), "retrain_blocks": blocks,
                   "rules": rule_names, "ae_iterations": int(ae.n_iter_)}, f, indent=2)
    print(f"  -> scored {len(out):,} user-days; autoencoder trained for {ae.n_iter_} epochs "
          f"({time.time() - t0:.1f}s)")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    a = p.parse_args()
    main(a.out_dir)
