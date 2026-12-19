#!/usr/bin/env python3
"""
Collusion Graph, first version (FinCo). One score per employee per day, for the team's evaluator.

A graph of relationships, rebuilt every day from the last WINDOW days (causal). Edge types:
  chat_pair        employee <-> employee chats and internal mail
  ext_unknown      employee -> an outside personal address that is not a customer's (directory) address
  ext_dealer       employee -> a dealer's mail domain (dlNNN.example.eg)
  dealer_checker   dealer -> the employee who decided the dealer's loan application
  maker_checker    loan creator -> loan approver
  merchant_touch   employee -> a merchant they edited in the Merchant Risk Engine (the merchant or its alerts)
  merchant_pair    merchant onboarder -> the risk analyst who edited that merchant or its alerts

Each edge's expected rate comes from ALL its history before the current window (updated every day,
causal), with a small pseudo-count, so a relationship never seen before can still be judged.
(v1 froze the rates at January-March: relationships formed later then stayed "surprising" for ever and
the share of very surprising days rose every month - 2.0%, 4.9%, 5.8%, 6.1% - which flooded the fused
score on May-June. Found after the first test read; see fixes_dec2026_results.md.) On each day the edge carries events, its surprise is
-log10 P(X >= count in the last WINDOW days | Poisson(expected)). Per edge type, surprises are turned into
percentiles against all January-March edge-days of that type. An employee's score for the day combines
the percentiles of the edges touching them that day (both ends of a pair get it: the team's evaluator
says graph components give every member of a group the group's score).

Inputs: communication.csv, loans.csv, app_access.csv, merchants.csv, risk_alerts.csv,
pii_directory.csv (customer e-mail addresses), dealers.csv - all things a SOC has. Never labels.

Settings chosen on April (validation): WINDOW in {30, 60}, AGG in {max, top2} (top2 = mean of the two
largest edge-type percentiles).

Usage:
    python collusion_graph.py --out outputs/collusion [--window 30 --agg max]
"""
import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

TEAM = Path(__file__).resolve().parent / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"
OUT = TEAM / "output"
TRAIN_END = pd.Timestamp("2026-03-31")
TRAIN_DAYS = 90
PSEUDO = 0.5          # pseudo-count events for an edge over its history
MIN_HISTORY_DAYS = 30
REF_DAYS = 60          # rolling reference: the previous 60 days of the same edge type  # the history behind a rate counts as at least 30 days (early January)


def edges():
    """Daily edge events: day, a, b, type, n (a and b are node ids; employees start with 'E')."""
    ev = []
    c = pd.read_csv(OUT / "communication.csv", usecols=["timestamp", "employee_id", "channel", "recipients",
                                                         "is_external"])
    c["day"] = pd.to_datetime(c.timestamp.str[:10])
    c = c.assign(r=c.recipients.astype(str).str.split(";")).explode("r")
    internal = c[~c.is_external.astype(bool) & c.r.str.match(r"^E\d{4}$", na=False)]
    ev.append(internal.assign(a=internal.employee_id, b=internal.r, type="chat_pair")[["day", "a", "b", "type"]])
    ext = c[c.is_external.astype(bool)].copy()
    pii = pd.read_csv(OUT / "pii_directory.csv", usecols=["field", "value"])
    known = set(pii[pii.field == "email"].value.str.lower())
    dom = ext.r.str.split("@").str[-1].str.lower()
    personal = dom.isin(["gmail.com", "hotmail.com", "outlook.com", "yahoo.com"])
    unk = ext[personal & ~ext.r.str.lower().isin(known)]
    ev.append(unk.assign(a=unk.employee_id, b="X:" + unk.r.str.lower(), type="ext_unknown")[["day", "a", "b", "type"]])
    dl = ext[dom.str.match(r"dl\d+\.example\.eg", na=False)]
    ev.append(dl.assign(a=dl.employee_id, b="D:" + dl.r.str.split("@").str[-1].str.extract(r"(dl\d+)")[0].str.upper(),
                        type="ext_dealer")[["day", "a", "b", "type"]])
    loans = pd.read_csv(OUT / "loans.csv", usecols=["loan_id", "dealer_id", "created_by", "approved_by", "approved_at",
                                                    "decision"])
    dec = loans[loans.approved_at.notna()].copy()
    dec["day"] = pd.to_datetime(dec.approved_at.str[:10])
    mc = dec[dec.decision == "approved"]
    ev.append(mc.assign(a=mc.created_by, b=mc.approved_by, type="maker_checker")[["day", "a", "b", "type"]])
    dd = dec[dec.dealer_id.notna()]
    ev.append(dd.assign(a="D:" + dd.dealer_id.str.upper(), b=dd.approved_by, type="dealer_checker")[["day", "a", "b", "type"]])
    app = pd.read_csv(OUT / "app_access.csv", usecols=["timestamp", "employee_id", "system", "action", "record_type",
                                                       "record_id"])
    app = app[(app.system == "Merchant Risk Engine") & (app.action == "edit")].copy()
    alerts = pd.read_csv(OUT / "risk_alerts.csv", usecols=["alert_id", "merchant_id"])
    app = app.merge(alerts, left_on="record_id", right_on="alert_id", how="left")
    app["merchant"] = np.where(app.record_type == "merchant", app.record_id, app.merchant_id)
    app = app[app.merchant.notna()]
    app["day"] = pd.to_datetime(app.timestamp.str[:10])
    ev.append(app.assign(a=app.employee_id, b="M:" + app.merchant, type="merchant_touch")[["day", "a", "b", "type"]])
    mer = pd.read_csv(OUT / "merchants.csv", usecols=["merchant_id", "onboarded_by"])
    mp = app.merge(mer, left_on="merchant", right_on="merchant_id")
    mp = mp[mp.onboarded_by != mp.employee_id]
    ev.append(mp.assign(a=mp.onboarded_by, b=mp.employee_id, type="merchant_pair")[["day", "a", "b", "type"]])
    e = pd.concat(ev, ignore_index=True)
    e = e[e.a.notna() & e.b.notna() & (e.a != e.b)]
    # undirected for employee pairs
    pair = e.type.isin(["chat_pair", "maker_checker", "merchant_pair"])
    lo, hi = np.minimum(e.a, e.b), np.maximum(e.a, e.b)
    e.loc[pair, "a"], e.loc[pair, "b"] = lo[pair], hi[pair]
    return e.groupby(["type", "a", "b", "day"]).size().rename("n").reset_index()


def surprises(daily, window, rate_from="history"):
    """Per edge and event day: events in the last `window` days (today included) and their Poisson surprise.
    rate_from="history": expected rate from all the edge's events before the window (causal, updated daily);
    rate_from="train": from January-March only (v1)."""
    daily = daily.sort_values(["type", "a", "b", "day"]).reset_index(drop=True)
    gid = daily.groupby(["type", "a", "b"], sort=False).ngroup().values.astype(np.int64)
    dnum = (daily.day - pd.Timestamp("2026-01-01")).dt.days.values.astype(np.int64)
    key = gid * 100000 + dnum
    csum = np.concatenate([[0], np.cumsum(daily.n.values)])            # csum[i] = events in rows < i
    first = np.searchsorted(key, gid * 100000, side="left")             # first row of the edge
    lo = np.searchsorted(key, key - (window - 1), side="left")          # first row inside the window
    i = np.arange(len(daily))
    daily["count"] = csum[i + 1] - csum[lo]
    daily["n_before"] = csum[lo] - csum[first]
    if rate_from == "train":
        tr = daily[daily.day <= TRAIN_END].groupby(["type", "a", "b"])["n"].sum().rename("n_train")
        daily = daily.merge(tr, on=["type", "a", "b"], how="left").fillna({"n_train": 0})
        mu = (daily.n_train + PSEUDO) / TRAIN_DAYS * window
    else:
        elapsed = np.maximum(dnum + 1 - window, MIN_HISTORY_DAYS)
        mu = (daily.n_before + PSEUDO) / elapsed * window
    sf = stats.poisson.logsf(daily["count"].values - 1, mu)
    daily["surprise"] = np.clip(-sf / np.log(10), 0, 50)
    return daily


def employee_scores(daily, agg, reference="train"):
    """reference="train": percentiles vs all January-March edge-days of the type (v1).
    reference="rolling": vs the type's edge-days of the previous REF_DAYS days (causal, adapts, skips warm-up)."""
    tr = daily.day <= TRAIN_END
    daily["pct"] = 0.0
    for t, grp in daily.groupby("type"):
        if reference == "train":
            ref = np.sort(grp.loc[tr[grp.index], "surprise"].values)
            if len(ref):
                daily.loc[grp.index, "pct"] = np.searchsorted(ref, grp.surprise.values, side="right") / len(ref)
            continue
        days = np.sort(grp.day.unique())
        for d in days:
            past = grp[(grp.day < d) & (grp.day >= d - pd.Timedelta(days=REF_DAYS))].surprise.values
            today = grp.day == d
            if len(past) >= 20:
                ref = np.sort(past)
                daily.loc[grp.index[today.values], "pct"] = np.searchsorted(
                    ref, grp.loc[today, "surprise"].values, side="right") / len(ref)
    ends = pd.concat([daily[["day", "type", "pct"]].assign(employee_id=daily.a),
                      daily[["day", "type", "pct"]].assign(employee_id=daily.b)])
    ends = ends[ends.employee_id.str.match(r"^E\d{4}$")]
    per_type = ends.groupby(["employee_id", "day", "type"]).pct.max().reset_index()
    if agg == "max":
        s = per_type.groupby(["employee_id", "day"]).pct.max()
    else:
        s = per_type.groupby(["employee_id", "day"]).pct.apply(lambda x: np.sort(x.values)[-2:].mean())
    top = per_type.loc[per_type.groupby(["employee_id", "day"]).pct.idxmax(), ["employee_id", "day", "type"]]
    out = s.rename("score").reset_index().merge(top.rename(columns={"type": "top_edge"}), on=["employee_id", "day"])
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--window", type=int, default=None)
    p.add_argument("--agg", default=None, choices=["max", "top2"])
    p.add_argument("--rate-from", default="history", choices=["history", "train"])
    p.add_argument("--reference", default="rolling", choices=["rolling", "train"])
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    daily = edges()
    print(f"{len(daily):,} edge-days; edge types: {daily.type.value_counts().to_dict()}")
    combos = [(a.window, a.agg)] if a.window and a.agg else list(itertools.product([30, 60], ["max", "top2"]))
    for w, ag in combos:
        s = employee_scores(surprises(daily.copy(), w, a.rate_from), ag, a.reference)
        for split, lo, hi in (("val", "2026-04-01", "2026-04-30"), ("test", "2026-05-01", "2026-06-30")):
            x = s[(s.day >= lo) & (s.day <= hi)]
            x.assign(day=x.day.dt.strftime("%Y-%m-%d"))[["employee_id", "day", "score"]].to_csv(
                out / f"collusion_w{w}_{ag}_{split}.csv", index=False)
        s.assign(day=s.day.dt.strftime("%Y-%m-%d")).to_csv(out / f"collusion_w{w}_{ag}_all.csv.gz", index=False)
        print(f"window {w}, {ag}: {len(s):,} employee-days scored")


if __name__ == "__main__":
    main()
