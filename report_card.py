#!/usr/bin/env python3
"""
Step 5c - The daily report card: one card per person per day.

Each card answers four questions about one user-day, in one place:
  1. What did they do today?          the 23 behaviour numbers (37 for fintech)
  2. What is normal for them?         their own median over the last 40 active days
     ... and for their job?           the median of everyone in the same role
  3. How far is today from normal?    distance from their own normal and from
                                      their peers', in "spreads" (IQRs):
                                      0 = a typical day, 3+ = clearly unusual
  4. What do the two AI models say?   Isolation Forest and Autoencoder scores
                                      (percentiles vs training days) and the
                                      combined twin_score + risk level

The card also shows, per feature, how much of the Autoencoder's error came
from that feature ("which numbers the model found hardest to rebuild").

Nothing new is computed about normal behaviour here - the card collects what
baseline.py and models.py already produced, so it always matches the alerts.

Usage:
    python report_card.py --out-dir outputs/sample_r42                     # top 20 test-period days
    python report_card.py --out-dir outputs/sample_r42 --user AVE6011      # that user's last 7 scored days
    python report_card.py --out-dir outputs/sample_r42 --user AVE6011 --day 2010-08-02
Outputs:
    outputs/report_cards.csv.gz   every scored user-day: values, normals, distances, model scores
    outputs/report_cards.html     readable cards for the selected user-days
"""
import argparse
import html
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import config as C
from explain import fmt_value, risk_level

F = C.FEATURE_NAMES
TOP_CARDS = 20       # default: cards for the 20 highest twin_scores in the test period
USER_DAYS = 7        # --user without --day: that user's last 7 scored days


def build_cards(twin, scores):
    """One row per scored user-day, with readable column names."""
    df = scores.merge(twin, on=["user", "day", "role"], how="left")
    if f"{F[0]}__peer_base" not in df:
        print("  [note] twin.csv.gz has no peer normals - rerun baseline.py to fill the 'peers' columns")
        for f in F:
            df[f + "__peer_base"] = np.nan
    cards = df[["user", "day", "role", "split", "is_weekend", "guarded"]].copy()
    cards["twin_score"] = df["twin_score"]
    cards["isolation_forest_pct"] = df["if_pct"]
    cards["autoencoder_pct"] = df["ae_pct"]
    cards["risk_level"] = df["twin_score"].map(risk_level)
    strength = pd.DataFrame({f: _strength(f, df[f + "__self_dev"], df[f + "__peer_dev"]) for f in F})
    cards["unusual_features"] = (strength >= C.REASON_MIN_DEVIATION).sum(axis=1)
    parts = [cards]
    for f in F:
        parts.append(pd.DataFrame({
            f"{f}__today": df[f],
            f"{f}__normal_self": df[f + "__base"],
            f"{f}__normal_peers": df[f + "__peer_base"],
            f"{f}__distance_self": df[f + "__self_dev"],
            f"{f}__distance_peers": df[f + "__peer_dev"],
        }))
    vol = [c for c in df.columns if c.endswith("__vol_dev")]      # v2 volume distances (model inputs)
    if vol:
        parts.append(df[vol])
    return pd.concat(parts, axis=1)


def _strength(f, s, p):
    """How unusual one feature is today. Same rule as explain.py: for counts only
    increases are suspicious, for hours both directions are."""
    s, p = s.fillna(0), p.fillna(0)
    if C.FEATURES[f][2] == "hour":
        return np.maximum(s.abs(), p.abs())
    return np.maximum(s, p)


def ae_shares(ae_bundle, cards):
    """Share of each card's Autoencoder error that comes from each feature
    (its self-distance and peer-distance inputs added together)."""
    cols = ae_bundle["columns"]
    X = np.column_stack([cards[c.replace("__self_dev", "__distance_self").replace("__peer_dev", "__distance_peers")]
                         for c in cols])
    Z = ae_bundle["scaler"].transform(np.nan_to_num(X))
    err = (ae_bundle["model"].predict(Z) - Z) ** 2
    per_feature = err[:, :len(F)] + err[:, len(F):2 * len(F)]   # columns are [self devs..., peer devs..., vol devs...]
    for j, c in enumerate(cols[2 * len(F):], start=2 * len(F)):     # a volume distance counts for its feature
        per_feature[:, F.index(c[:-len("__vol_dev")])] += err[:, j]
    total = per_feature.sum(axis=1, keepdims=True)
    return per_feature / np.where(total > 0, total, 1)


def select(cards, user=None, day=None):
    if user:
        sel = cards[cards["user"] == user]
        if sel.empty:
            raise SystemExit(f"no scored days for user {user!r} (warm-up days have no card)")
        if day:
            sel = sel[sel["day"] == pd.Timestamp(day)]
            if sel.empty:
                raise SystemExit(f"no card for {user} on {day} (not active, or still in warm-up)")
            return sel
        return sel.sort_values("day").tail(USER_DAYS)
    test = cards[cards["split"] == "test"]
    return test.nlargest(TOP_CARDS, "twin_score")


def _dist(v):
    return "n/a" if pd.isna(v) else f"{round(v, 1) + 0.0:+.1f}"   # + 0.0 turns -0.0 into 0.0


def card_rows(row, shares):
    out = []
    for i, f in enumerate(F):
        g = lambda k: row[f"{f}__{k}"]
        strong = _strength(f, pd.Series([g("distance_self")]), pd.Series([g("distance_peers")]))[0]
        out.append({
            "label": C.FEATURES[f][1], "today": fmt_value(f, g("today")),
            "self": fmt_value(f, g("normal_self")), "peers": fmt_value(f, g("normal_peers")),
            "d_self": _dist(g("distance_self")), "d_peers": _dist(g("distance_peers")),
            "ae": shares[i], "unusual": strong >= C.REASON_MIN_DEVIATION,
        })
    return out


def print_card(row, shares):
    print(f"\n  {row['user']} | {row['day']:%Y-%m-%d} | {row['role']} | {row['split']}"
          f"{' | weekend' if row['is_weekend'] else ''}")
    print(f"  risk {row['risk_level']} | twin_score {row['twin_score']:.4f} | "
          f"Isolation Forest {row['isolation_forest_pct']:.4f} | Autoencoder {row['autoencoder_pct']:.4f}")
    print(f"  {'feature':<44}{'today':>12}{'own normal':>12}{'peers':>12}{'dist own':>10}{'dist peers':>11}{'AE err':>8}")
    for r in card_rows(row, shares):
        mark = " <" if r["unusual"] else ""
        print(f"  {r['label'][:43]:<44}{r['today']:>12}{r['self']:>12}{r['peers']:>12}"
              f"{r['d_self']:>10}{r['d_peers']:>11}{r['ae']:>7.0%}{mark}")


def html_cards(sel, shares, title):
    e = html.escape
    blocks = []
    for (_, row), sh in zip(sel.iterrows(), shares):
        body = "".join(
            f"<tr class='{'hl' if r['unusual'] else ''}'><td>{e(r['label'])}</td><td>{e(r['today'])}</td>"
            f"<td>{e(r['self'])}</td><td>{e(r['peers'])}</td><td>{r['d_self']}</td><td>{r['d_peers']}</td>"
            f"<td><span class='bar' style='width:{r['ae'] * 60:.0f}px'></span>{r['ae']:.0%}</td></tr>"
            for r in card_rows(row, sh))
        blocks.append(f"""<section class="card">
<h2>{e(str(row['user']))} · {row['day']:%Y-%m-%d} <span class="badge {row['risk_level'].lower()}">{row['risk_level']}</span></h2>
<div class="meta">{e(str(row['role']))} · {row['split']} period{' · weekend' if row['is_weekend'] else ''}
{' · kept out of baseline (extreme day)' if row['guarded'] else ''} · {row['unusual_features']} unusual feature(s)</div>
<div class="scores"><div><b>{row['twin_score']:.4f}</b>twin score</div>
<div><b>{row['isolation_forest_pct']:.4f}</b>Isolation Forest</div>
<div><b>{row['autoencoder_pct']:.4f}</b>Autoencoder</div></div>
<div class="wrap"><table><tr><th>Feature</th><th>Today</th><th>Own normal</th><th>Peers' normal</th>
<th>Distance from own</th><th>Distance from peers</th><th>Share of AE error</th></tr>{body}</table></div>
</section>""")
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Daily Report Cards</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#fcfcfb;color:#0b0b0b;margin:0;padding:24px 16px;}}
main{{max-width:960px;margin:0 auto}} h1{{font-size:24px;margin:0 0 4px}} h2{{font-size:17px;margin:0 0 4px}}
p,li{{color:#52514e;line-height:1.55;font-size:14px}} .meta{{font-size:13px;color:#52514e}}
.wrap{{overflow-x:auto}} table{{border-collapse:collapse;font-size:13px;width:100%;font-variant-numeric:tabular-nums}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6e5e1;text-align:right;white-space:nowrap}}
th:first-child,td:first-child{{text-align:left}} th{{color:#52514e;font-weight:600}}
tr.hl td{{font-weight:600;background:#fdf1f0}}
.card{{border:1px solid #e6e5e1;border-radius:10px;padding:16px;margin:20px 0;background:#fff}}
.scores{{display:flex;gap:24px;flex-wrap:wrap;margin:12px 0;font-size:12px;color:#52514e}}
.scores b{{display:block;font-size:20px;color:#0b0b0b;font-variant-numeric:tabular-nums}}
.badge{{font-size:11px;padding:2px 8px;border-radius:10px;vertical-align:middle;background:#e6e5e1}}
.badge.high{{background:#e34948;color:#fff}} .badge.medium{{background:#f2b33d}}
.bar{{display:inline-block;height:8px;background:#2a78d6;border-radius:2px;margin-right:6px;vertical-align:middle}}
.note{{background:#f3f2ef;border-radius:8px;padding:12px 14px;font-size:13px;color:#52514e}}
</style></head><body><main>
<h1>ECHOWATCH · Daily report cards</h1>
<div class="meta">{e(title)}</div>
<p class="note">Each card is one person on one day. <b>Own normal</b> is that person's median over their last
{C.BASELINE_WINDOW} active days; <b>peers' normal</b> is the median of everyone in the same role over the last
{C.PEER_WINDOW} days. <b>Distance</b> is (today − normal) ÷ normal spread: 0 is a typical day and rows at
{C.REASON_MIN_DEVIATION:g}+ are highlighted. Isolation Forest and Autoencoder scores are percentiles vs training
days (0.99 = more unusual than 99% of normal days); the twin score combines both. <b>Share of AE error</b> shows which
features the Autoencoder found hardest to rebuild.</p>
{''.join(blocks)}
</main></body></html>"""


def main(out_dir, user=None, day=None):
    out_dir = Path(out_dir)
    print("[card] Building daily report cards")
    twin = pd.read_csv(out_dir / "twin.csv.gz", parse_dates=["day"])
    scores = pd.read_csv(out_dir / "scores.csv.gz", parse_dates=["day"])
    cards = build_cards(twin, scores)
    cards.to_csv(out_dir / "report_cards.csv.gz", index=False, float_format="%.4f")

    sel = select(cards, user, day)
    shares = ae_shares(joblib.load(out_dir / "models" / "twin_autoencoder.joblib"), sel)
    title = (f"{user}" + (f" on {day}" if day else f" · last {len(sel)} scored days") if user
             else f"Top {len(sel)} test-period user-days by twin score")
    (out_dir / "report_cards.html").write_text(html_cards(sel, shares, title), encoding="utf-8")
    if user:
        for (_, row), sh in zip(sel.iterrows(), shares):
            print_card(row, sh)
    print(f"  -> {len(cards):,} report cards ({len(F)} features each) in report_cards.csv.gz; "
          f"{len(sel)} shown in {out_dir / 'report_cards.html'}")
    return cards


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    p.add_argument("--user", default=None, help="show this user's cards (and print them)")
    p.add_argument("--day", default=None, help="with --user: one day, YYYY-MM-DD")
    a = p.parse_args()
    main(a.out_dir, a.user, a.day)
