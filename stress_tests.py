#!/usr/bin/env python3
"""
Stress tests that the original datasets cannot answer: a capable insider who knows
the system, and a legitimate role change. Both inject behaviour into BENIGN users'
TEST-period days, so the training period (and the models fitted on it) is untouched,
and compare v1 (three_way_split only) with v2 (all improvements) on the same data.

  evasion      attacker profiles (ATTACK_PROFILES), each on its own group of users and in
               its own run (so attackers do not crowd each other out of the queue).
               Exfiltration goes to EXFIL_FEATURES. The attacker knows their own
               median and spread (worst case: they read the docs / the code):
                 loud              3 days far above normal (control)
                 under_threshold   20 days, each just under 3 spreads (never "unusual" on any day)
                 ramp              40 days, rising slowly from 0.25 to ~6 spreads
                 first_time        2 mild days: first USB use + a few files + one leak-site visit
               Metric: attacked users with at least one attack day in the alert queue.
  role-change  ROLE_CHANGE_USERS benign users take over the behaviour of a user in a
               different role from day 10 of the test period on (their later days are
               copied from that user). "announced": LDAP shows the new role.
               "unannounced": same title, new duties. Metric: alerts on those users in
               the 30 active days after the change (all of them are false alerts).

Results are synthetic stress tests of the mechanism, not field results.

Usage (after a v2 run, which provides features with departments):
    python stress_tests.py evasion     --dataset fintech --source outputs/fintech_v2
    python stress_tests.py role-change --dataset fintech --source outputs/fintech_v2
Outputs:
    outputs/stress/<dataset>/<test>_results.csv
"""
import argparse
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

import config as C

F = C.FEATURE_NAMES
VARIANTS = {"v1": ["three_way_split"], "v2": list(C.IMPROVEMENTS),
            # v2-lite: decided on SandboxPay before r4.2 was read (outputs/v2_lite_decision.md)
            "v2-lite": list(C.LITE_IMPROVEMENTS),
            # Dec 2026: v3 and the two switches tested on top of it
            "v3": list(C.V3_IMPROVEMENTS),
            "v3+role_match": list(C.V3_IMPROVEMENTS) + ["role_match"],
            "v3+habit_range": list(C.V3_IMPROVEMENTS) + ["habit_range"],
            "v3+both": list(C.V3_IMPROVEMENTS) + ["role_match", "habit_range"]}
# --variants picks a subset (default: all)
EXFIL_FEATURES = ["usb_connects", "file_copies"] + (["customer_records_viewed"] if C.FINTECH else [])
ATTACK_PROFILES = ("loud", "under_threshold", "ramp", "first_time")
USERS_PER_PROFILE = 10
ROLE_CHANGE_USERS = 20
AFTER_DAYS = 30
SEED = C.RANDOM_SEED


def _set_variant(name):
    for k in C.IMPROVEMENTS:
        C.IMPROVEMENTS[k] = False
    C.enable_improvements(VARIANTS[name])


def _test_start(feat):
    """First test day under three_way_split (same rule as models.time_split, before warm-up removal)."""
    days = np.sort(feat["day"].unique())
    return pd.Timestamp(days[int(len(days) * sum(C.SPLIT_FRACTIONS[:2]))])


def _benign_users(feat, labels, rng, n, min_days):
    t0 = _test_start(feat)
    act = feat[feat["day"] >= t0].groupby("user").size()
    pool = sorted(set(act[act >= min_days].index) - set(labels["user"]))
    return list(rng.choice(pool, size=min(n, len(pool)), replace=False))


def _run(variant, src, feat, labels, out):
    """baseline + models on modified features with one variant; returns scored rows with labels."""
    import baseline, models
    _set_variant(variant)
    out.mkdir(parents=True, exist_ok=True)
    feat.to_csv(out / "features.csv.gz", index=False, float_format="%.4f")
    labels.to_csv(out / "labels.csv", index=False)
    shutil.copy(src / "primary_pc.csv", out / "primary_pc.csv")
    baseline.main(out)
    models.main(out)
    s = pd.read_csv(out / "scores.csv.gz", parse_dates=["day"])
    s = s.merge(labels[["user", "day", "scenario"]].assign(y=1), on=["user", "day"], how="left")
    return s.fillna({"y": 0, "scenario": 0}).astype({"y": int, "scenario": int})


def _queues(s, period="test"):
    """Alert queues of the period (top ALERT_BUDGET of its user-days): twin, twin + A, and twin + A + C."""
    from combine import split3_budget, split_budget
    from temporal import add_temporal_scores
    t = add_temporal_scores(s)
    t = t[t["split"] == period].sort_values(["user", "day"]).reset_index(drop=True)
    k = max(1, math.ceil(C.ALERT_BUDGET * len(t)))
    tie = np.random.default_rng(SEED).random(len(t))
    q = {"twin": np.zeros(len(t), bool)}
    q["twin"][np.lexsort((tie, -t["twin_score"].values))[:k]] = True
    q["twin+A"] = split_budget(t, k, tie)[0]
    if "volume_score" in t:
        q["twin+A+C"] = split3_budget(t, k, tie)[0]
    return t, q


# ------------------------------------------------------------------ evasion
def inject_attacks(feat, labels, rng, profiles=ATTACK_PROFILES):
    feat = feat.copy()
    users = _benign_users(feat, labels, rng, USERS_PER_PROFILE * len(ATTACK_PROFILES), 60)
    t0 = _test_start(feat)
    rows = []
    for i, profile in enumerate(ATTACK_PROFILES):
        if profile not in profiles:
            continue
        for u in users[i * USERS_PER_PROFILE:(i + 1) * USERS_PER_PROFILE]:
            idx = feat.index[(feat["user"] == u)]
            days = feat.loc[idx, "day"]
            hist = feat.loc[idx[days < t0]].tail(C.BASELINE_WINDOW)
            start = int(np.searchsorted(days.values, np.datetime64(t0))) + 10   # 10 active days into test
            med = hist[EXFIL_FEATURES].median()
            spread = (hist[EXFIL_FEATURES].quantile(0.75) - hist[EXFIL_FEATURES].quantile(0.25)).clip(
                lower=pd.Series({f: C.FEATURES[f][0] for f in EXFIL_FEATURES}))
            length = {"loud": 3, "under_threshold": 20, "ramp": 40, "first_time": 2}[profile]
            for d in range(length):
                j = idx[start + d] if start + d < len(idx) else None
                if j is None:
                    break
                if profile == "loud":
                    add = {f: med[f] + 10 * spread[f] for f in EXFIL_FEATURES}
                elif profile == "under_threshold":
                    add = {f: math.floor(med[f] + 2.9 * spread[f]) for f in EXFIL_FEATURES}
                elif profile == "ramp":
                    add = {f: math.floor(med[f] + (0.25 + 0.15 * d) * spread[f]) for f in EXFIL_FEATURES}
                else:
                    add = {"usb_connects": 1, "file_copies": 3, "cloud_upload_visits": 1}
                for f, v in add.items():
                    feat.loc[j, f] = max(feat.loc[j, f], v)
                rows.append((u, feat.loc[j, "day"], 100 + i, 0))
    new = pd.DataFrame(rows, columns=["user", "day", "scenario", "approx"])
    return feat, pd.concat([labels, new], ignore_index=True), users


def evasion(src, out_root):
    """One run per attacker profile (so injected attackers don't crowd each other out of the queue)."""
    base_feat = pd.read_csv(src / "features.csv.gz", parse_dates=["day"])
    base_labels = pd.read_csv(src / "labels.csv", parse_dates=["day"])
    res = []
    for profile in ATTACK_PROFILES:
        feat, labels, _ = inject_attacks(base_feat, base_labels, np.random.default_rng(SEED), (profile,))
        res += _evasion_runs(src, out_root, feat, labels, profile)
    return pd.DataFrame(res)


def _evasion_runs(src, out_root, feat, labels, profile):
    res = []
    i = ATTACK_PROFILES.index(profile) + 1
    for v in VARIANTS:
        t, queues = _queues(_run(v, src, feat, labels, out_root / f"evasion_{profile}_{v}"))
        for qname, flag in queues.items():
            for prof, sc in (("real insiders", (t["scenario"] > 0) & (t["scenario"] < 100)),
                             (profile, t["scenario"] == 99 + i)):
                sc = sc.values
                att = t[sc]
                f = flag[sc]
                caught = att.loc[f, "user"].nunique()
                res.append({"variant": v, "queue": qname, "profile": prof, "users": att["user"].nunique(),
                            "caught": caught, "attack_days": len(att), "attack_days_flagged": int(f.sum())})
                print(f"  {v} {qname:<9} {prof:<16} caught {caught}/{att['user'].nunique()}  days flagged "
                      f"{int(f.sum())}/{len(att)}")
    return res


# ------------------------------------------------------------------ role change
def inject_role_change(feat, labels, rng, announced):
    feat = feat.copy()
    t0 = _test_start(feat)
    users = _benign_users(feat, labels, rng, ROLE_CHANGE_USERS, 60)
    roles = feat.drop_duplicates("user").set_index("user")["role"]
    benign = sorted(set(roles.index) - set(labels["user"]) - set(users))
    changes = []
    for u in users:
        donors = [d for d in benign if roles[d] != roles[u]]
        donor = donors[rng.integers(len(donors))]
        days = feat.loc[feat["user"] == u, "day"]
        change = days[days >= t0].iloc[10]
        keep = ~((feat["user"] == u) & (feat["day"] >= change))
        new = feat[(feat["user"] == donor) & (feat["day"] >= change)].copy()
        new["user"] = u
        if not announced:
            new["role"] = roles[u]
            if "department" in new:
                new["department"] = feat.loc[feat["user"] == u, "department"].iloc[0]
        feat = pd.concat([feat[keep], new], ignore_index=True)
        changes.append({"user": u, "from_role": roles[u], "to_role": roles[donor], "change_day": change})
    return feat.sort_values(["user", "day"]).reset_index(drop=True), pd.DataFrame(changes)


def role_change(src, out_root):
    base = pd.read_csv(src / "features.csv.gz", parse_dates=["day"])
    labels = pd.read_csv(src / "labels.csv", parse_dates=["day"])
    res = []
    for announced in (True, False):
        feat, ch = inject_role_change(base, labels, np.random.default_rng(SEED), announced)
        mode = "announced (LDAP)" if announced else "unannounced (new duties)"
        for v in VARIANTS:
            s = _run(v, src, feat, labels, out_root / f"role_{'ann' if announced else 'unann'}_{v}")
            t, q = _queues(s)
            t["flag"] = q["twin"]
            after = t.merge(ch[["user", "change_day"]], on="user")
            after = after[after["day"] >= after["change_day"]]
            after = after[after.groupby("user").cumcount() < AFTER_DAYS]
            per = after.groupby("user")["flag"].sum()
            last = after[after["flag"]].groupby("user")["day"].max() - ch.set_index("user")["change_day"]
            real = t[t["y"] == 1]
            res.append({"mode": mode, "variant": v, "changed_users": len(ch),
                        "users_alerted": int((per > 0).sum()), "false_alerts_30d": int(per.sum()),
                        "share_of_queue": round(per.sum() / t["flag"].sum(), 3),
                        "median_days_until_last_alert": float(last.dt.days.median()) if len(last.dropna()) else 0.0,
                        "real_insiders_caught": f"{real.loc[real['flag'], 'user'].nunique()}/{real['user'].nunique()}"})
            print("  " + "  ".join(f"{k}={v}" for k, v in res[-1].items()))
    return pd.DataFrame(res)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("test", choices=("evasion", "role-change"))
    C.add_dataset_arg(p)
    p.add_argument("--source", required=True, help="a v2 output folder (features with departments, labels)")
    p.add_argument("--out-root", default=None)
    p.add_argument("--variants", default=None, help="comma list of variant names (default: all)")
    a = p.parse_args()
    if a.variants:
        for k in [k for k in VARIANTS if k not in a.variants.split(",")]:
            del VARIANTS[k]
    out_root = Path(a.out_root) if a.out_root else C.DEFAULT_OUT_DIR / "stress" / C.DATASET
    out_root.mkdir(parents=True, exist_ok=True)
    print(f"[stress] {a.test} on {a.source} (dataset {C.DATASET})")
    table = (evasion if a.test == "evasion" else role_change)(Path(a.source), out_root)
    table.to_csv(out_root / f"{a.test.replace('-', '_')}_results.csv", index=False)
    print(table.to_string(index=False))
