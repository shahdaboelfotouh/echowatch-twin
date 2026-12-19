#!/usr/bin/env python3
"""
Step 3 - The Digital Twin: per-user behavioural baselines and deviations.

Analogy: your bank knows you usually spend ~200 EGP at a cafe near home, so a
20,000 EGP purchase abroad at 3 AM stands out. The twin does the same for each
employee's work habits.

For every user, and for every day, the twin looks ONLY at that user's past
(the previous BASELINE_WINDOW active days - never the future) and computes:
  * baseline  = the user's median for each feature
  * spread    = the user's interquartile range (IQR), floored so rare
                behaviours (e.g. never used USB) don't divide by zero
  * self deviation = (today - baseline) / spread

It also compares the user with peers in the same LDAP role:
  * peer deviation = (today - role baseline) / role spread
  This catches users whose own baseline is already unusual for their job.

Poisoning guard (important for slow insiders - see Red/Blue loop in proposal):
  days that are extremely far from normal are NOT added to the baseline, so an
  insider can't gradually "teach" the twin that exfiltration is normal.

v2 improvements (config.IMPROVEMENTS, all off by default):
  sparse_poisson  a count the user almost never has (spread below the floor) is scored by how
                  unlikely today's count is under the user's usual rate, with the peer rate as
                  a prior, instead of "1 spread per event"
  volume          total events on each exfiltration channel over the last VOLUME_WINDOW days vs
                  the user's rate BEFORE that window (catches "every day just under 3 spreads"
                  and slow ramps that the rolling baseline would absorb)
  rebaseline      an LDAP role change, or a sustained shift in a non-sensitive feature, restarts
                  the user's self baseline (logged to baseline_changes.csv for review)
  peer_fallback   users without a ready baseline (new joiners, just after a restart) are scored
                  against peers; roles under PEER_MIN_USERS use the department, then the whole
                  company; weekend days are compared with weekend days
  daytype         workdays, days off (weekends, public holidays) and Ramadan workdays each get their
                  own baseline; a day off or Ramadan day without enough own history of that type is
                  scored against peers on the same day type (role, then whole company). Workdays
                  are scored as before. Independent of peer_fallback.

Usage:
    python baseline.py --out-dir outputs
Outputs:
    outputs/twin.csv.gz          values, self/peer baselines, self/peer deviations per user-day
    outputs/twin_profiles.json   each user's current twin (for the dashboard)
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import config as C

F = C.FEATURE_NAMES
FLOORS = pd.Series({f: C.FEATURES[f][0] for f in F})


def _rolling(values, groups, window, min_periods, q=None, how=None):
    """Past-only rolling median (q=None), quantile q, or how="mean"/"var", computed per group."""
    shifted = values.groupby(groups, sort=False).shift(1)          # exclude today
    roll = shifted.groupby(groups, sort=False).rolling(window, min_periods=min_periods)
    out = getattr(roll, how)() if how else roll.median() if q is None else roll.quantile(q)
    return out.droplevel(0).sort_index()


def _rolling_now(values, groups, window, how="sum"):
    """Rolling statistic per group INCLUDING today (min 1 day); how="count" counts non-missing days."""
    if how == "count":
        values, how = values.notna().astype(float), "sum"
    roll = values.groupby(groups, sort=False).rolling(window, min_periods=1)
    return getattr(roll, how)().droplevel(0).sort_index()


def _deviation(x, base, spread):
    spread = spread.clip(lower=FLOORS, axis=1)
    return ((x - base) / spread).clip(-C.DEVIATION_CLIP, C.DEVIATION_CLIP)


def self_baseline(feat):
    X = feat[F].astype(float)
    users = feat["user"]

    def stats(values):
        med = _rolling(values, users, C.BASELINE_WINDOW, C.MIN_HISTORY)
        iqr = (_rolling(values, users, C.BASELINE_WINDOW, C.MIN_HISTORY, 0.75)
               - _rolling(values, users, C.BASELINE_WINDOW, C.MIN_HISTORY, 0.25))
        return med, iqr

    # pass 1: plain baseline, find extreme days
    med, iqr = stats(X)
    dev = _deviation(X, med, iqr)
    guarded = dev.abs().max(axis=1) > C.GUARD_THRESHOLD
    # pass 2: rebuild the baseline WITHOUT the extreme days
    Xg = X.mask(guarded)
    med, iqr = stats(Xg)
    dev = _deviation(X, med, iqr)
    warmup = med.isna().any(axis=1)
    return med, iqr, dev, warmup, guarded, Xg


def peer_baseline(feat, Xg):
    """Role-level baseline from the guarded history of everyone in the role."""
    df = Xg.assign(role=feat["role"].values, day=feat["day"].values)
    by = df.groupby(["role", "day"], sort=True)[F]
    daily_med = by.median()
    daily_iqr = by.quantile(0.75) - by.quantile(0.25)
    roles = daily_med.index.get_level_values("role")

    def roll(frame):
        frame = frame.reset_index(drop=True)
        r = pd.Series(roles)
        return _rolling(frame, r, C.PEER_WINDOW, C.PEER_MIN_HISTORY)

    keys = daily_med.index.to_frame(index=False)
    base = pd.concat([keys, roll(daily_med)], axis=1)
    spread = pd.concat([keys, roll(daily_iqr)], axis=1)
    left = feat[["role", "day"]]
    pb = left.merge(base, on=["role", "day"], how="left")[F]
    ps = left.merge(spread, on=["role", "day"], how="left")[F]
    return pb, ps


def build_profiles(twin, feat, primary_pc):
    profiles = {}
    ready = twin[~twin["warmup"]]
    last = ready.groupby("user").tail(1).set_index("user")
    active = feat.groupby("user")["day"].agg(["size", "min", "max"])
    for user, row in last.iterrows():
        base = {f: round(float(row[f + "__base"]), 2) for f in F}
        profiles[user] = {
            "user": user,
            "role": row["role"],
            "primary_pc": primary_pc.get(user),
            "active_days": int(active.loc[user, "size"]),
            "first_seen": str(active.loc[user, "min"].date()),
            "last_seen": str(active.loc[user, "max"].date()),
            "baseline_as_of": str(row["day"].date()),
            "typical_hours": {"start": base["first_activity_hour"], "end": base["last_activity_hour"]},
            "baseline": base,
            "guarded_days": int(twin.loc[twin["user"] == user, "guarded"].sum()),
        }
    return profiles


# ============================================================== v2 (config.IMPROVEMENTS)
COUNTS = [f for f in F if C.FEATURES[f][2] == "count"]


def _key(*cols):
    """One integer group id per distinct combination of the given columns."""
    return pd.DataFrame({i: np.asarray(c) for i, c in enumerate(cols)}).groupby(
        list(range(len(cols))), sort=False).ngroup()


def _self_stats(X, key):
    med = _rolling(X, key, C.BASELINE_WINDOW, C.MIN_HISTORY)
    iqr = (_rolling(X, key, C.BASELINE_WINDOW, C.MIN_HISTORY, 0.75)
           - _rolling(X, key, C.BASELINE_WINDOW, C.MIN_HISTORY, 0.25))
    return med, iqr


def _restarts(feat, dev, role_change):
    """Rows where the self baseline restarts: LDAP role changes and, with cool-down, sustained benign shifts."""
    n = len(feat)
    restart = role_change.values.copy()
    prev_role = feat.groupby("user")["role"].shift(1)
    log = [{"user": u, "first_day": d.date(), "reason": "role change (LDAP)", "features": f"{a} -> {b}"}
           for u, d, a, b in zip(feat.loc[role_change, "user"], feat.loc[role_change, "day"],
                                 prev_role[role_change], feat.loc[role_change, "role"])]
    if not C.on("rebaseline"):
        return restart, log
    users = feat["user"]
    up_n = _rolling_now((dev > C.SHIFT_MIN_DEVIATION).astype(float), users, C.SHIFT_WINDOW)
    dn_n = _rolling_now((dev < -C.SHIFT_MIN_DEVIATION).astype(float), users, C.SHIFT_WINDOW)
    sens = [f for f in F if f in C.SENSITIVE_FEATURES]
    benign = [f for f in F if f not in sens]
    shifted = pd.concat([up_n[benign] >= C.SHIFT_MIN_DAYS, dn_n >= C.SHIFT_MIN_DAYS], axis=1)
    # any sensitive feature above SHIFT_MIN_DEVIATION in the window blocks a restart
    trigger = (shifted.any(axis=1) & ~(up_n[sens] > 0).any(axis=1)).values
    names = shifted.T.groupby(level=0).any().T[F].values        # feature -> shifted (either direction)
    u, pos = users.values, feat.groupby("user").cumcount().values
    last_u, last_p = None, -10**9
    for i in range(n):
        if u[i] != last_u:
            last_u, last_p = u[i], -10**9
        if restart[i]:
            last_p = pos[i]
        elif trigger[i] and pos[i] - last_p >= C.BASELINE_WINDOW and i + 1 < n and u[i + 1] == u[i]:
            restart[i + 1] = True                                # the new normal starts tomorrow
            last_p = pos[i] + 1
            log.append({"user": u[i], "first_day": feat["day"].iat[i + 1].date(),
                        "reason": "sustained shift (needs analyst confirmation)",
                        "features": ", ".join(f for f, hit in zip(F, names[i]) if hit)})
    return restart, log


def day_types(feat):
    """0 workday | 1 day off (weekend or public holiday) | 2 Ramadan workday (config calendar)."""
    day = pd.to_datetime(feat["day"])
    off = feat["is_weekend"].astype(bool).values
    if C.PUBLIC_HOLIDAYS:
        off = off | day.dt.normalize().isin(pd.to_datetime(C.PUBLIC_HOLIDAYS)).values
    ramadan = np.zeros(len(feat), dtype=bool)
    for first, last in C.RAMADAN_PERIODS:
        ramadan |= day.between(pd.Timestamp(first), pd.Timestamp(last)).values
    return pd.Series(np.where(off, 1, np.where(ramadan, 2, 0)), index=feat.index)


def _peer_stats(feat, Xg, group, daytype):
    """Rolling peer median, IQR and mean rate per (group, day type), mapped back to each user-day.
    Workday groups need PEER_MIN_HISTORY earlier days; with daytype on, days-off and Ramadan groups
    need only DAYTYPE_PEER_MIN_HISTORY (they are rarer, and each one already pools many people)."""
    df = Xg.assign(_g=np.asarray(group), _t=np.asarray(daytype), day=feat["day"].values)
    by = df.groupby(["_g", "_t", "day"], sort=True)[F]
    daily = {"base": by.median(), "spread": by.quantile(0.75) - by.quantile(0.25), "rate": by.mean()}
    keys = daily["base"].index.to_frame(index=False)
    gk = keys.groupby(["_g", "_t"], sort=False).ngroup()
    left = df[["_g", "_t", "day"]]
    typed = C.on("daytype")
    min_p = min(C.PEER_MIN_HISTORY, C.DAYTYPE_PEER_MIN_HISTORY) if typed else C.PEER_MIN_HISTORY
    # earlier group-days of the same type; workday groups still need the full PEER_MIN_HISTORY
    need = np.where(keys["_t"].values == 0, C.PEER_MIN_HISTORY, min_p)
    short = keys.groupby(gk, sort=False).cumcount().values < need
    out = {}
    for name, frame in daily.items():
        rolled = _rolling(frame.reset_index(drop=True), gk, C.PEER_WINDOW, min_p,
                          how="mean" if name == "rate" else None)
        if typed:
            rolled = rolled.mask(pd.Series(short, index=rolled.index), np.nan)
        out[name] = left.merge(pd.concat([keys, rolled], axis=1), on=["_g", "_t", "day"], how="left")[F]
    return out


def peer_levels(feat, Xg, daytype):
    """Peer baseline per user-day from the first level that is ready: role, department, company.
    With daytype on (and peer_fallback off), the company level is used only for days off and
    Ramadan days whose role has no ready baseline of that day type; workdays are unchanged."""
    levels = [("role", feat["role"])]
    company_off_only = False
    small_roles = C.on("peer_fallback") or C.on("smallrole_peer")
    if small_roles:
        if "department" in feat:
            levels.append(("department", feat["department"]))
        levels.append(("company", pd.Series("all", index=feat.index)))
    elif C.on("daytype"):
        levels.append(("company", pd.Series("all", index=feat.index)))
        company_off_only = True
    out = {k: pd.DataFrame(np.nan, index=feat.index, columns=F) for k in ("base", "spread", "rate")}
    level = pd.Series("", index=feat.index, dtype=object)
    for i, (name, grp) in enumerate(levels):
        st = _peer_stats(feat, Xg, grp, daytype)
        big = grp.map(feat.groupby(grp)["user"].nunique()) >= C.PEER_MIN_USERS
        last = i == len(levels) - 1
        take = (level == "") & st["base"].notna().all(axis=1) & (big | last | (not small_roles))
        if company_off_only and name == "company":
            take = take & (np.asarray(daytype) != 0)
        for k in out:
            out[k].loc[take] = st[k].loc[take].values
        level[take] = name
    return out, level


def _poisson_z(x, rate):
    """Upward surprise of count x under Poisson(rate), as a normal z (>= 0, clipped)."""
    rate = np.maximum(rate, C.POISSON_MIN_RATE)
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        z = stats.norm.isf(np.exp(stats.poisson.logsf(x - 1, rate)))       # P(X >= x)
    return np.clip(np.nan_to_num(z, nan=0.0, posinf=C.DEVIATION_CLIP), 0, C.DEVIATION_CLIP)


def _sparse_dev(dev, X, spread, rate):
    """Replace the spread distance by the Poisson z on count cells whose spread is below the floor."""
    dev = dev.copy()
    for f in COUNTS:
        x, r = X[f].values, rate[f].values
        cell = (spread[f].values < FLOORS[f]) & ~np.isnan(r)
        z = np.where(x > r, _poisson_z(x, np.nan_to_num(r)), np.minimum(dev[f].values, 0))
        dev[f] = np.where(cell, z, dev[f].values)
    return dev


def volume_devs(feat, X, Xg, peer_rate):
    """Events on each exfiltration channel over the last VOLUME_WINDOW days vs the anchored rate before it."""
    users = feat["user"]
    out = {}
    m = C.POISSON_PRIOR_DAYS
    for f in [f for f in C.VOLUME_FEATURES if f in F]:
        total = _rolling_now(X[f], users, C.VOLUME_WINDOW)
        n = _rolling_now(X[f], users, C.VOLUME_WINDOW, "count")
        anchor = Xg[f].groupby(users, sort=False).shift(C.VOLUME_WINDOW)     # days before the window
        a_n = _rolling_now(anchor, users, C.ANCHOR_WINDOW, "count")
        a_n = a_n.where(a_n >= C.ANCHOR_MIN_DAYS, 0)
        a_mean = _rolling_now(anchor, users, C.ANCHOR_WINDOW, "mean").where(a_n > 0, 0).fillna(0)
        a_var = _rolling_now(anchor, users, C.ANCHOR_WINDOW, "var").where(a_n > 0, 0).fillna(0)
        p = peer_rate[f]
        pm = pd.Series(np.where(p.notna(), m, 0.0), index=feat.index)
        rate = (a_mean * a_n + pm * p.fillna(0)) / (a_n + pm).replace(0, np.nan)   # NaN: no anchor, no peers
        var = np.maximum(np.maximum(a_var, rate), C.VOLUME_VAR_FLOOR)
        expected = n * rate
        dev = ((total - expected) / np.sqrt(n * var)).clip(-C.DEVIATION_CLIP, C.DEVIATION_CLIP)
        # charge the build-up only to days that add to it: otherwise one benign burst keeps the
        # score high for VOLUME_WINDOW days, which floods method A's unusual-day count
        out[f + "__vol_dev"] = dev.where(X[f] > rate, 0).clip(lower=0)
        out[f + "__vol_total"] = total
        out[f + "__vol_expected"] = expected
    return pd.DataFrame(out, index=feat.index)


def _train_end(feat):
    """Last train day, by the same rule as models.time_split (before warm-up removal)."""
    if C.FIXED_SPLIT:
        return pd.Timestamp(C.FIXED_SPLIT[0])
    days = np.sort(feat["day"].unique())
    frac = C.SPLIT_FRACTIONS[0] if C.on("three_way_split") else C.TRAIN_FRACTION
    return pd.Timestamp(days[max(0, int(len(days) * frac) - 1)])


def role_matches(feat, X):
    """Issue 7: days from which a person is moved to the peer group of the role they now resemble."""
    users, roles = feat["user"], feat["role"]
    train = (feat["day"] <= _train_end(feat)).values
    tr = X[train].assign(_r=roles[train].values).groupby("_r")
    prof_med = tr.median()
    prof_iqr = (tr.quantile(0.75) - tr.quantile(0.25)).clip(lower=FLOORS, axis=1)
    big = feat[train].groupby("role")["user"].nunique()
    cand = [r for r in prof_med.index if big.get(r, 0) >= 3]          # roles with a real profile
    dist = {}
    for r in cand:
        z = ((X - prof_med.loc[r]) / prof_iqr.loc[r]).abs().clip(upper=C.ROLE_MATCH_CAP).mean(axis=1)
        dist[r] = _rolling_now(z, users, C.ROLE_MATCH_WINDOW, "mean")
    D = pd.DataFrame(dist, index=feat.index)
    n = _rolling_now(pd.Series(1.0, index=feat.index), users, C.ROLE_MATCH_WINDOW)
    own = pd.Series(np.nan, index=feat.index)
    for r in cand:
        own[roles == r] = D.loc[roles == r, r]
    others = D.copy()
    for r in cand:
        others.loc[roles == r, r] = np.inf
    best_role = others.idxmin(axis=1)
    best = others.min(axis=1)
    hit = ((n >= C.ROLE_MATCH_MIN_DAYS) & own.notna() & (best <= C.ROLE_MATCH_MAX_DIST)
           & (best <= C.ROLE_MATCH_RATIO * own) & ~train)
    new_role = roles.copy()
    moves, log = pd.Series(False, index=feat.index), []
    u, pos = users.values, feat.groupby("user").cumcount().values
    # a role change HR recorded (LDAP / transfer) starts the same cool-down as a match, and clears any match
    recorded = (roles.ne(feat.groupby("user")["role"].shift(1)) & (feat.groupby("user").cumcount() > 0)).values
    if "org_change" in feat:
        recorded = recorded | feat["org_change"].astype(bool).values
    cur_u, cur_role, last_p = None, None, -10**9
    hit_v, best_v = hit.values, best_role.values
    for i in range(len(feat)):
        if u[i] != cur_u:
            cur_u, cur_role, last_p = u[i], None, -10**9
        if recorded[i]:
            cur_role, last_p = None, pos[i]
        if cur_role is not None:
            new_role.iat[i] = cur_role
        if hit_v[i] and pos[i] - last_p >= C.BASELINE_WINDOW and best_v[i] != new_role.iat[i] \
                and i + 1 < len(feat) and u[i + 1] == u[i]:
            cur_role, last_p = best_v[i], pos[i] + 1
            moves.iat[i + 1] = True
            log.append({"user": u[i], "first_day": feat["day"].iat[i + 1].date(),
                        "reason": "looks like another role (needs analyst confirmation)",
                        "features": f"{roles.iat[i]} -> {best_v[i]}"})
    return new_role, moves, log


def twin_v2(feat):
    X = feat[F].astype(float)
    users = feat["user"]
    typed = C.on("daytype")
    weekend_split = typed or (C.on("peer_fallback") and C.SEPARATE_WEEKEND_BASELINE)
    # without daytype this is exactly the old behaviour (is_weekend, or a single day type)
    daytype = (day_types(feat) if typed else feat["is_weekend"]) if weekend_split else pd.Series(0, index=feat.index)
    role_change = feat["role"].ne(feat.groupby("user")["role"].shift(1)) & (feat.groupby("user").cumcount() > 0)
    if "org_change" in feat:     # an HR-recorded team transfer (FinCo context.csv) restarts the baseline too
        role_change = role_change | feat["org_change"].astype(bool)

    match_log = []
    if C.on("role_match"):
        new_role, moved, match_log = role_matches(feat, X)
        feat = feat.assign(role=new_role.values)          # peer group = the role they now resemble
        role_change = role_change | moved

    # pass 1 (as v1): plain baseline -> sustained shifts -> restart points ("epochs")
    epoch = role_change.astype(int).groupby(users).cumsum()
    med, iqr = _self_stats(X, _key(users, epoch, daytype))
    restart, changes = _restarts(feat, _deviation(X, med, iqr), role_change)
    changes = changes + match_log
    epoch = pd.Series(restart.astype(int), index=feat.index).groupby(users).cumsum()
    key = _key(users, epoch, daytype)

    # poisoning guard (as v1), within each epoch
    med, iqr = _self_stats(X, key)
    extreme = _deviation(X, med, iqr).abs() > C.GUARD_THRESHOLD
    guarded = extreme.any(axis=1)
    # guard_cell: keep the day's normal features in the history, drop only the extreme ones
    Xg = X.mask(extreme) if C.on("guard_cell") else X.mask(guarded)
    med, iqr = _self_stats(Xg, key)
    self_dev = _deviation(X, med, iqr)
    if C.on("habit_range"):
        lo = _rolling(Xg, key, C.BASELINE_WINDOW, C.MIN_HISTORY, C.HABIT_LOW)
        hi = _rolling(Xg, key, C.BASELINE_WINDOW, C.MIN_HISTORY, C.HABIT_HIGH)
        sp = iqr.clip(lower=FLOORS, axis=1)
        above = ((X - hi) / sp).clip(lower=0)
        below = ((X - lo) / sp).clip(upper=0)
        hours = [f for f in F if C.FEATURES[f][2] == "hour"]
        hab = above.copy()
        hab[hours] = above[hours] + below[hours]
        rest = [f for f in F if f not in hours]
        hab[rest] = above[rest].where(X[rest] >= med[rest], self_dev[rest])   # drops keep the old distance
        self_dev = hab.where(med.notna(), self_dev).clip(-C.DEVIATION_CLIP, C.DEVIATION_CLIP)
    warm_self = med.isna().any(axis=1)

    peer, level = peer_levels(feat, Xg, daytype)
    peer_dev = _deviation(X, peer["base"], peer["spread"])
    if C.on("sparse_poisson"):
        m = C.POISSON_PRIOR_DAYS
        mean = _rolling(Xg, key, C.BASELINE_WINDOW, 1, how="mean").fillna(0)
        n = Xg.notna().astype(float).groupby(key, sort=False).shift(1).fillna(0)
        n = _rolling_now(n, key, C.BASELINE_WINDOW)
        pr = peer["rate"]
        pm = pd.DataFrame(np.where(pr.notna(), m, 0.0), index=pr.index, columns=F)
        own = (mean * n + pr.fillna(0) * pm) / (n + pm).replace(0, np.nan)
        self_dev = _sparse_dev(self_dev, X, iqr, own)
        peer_dev = _sparse_dev(peer_dev, X, peer["spread"], pr)

    peer_only = warm_self & (level != "")
    if not (C.on("peer_fallback") or C.on("joiner_peer")):
        # daytype: a day off / Ramadan day without enough own history of that type is judged by
        # peers on the same day type; workdays keep the old warm-up rule
        peer_only = peer_only & (pd.Series(np.asarray(daytype) != 0, index=feat.index) if typed else False)
    if peer_only.any():
        rows = pd.DataFrame(np.repeat(peer_only.values[:, None], len(F), axis=1), index=feat.index, columns=F)
        self_dev = self_dev.mask(rows, peer_dev)
        med = med.mask(rows, peer["base"])
        iqr = iqr.mask(rows, peer["spread"])
    warmup = warm_self & ~peer_only
    vol = volume_devs(feat, X, Xg, peer["rate"]) if C.on("volume") else pd.DataFrame(index=feat.index)

    if C.on("context"):
        # a recorded business reason explains only the behaviour it covers (config.CONTEXT_EXPLAINS)
        explained = pd.DataFrame(False, index=feat.index, columns=F)
        for col, feats in C.CONTEXT_EXPLAINS.items():
            if col in feat:
                on_day = feat[col].fillna(0).astype(bool).values
                for f in feats:
                    if f in F:
                        explained.loc[on_day, f] = True
        hours = [f for f in F if C.FEATURES[f][2] == "hour"]
        for dev in (self_dev, peer_dev):
            dev[hours] = dev[hours].mask(explained[hours], 0.0)
            rest = [f for f in F if f not in hours]
            dev[rest] = dev[rest].mask(explained[rest], dev[rest].clip(upper=0))
    if C.on("upward_only"):
        # a drop in a count or volume (fewer emails than usual) is not suspicious by itself;
        # hours keep both directions
        up = [f for f in F if C.FEATURES[f][2] in ("count", "logsize", "logcount", "share")]
        self_dev[up] = self_dev[up].clip(lower=0)
        peer_dev[up] = peer_dev[up].clip(lower=0)
    twin = feat[["user", "day", "role", "is_weekend"]].copy()
    twin["warmup"] = warmup.values
    twin["guarded"] = guarded.values
    twin["peer_only"] = peer_only.values
    twin["peer_level"] = level.values
    twin["baseline_restart"] = restart
    twin["day_type"] = np.asarray(daytype)
    twin = pd.concat([twin, X, med.add_suffix("__base"), iqr.add_suffix("__spread"),
                      self_dev.add_suffix("__self_dev"), peer_dev.add_suffix("__peer_dev"),
                      peer["base"].add_suffix("__peer_base"), vol], axis=1)
    return twin, pd.DataFrame(changes, columns=["user", "first_day", "reason", "features"])


def main(out_dir):
    out_dir = Path(out_dir)
    t0 = time.time()
    print("[3/5] Building Digital Twin baselines")
    feat = pd.read_csv(out_dir / "features.csv.gz", parse_dates=["day"])
    feat = feat.sort_values(["user", "day"]).reset_index(drop=True)

    if any(C.on(n) for n in ("sparse_poisson", "volume", "rebaseline", "peer_fallback", "daytype", "upward_only",
                               "guard_cell", "joiner_peer", "smallrole_peer", "context",
                               "role_match", "habit_range")):
        twin, changes = twin_v2(feat)
        changes.to_csv(out_dir / "baseline_changes.csv", index=False)
        warmup, guarded = twin["warmup"], twin["guarded"]
        print(f"  v2: {int(twin['peer_only'].sum()):,} user-days scored against peers only; "
              f"{len(changes)} baseline restarts -> baseline_changes.csv; peer level used: "
              f"{twin.loc[~twin['warmup'], 'peer_level'].value_counts().to_dict()}")
    else:
        med, iqr, self_dev, warmup, guarded, Xg = self_baseline(feat)
        peer_base, peer_spread = peer_baseline(feat, Xg)
        peer_dev = _deviation(feat[F].astype(float), peer_base, peer_spread)

        twin = feat[["user", "day", "role", "is_weekend"]].copy()
        twin["warmup"] = warmup.values
        twin["guarded"] = guarded.values
        parts = [twin, feat[F],
                 med.add_suffix("__base"), iqr.add_suffix("__spread"),
                 self_dev.add_suffix("__self_dev"), peer_dev.add_suffix("__peer_dev"),
                 peer_base.add_suffix("__peer_base")]   # peer normal, shown on the daily report card
        twin = pd.concat(parts, axis=1)
    twin.to_csv(out_dir / "twin.csv.gz", index=False, float_format="%.4f")

    primary = pd.read_csv(out_dir / "primary_pc.csv", index_col=0)["primary_pc"].to_dict()
    profiles = build_profiles(twin, feat, primary)
    with open(out_dir / "twin_profiles.json", "w") as f:
        json.dump(profiles, f, indent=2)

    print(f"  -> {(~warmup).sum():,} of {len(twin):,} user-days have a ready twin "
          f"({warmup.sum():,} warm-up); {guarded.sum():,} extreme days kept out of baselines "
          f"({time.time() - t0:.1f}s)")
    return twin


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    a = p.parse_args()
    main(a.out_dir)
