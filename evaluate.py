#!/usr/bin/env python3
"""
Step 5b - Evaluate the Digital Twin against the baselines (test period only).

Metrics (proposal section 12 - Detection Performance):
  Day level   ROC-AUC, Average Precision (PR-AUC), and - at the analyst budget
              (top ALERT_BUDGET share of test user-days flagged) - precision,
              recall, F1 and false-positive rate.
  User level  insiders caught (at least one malicious day inside the budget),
              user ROC-AUC (each user's worst day), and days from an insider's
              first malicious day to the first one flagged.

Ties (e.g. rule scores 0/1/2) are broken randomly with a fixed seed so no
method gets lucky from row order.

Confidence intervals (CI_LEVEL, default 95%): user-level bootstrap. Users are resampled with
replacement BOOTSTRAP_REPS times (all of a user's days move together, since days of one person
are not independent); the alert queue itself is kept fixed. With ~12 test insiders these
intervals are wide - that is the honest message, not a bug.

Usage:
    python evaluate.py --out-dir outputs [--budget 0.01]
Outputs:
    outputs/metrics.json, outputs/metrics_table.csv, outputs/report.html
"""
import argparse
import base64
import io
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

import config as C

METHODS = [
    ("ECHOWATCH Digital Twin (IF + AE)", "twin_score"),
    ("Twin + Isolation Forest only", "if_pct"),
    ("Twin + Autoencoder only", "ae_pct"),
    ("Baseline: rule-based", "rule_score"),
    ("Baseline: global Isolation Forest (no twin)", "global_if_score"),
]
STATIC = ("Twin fitted once (no retraining)", "twin_score_static")      # added when retrain is on
INK, MUTED, GRID, BLUE, GRAY, RED = "#0b0b0b", "#52514e", "#e6e5e1", "#2a78d6", "#b5b3ad", "#e34948"


def ranked_flags(scores, k, seed):
    tie = np.random.default_rng(seed).random(len(scores))
    order = np.lexsort((tie, -np.asarray(scores)))
    flagged = np.zeros(len(scores), bool)
    flagged[order[:k]] = True
    return flagged


def bootstrap_ci(test, col, k, reps=None, seed=None):
    """User-level bootstrap CIs for insiders caught (share), recall, precision at the budget and AP."""
    reps = reps or C.BOOTSTRAP_REPS
    rng = np.random.default_rng(C.RANDOM_SEED if seed is None else seed)
    y, s = test["y"].values, test[col].values
    flag = ranked_flags(s, k, C.RANDOM_SEED)
    codes, uniq = pd.factorize(test["user"])
    order = np.argsort(codes, kind="stable")
    bounds = np.r_[np.searchsorted(codes[order], np.arange(len(uniq))), len(order)]
    per = pd.DataFrame({"u": codes, "y": y, "f": flag, "tp": flag & (y == 1)}).groupby("u").agg(
        pos=("y", "sum"), n_flag=("f", "sum"), tp=("tp", "sum")).reindex(range(len(uniq)))
    pos, n_flag, tp = per["pos"].values, per["n_flag"].values, per["tp"].values
    insider, caught = pos > 0, tp > 0
    out = {m: [] for m in ("insiders_caught_share", "recall_at_budget", "precision_at_budget", "average_precision")}
    for _ in range(reps):
        d = rng.integers(0, len(uniq), len(uniq))
        if pos[d].sum() == 0:
            continue
        out["insiders_caught_share"].append(caught[d].sum() / insider[d].sum())
        out["recall_at_budget"].append(tp[d].sum() / pos[d].sum())
        out["precision_at_budget"].append(tp[d].sum() / max(1, n_flag[d].sum()))
        idx = np.concatenate([order[bounds[u]:bounds[u + 1]] for u in d])
        out["average_precision"].append(average_precision_score(y[idx], s[idx]))
    a = (1 - C.CI_LEVEL) / 2
    return {m: [round(float(np.quantile(v, a)), 4), round(float(np.quantile(v, 1 - a)), 4)] for m, v in out.items()}


def evaluate_method(test, col, k):
    y = test["y"].values
    s = test[col].values
    flagged = ranked_flags(s, k, C.RANDOM_SEED)
    tp = int((flagged & (y == 1)).sum())
    fp = int((flagged & (y == 0)).sum())
    pos, neg = int(y.sum()), int((y == 0).sum())
    prec = tp / k
    rec = tp / pos if pos else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0

    t = test.assign(flag=flagged)
    insiders = t.loc[t["y"] == 1, "user"].unique()
    caught, delays = 0, []
    for u in insiders:
        d = t[(t["user"] == u) & (t["y"] == 1)].sort_values("day")
        hit = d[d["flag"]]
        if len(hit):
            caught += 1
            delays.append((hit["day"].iloc[0] - d["day"].iloc[0]).days)
    per_user = t.groupby("user").agg(score=(col, "max"), y=("y", "max"))
    return {
        "roc_auc": round(roc_auc_score(y, s), 4),
        "average_precision": round(average_precision_score(y, s), 4),
        "precision_at_budget": round(prec, 4),
        "recall_at_budget": round(rec, 4),
        "f1_at_budget": round(f1, 4),
        "false_positive_rate": round(fp / neg, 5),
        "true_positives": tp, "false_positives": fp,
        "insiders_caught": caught, "insiders_in_test": len(insiders),
        "user_roc_auc": round(roc_auc_score(per_user["y"], per_user["score"]), 4)
        if per_user["y"].nunique() == 2 else None,
        "median_days_to_detect": float(np.median(delays)) if delays else None,
    }


def _fig_to_b64(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _style(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def bar_chart(table, metric, title):
    fig, ax = plt.subplots(figsize=(7, 2.8))
    names = table.index[::-1]
    vals = table[metric].values[::-1]
    colors = [BLUE if n.startswith("ECHOWATCH") else GRAY for n in names]
    ax.barh(names, vals, color=colors, height=0.55)
    for i, v in enumerate(vals):
        ax.text(v + 0.01, i, f"{v:.2f}", va="center", fontsize=9, color=INK)
    ax.set_xlim(0, 1.08)
    _style(ax)
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=10)
    return _fig_to_b64(fig)


def insider_timelines(scores, labels, threshold):
    insiders = labels["user"].unique()
    n = len(insiders)
    if not n:
        return None
    fig, axes = plt.subplots(n, 1, figsize=(8, 1.45 * n), sharex=True)
    axes = np.atleast_1d(axes)
    for ax, u in zip(axes, insiders):
        s = scores[scores["user"] == u].sort_values("day")
        mal = s.merge(labels[labels["user"] == u][["day"]], on="day")
        ax.plot(s["day"], s["twin_score"], color=BLUE, linewidth=1.4)
        ax.scatter(mal["day"], mal["twin_score"], color=RED, s=18, zorder=3, edgecolors="white", linewidths=1)
        ax.axhline(threshold, color=MUTED, linewidth=0.8, linestyle="--")
        sc = labels.loc[labels["user"] == u, "scenario"].iloc[0]
        ax.text(0.0, 1.02, f"{u}  ·  {getattr(C, 'SCENARIO_NAMES', {}).get(int(sc), f'scenario {sc}')}", transform=ax.transAxes, fontsize=8.5, color=INK)
        ax.set_ylim(0, 1.05)
        ax.set_yticks([0, 0.5, 1])
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color(GRID)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(colors=MUTED, labelsize=8, length=0)
    fig.subplots_adjust(hspace=0.55)
    return _fig_to_b64(fig)


def html_report(metrics, table, charts, meta):
    rows = "".join(
        f"<tr class='{'hl' if name.startswith('ECHOWATCH') else ''}'><td>{name}</td>"
        + "".join(f"<td>{table.loc[name, c]}</td>" for c in
                  ["roc_auc", "average_precision", "precision_at_budget", "recall_at_budget",
                   "f1_at_budget", "false_positive_rate", "insiders_caught_str", "median_days_to_detect"])
        + "</tr>" for name in table.index)
    img = lambda b: f"<img alt='' src='data:image/png;base64,{b}'>" if b else ""
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Digital Twin Evaluation</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#fcfcfb;color:#0b0b0b;margin:0;padding:24px 16px;}}
main{{max-width:960px;margin:0 auto}} h1{{font-size:24px;margin:0 0 4px}} h2{{font-size:17px;margin:32px 0 8px}}
p,li{{color:#52514e;line-height:1.55;font-size:14px}} .meta{{font-size:13px;color:#52514e}}
.wrap{{overflow-x:auto}} table{{border-collapse:collapse;font-size:13px;width:100%;font-variant-numeric:tabular-nums}}
th,td{{padding:7px 8px;border-bottom:1px solid #e6e5e1;text-align:right;white-space:nowrap}}
th:first-child,td:first-child{{text-align:left}} th{{color:#52514e;font-weight:600}}
tr.hl td{{font-weight:600}} img{{max-width:100%;height:auto;display:block;margin:8px 0}}
.note{{background:#f3f2ef;border-radius:8px;padding:12px 14px;font-size:13px;color:#52514e}}
</style></head><body><main>
<h1>ECHOWATCH · Digital Twin evaluation</h1>
<div class="meta">Data: {meta['data']} · train up to {meta['train_end']} · test {meta['test_rows']:,} user-days,
{meta['test_pos']} malicious · alert budget {meta['budget']:.1%} ({meta['k']} user-days flagged)</div>

<h2>Comparison</h2>
<div class="wrap"><table><tr><th>Method</th><th>ROC-AUC</th><th>Avg precision</th><th>Precision@budget</th>
<th>Recall@budget</th><th>F1@budget</th><th>FPR</th><th>Insiders caught</th><th>Median days to detect</th></tr>
{rows}</table></div>
<p>Average precision is the most honest single number here: malicious days are rare, so ROC-AUC looks high
for every method. The budget columns show what an analyst reviewing {meta['k']} user-days would actually see.</p>
<p>{int(C.CI_LEVEL * 100)}% confidence intervals (user-level bootstrap, {C.BOOTSTRAP_REPS} resamples):</p>
<div class="wrap"><table><tr><th>Method</th><th>Insiders caught (share)</th><th>Recall@budget</th>
<th>Precision@budget</th><th>Avg precision</th></tr>
{"".join(f"<tr><td>{n}</td>" + "".join(f"<td>{table.loc[n, m + '_ci']}</td>" for m in
         ("insiders_caught_share", "recall_at_budget", "precision_at_budget", "average_precision")) + "</tr>"
         for n in table.index)}</table></div>
{img(charts.get('ap'))}
{img(charts.get('recall'))}

<h2>Insider timelines</h2>
<p>Twin score per active day for each insider (blue line). Red dots are the malicious days from the answer
key; the dashed line is the score needed to fall inside the alert budget.</p>
{img(charts.get('timelines'))}

<div class="note">Labels are used only on this page. Models are trained without them (unsupervised), and only on
training-period days. Results on the synthetic sample are a pipeline check, not research findings - report
numbers from CERT r4.2.</div>
</main></body></html>"""


def main(out_dir, budget=None, data_label=""):
    out_dir = Path(out_dir)
    budget = budget or C.ALERT_BUDGET
    print("[eval] Evaluating against baselines")
    scores = pd.read_csv(out_dir / "scores.csv.gz", parse_dates=["day"])
    labels = pd.read_csv(out_dir / "labels.csv", parse_dates=["day"])
    if labels.empty:
        print("  [skip] no labels available")
        return None
    lab = labels[["user", "day"]].assign(y=1)
    scores = scores.merge(lab, on=["user", "day"], how="left").fillna({"y": 0})
    scores["y"] = scores["y"].astype(int)
    test = scores[scores["split"] == "test"].reset_index(drop=True)
    if test["y"].sum() == 0:
        print("  [skip] no malicious days fall in the test period - lower TRAIN_FRACTION in config.py")
        return None
    k = max(1, math.ceil(budget * len(test)))

    methods = METHODS + ([STATIC] if STATIC[1] in test else [])
    metrics = {name: evaluate_method(test, col, k) for name, col in methods}
    for name, col in methods:
        metrics[name]["ci"] = bootstrap_ci(test, col, k)
    table = pd.DataFrame({n: {m: v for m, v in d.items() if m != "ci"} for n, d in metrics.items()}).T.infer_objects()
    for c in ["insiders_caught", "insiders_in_test", "true_positives", "false_positives"]:
        table[c] = table[c].astype(int)
    table["insiders_caught_str"] = table["insiders_caught"].astype(str) + " / " + table["insiders_in_test"].astype(str)
    for m in ("insiders_caught_share", "recall_at_budget", "precision_at_budget", "average_precision"):
        table[m + "_ci"] = [f"{metrics[n]['ci'][m][0]:.3f}-{metrics[n]['ci'][m][1]:.3f}" for n in table.index]
    table.drop(columns=["insiders_caught_str"]).to_csv(out_dir / "metrics_table.csv")

    split = json.loads((out_dir / "split.json").read_text())
    meta = {"data": data_label or "-", "train_end": split["train_end"], "test_rows": len(test),
            "test_pos": int(test["y"].sum()), "budget": budget, "k": k}
    with open(out_dir / "metrics.json", "w") as f:
        json.dump({"meta": meta, "methods": metrics}, f, indent=2)

    threshold = np.sort(test["twin_score"].values)[::-1][k - 1]
    charts = {
        "ap": bar_chart(table.astype({"average_precision": float}), "average_precision",
                        "Average precision on test days (higher is better)"),
        "recall": bar_chart(table.astype({"recall_at_budget": float}), "recall_at_budget",
                            f"Share of malicious days caught at a {budget:.1%} alert budget"),
        "timelines": insider_timelines(scores, labels[labels["user"].isin(test.loc[test.y == 1, "user"])], threshold),
    }
    disp = table.copy()
    disp["median_days_to_detect"] = disp["median_days_to_detect"].apply(lambda v: "-" if pd.isna(v) else f"{v:g}")
    (out_dir / "report.html").write_text(html_report(metrics, disp, charts, meta))

    print(f"  {'method':<46}{'AP':>7}{'recall@k':>10}{'prec@k':>8}{'caught':>9}   {int(C.CI_LEVEL * 100)}% CI caught share")
    for name in table.index:
        m = metrics[name]
        print(f"  {name:<46}{m['average_precision']:>7.3f}{m['recall_at_budget']:>10.3f}"
              f"{m['precision_at_budget']:>8.3f}{m['insiders_caught']:>5}/{m['insiders_in_test']}"
              f"   {table.loc[name, 'insiders_caught_share_ci']}")
    return metrics


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    p.add_argument("--budget", type=float, default=None)
    a = p.parse_args()
    main(a.out_dir, a.budget)
