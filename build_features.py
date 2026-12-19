#!/usr/bin/env python3
"""
Step 1 - Build the user-day feature table from raw CERT logs.

One row = one user on one day they were active.
Columns = the behavioural features listed in config.FEATURES
(logons, after-hours activity, USB, file copies, email, web categories ...).

Big files (email, http) are read in chunks so this also works on the full
CERT r4.2 dataset on a normal laptop.

Fintech data (simulate_fintech.py, --dataset fintech) adds three more logs:
  access.csv        which resources a person touched (repos, prod DB, CRM, ...)
  transactions.csv  maker-checker refunds/transfers
  ai_prompts.csv    use of the AI assistant (count only; content is for the Sentinel)
plus a `channel` column (office / vpn) in logon.csv.

Usage:
    python build_features.py --data-dir data/r4.2 --out-dir outputs
Outputs:
    outputs/features.csv.gz     the user-day table
    outputs/primary_pc.csv      each user's "own" PC
"""
import argparse
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

import config as C
from cert_io import add_time_columns, read_chunks

KEYS = ["user", "day"]


def _combine(parts, mins=(), maxs=()):
    """Merge per-chunk aggregates: sum counts, min/max the hour columns."""
    if not parts:
        return pd.DataFrame(columns=KEYS).set_index(KEYS)
    df = pd.concat(parts, ignore_index=True)
    rules = {c: ("min" if c in mins else "max" if c in maxs else "sum")
             for c in df.columns if c not in KEYS}
    return df.groupby(KEYS, sort=False).agg(rules)


def logon_features(data_dir):
    frames = [add_time_columns(c) for c in read_chunks(data_dir, "logon", ["date", "user", "pc", "activity", "channel"])]
    if not frames:
        raise SystemExit("logon.csv is required (it defines who was active when).")
    lg = pd.concat(frames, ignore_index=True)
    is_on = lg["activity"].str.lower().eq("logon")

    # each user's own PC = most-used logon PC in their first N days
    first_day = lg.groupby("user")["day"].transform("min")
    early = lg[is_on & (lg["day"] < first_day + pd.Timedelta(days=C.PRIMARY_PC_DAYS))]
    primary = early.groupby("user")["pc"].agg(lambda s: s.value_counts().idxmax())

    lg = lg.assign(
        on=is_on,
        ah_on=is_on & lg["after"],
        other_pc=is_on & (lg["pc"] != lg["user"].map(primary)),
        vpn=is_on & (lg["channel"].str.lower().eq("vpn") if "channel" in lg else False),
    )
    agg = lg.groupby(KEYS, sort=False).agg(
        logon_count=("on", "sum"),
        after_hours_logons=("ah_on", "sum"),
        distinct_pcs=("pc", "nunique"),
        other_pc_logons=("other_pc", "sum"),
        vpn_logons=("vpn", "sum"),
        _hmin_logon=("hour", "min"),
        _hmax_logon=("hour", "max"),
    )
    if C.FIRST_TIME_FEATURES:
        # PCs logged on to today that this user never logged on to on any earlier day
        first = lg[is_on].groupby(["user", "pc"])["day"].min().rename("day").reset_index()
        new_pc = first.groupby(KEYS).size().rename("new_pc_logons")
        agg = agg.join(new_pc, how="left").fillna({"new_pc_logons": 0})
    return agg, primary


def device_features(data_dir):
    parts = []
    for c in read_chunks(data_dir, "device", ["date", "user", "activity"]):
        c = add_time_columns(c)
        c = c[c["activity"].str.lower().eq("connect")]
        parts.append(c.assign(ah=c["after"]).groupby(KEYS, sort=False).agg(
            usb_connects=("ah", "size"), after_hours_usb=("ah", "sum"),
            _hmin_device=("hour", "min"), _hmax_device=("hour", "max")).reset_index())
    out = _combine(parts, mins=["_hmin_device"], maxs=["_hmax_device"])
    if C.FIRST_TIME_FEATURES and len(out):
        # 1 on the user's first-ever day with a USB connect
        days = out.index.get_level_values("day")
        users = out.index.get_level_values("user")
        first = pd.Series(days, index=users).groupby(level=0).min()
        out["first_usb_day"] = (days == users.map(first)).astype(int)
    return out


def file_features(data_dir):
    parts = []
    for c in read_chunks(data_dir, "file", ["date", "user", "filename"]):
        c = add_time_columns(c)
        name = c["filename"].fillna("").str.lower()
        c = c.assign(exe=name.str.endswith(C.EXE_EXTENSIONS),
                     arc=name.str.endswith(C.ARCHIVE_EXTENSIONS))
        parts.append(c.groupby(KEYS, sort=False).agg(
            file_copies=("exe", "size"), exe_files=("exe", "sum"), archive_files=("arc", "sum"),
            _hmin_file=("hour", "min"), _hmax_file=("hour", "max")).reset_index())
    return _combine(parts, mins=["_hmin_file"], maxs=["_hmax_file"])


def _attachment_count(series):
    """r4.2 stores a number; later releases store a ';'-separated file list."""
    num = pd.to_numeric(series, errors="coerce")
    text = series.fillna("").astype(str)
    listed = text.str.count(";") + (text.str.len() > 0).astype(int)
    return num.fillna(listed).fillna(0)


def email_features(data_dir):
    parts = []
    dom = "@" + C.INTERNAL_DOMAIN.lower()
    cols = ["date", "user", "to", "cc", "bcc", "size", "attachments", "activity"]
    for c in read_chunks(data_dir, "email", cols):
        if "activity" in c.columns:                       # r5+: keep only sent mail
            c = c[c["activity"].str.lower().eq("send")]
        c = add_time_columns(c)
        rcpt = (c["to"].fillna("") + ";" + c["cc"].fillna("") + ";" + c["bcc"].fillna("")).str.lower()
        total = rcpt.str.count("@")
        external = total - rcpt.str.count(re.escape(dom))
        c = c.assign(
            n_rcpt=total, ext_rcpt=external, is_ext=external > 0,
            att=_attachment_count(c["attachments"]),
            bytes=pd.to_numeric(c["size"], errors="coerce").fillna(0),
            ah=c["after"],
        )
        parts.append(c.groupby(KEYS, sort=False).agg(
            emails_sent=("ah", "size"), email_recipients=("n_rcpt", "sum"),
            external_emails=("is_ext", "sum"), external_recipients=("ext_rcpt", "sum"),
            attachments=("att", "sum"), email_bytes=("bytes", "sum"),
            after_hours_emails=("ah", "sum"),
            _hmin_email=("hour", "min"), _hmax_email=("hour", "max")).reset_index())
    out = _combine(parts, mins=["_hmin_email"], maxs=["_hmax_email"])
    if "email_bytes" in out:
        out["log_email_bytes"] = np.log1p(out.pop("email_bytes"))
    return out


def http_features(data_dir):
    parts, firsts = [], []
    pat = lambda words: "|".join(re.escape(w) for w in words)
    job, cloud, hack = pat(C.JOB_SITE_KEYWORDS), pat(C.CLOUD_UPLOAD_KEYWORDS), pat(C.HACKING_KEYWORDS)
    for i, c in enumerate(read_chunks(data_dir, "http", ["date", "user", "url"])):
        c = add_time_columns(c)
        url = c["url"].fillna("").str.lower()
        c = c.assign(job=url.str.contains(job), cloud=url.str.contains(cloud),
                     hack=url.str.contains(hack), ah=c["after"])
        if C.FIRST_TIME_FEATURES:
            # earliest day each user visited each leak/cloud domain (in this chunk)
            lc = c[c["cloud"]].assign(domain=url[c["cloud"]].str.extract(r"^[a-z]+://([^/]+)", expand=False))
            firsts.append(lc.groupby(["user", "domain"])["day"].min().reset_index())
        parts.append(c.groupby(KEYS, sort=False).agg(
            web_visits=("ah", "size"), job_site_visits=("job", "sum"),
            cloud_upload_visits=("cloud", "sum"), hacking_site_visits=("hack", "sum"),
            after_hours_web=("ah", "sum"),
            _hmin_http=("hour", "min"), _hmax_http=("hour", "max")).reset_index())
        if i and i % 5 == 0:
            print(f"    http: {i} chunks read")
    out = _combine(parts, mins=["_hmin_http"], maxs=["_hmax_http"])
    if C.FIRST_TIME_FEATURES:
        # leak/cloud domains visited today that this user never visited on any earlier day
        first = pd.concat(firsts, ignore_index=True).groupby(["user", "domain"])["day"].min().reset_index()
        new_dom = first.groupby(KEYS).size().rename("new_leak_domains")
        out = out.join(new_dom, how="left").fillna({"new_leak_domains": 0})
    return out


def load_org(data_dir):
    """(user, month) -> team and department, from the monthly LDAP snapshots."""
    rows = []
    for f in sorted((Path(data_dir) / "LDAP").glob("*.csv")):
        d = pd.read_csv(f, dtype=str)
        for col in ("team", "department"):
            if col not in d:
                d[col] = ""
        rows.append(d[["user_id", "team", "department"]].assign(month=f.stem))
    if not rows:
        return pd.DataFrame(columns=["user", "month", "team", "department"])
    return pd.concat(rows, ignore_index=True).rename(columns={"user_id": "user"}).fillna("")


def access_features(data_dir):
    """Resource-level features: is it normal for THIS person to touch this resource?"""
    frames = [add_time_columns(c) for c in read_chunks(
        data_dir, "access", ["date", "user", "resource", "classification", "action", "records", "ticket"])]
    if not frames:
        return pd.DataFrame(columns=KEYS).set_index(KEYS)
    ac = pd.concat(frames, ignore_index=True)
    ac["records"] = pd.to_numeric(ac["records"], errors="coerce").fillna(1)
    ac["ticket"] = ac["ticket"].fillna("")

    # who owns the resource vs which team/department the user is in that month
    cat_path = Path(data_dir) / "resources.csv"
    cat = pd.read_csv(cat_path, dtype=str).set_index("resource") if cat_path.exists() else pd.DataFrame()
    org = load_org(data_dir)
    ac["month"] = ac["day"].dt.strftime("%Y-%m")
    ac = ac.merge(org, on=["user", "month"], how="left").fillna({"team": "", "department": ""})
    owner_team = ac["resource"].map(cat["owner_team"]) if len(cat) else pd.Series("*", index=ac.index)
    owner_dept = ac["resource"].map(cat["owner_department"]) if len(cat) else pd.Series("*", index=ac.index)
    owner_team, owner_dept = owner_team.fillna("*"), owner_dept.fillna("*")
    dept_owned = owner_team.str.startswith("*") & (owner_team != "*")      # e.g. "*support" = whole department
    out_team = np.where(owner_team == "*", False,
                        np.where(dept_owned, owner_dept != ac["department"], owner_team != ac["team"]))

    restricted = ac["classification"].str.lower().eq("restricted")
    action = ac["action"].str.lower()
    customer = ac["resource"].isin(C.CUSTOMER_DATA_RESOURCES) & action.isin(["view", "query"])
    exported = action.isin(C.EXPORT_ACTIONS)
    first_day = ac.groupby(["user", "resource"])["day"].transform("min")
    ac = ac.assign(
        out_team=out_team, restricted=restricted,
        no_ticket=restricted & ac["ticket"].eq(""),
        cust=np.where(customer, ac["records"], 0),
        exp=np.where(exported, ac["records"], 0),
        clone=action.eq("clone"),
        new=(ac["day"] == first_day),
    )
    agg = ac.groupby(KEYS, sort=False).agg(
        resources_touched=("resource", "nunique"),
        out_of_team_access=("out_team", "sum"),
        restricted_access=("restricted", "sum"),
        customer_records_viewed=("cust", "sum"),
        no_ticket_restricted=("no_ticket", "sum"),
        _exported=("exp", "sum"),
        repo_clones=("clone", "sum"),
        _hmin_access=("hour", "min"), _hmax_access=("hour", "max"),
    )
    # resources touched today that this user never touched on any earlier day
    new = ac[ac["new"]].groupby(KEYS)["resource"].nunique().rename("new_resources")
    agg = agg.join(new, how="left").fillna({"new_resources": 0})
    agg["log_records_exported"] = np.log1p(agg.pop("_exported"))
    return agg


def transaction_features(data_dir):
    """Maker-checker features (fintech Operations / Approvals)."""
    frames = [add_time_columns(c) for c in read_chunks(
        data_dir, "transactions", ["date", "user", "action", "beneficiary", "decision_secs"])]
    if not frames:
        return pd.DataFrame(columns=KEYS).set_index(KEYS)
    tx = pd.concat(frames, ignore_index=True).sort_values("date")
    action = tx["action"].str.lower()
    made = tx[action.str.startswith("create")].copy()
    # same maker paying the same beneficiary again within REPEAT_BENEFICIARY_DAYS
    prev = made.groupby(["user", "beneficiary"])["date"].shift(1)
    made["repeat"] = (made["date"] - prev) <= pd.Timedelta(days=C.REPEAT_BENEFICIARY_DAYS)
    a = made.groupby(KEYS).agg(txns_created=("repeat", "size"), repeat_beneficiary_txns=("repeat", "sum"),
                               _hmin_txmake=("hour", "min"), _hmax_txmake=("hour", "max"))
    appr = tx[action.eq("approve")].copy()
    appr["fast"] = pd.to_numeric(appr["decision_secs"], errors="coerce") < C.FAST_APPROVAL_SECS
    b = appr.groupby(KEYS).agg(approvals_given=("fast", "size"), fast_approvals=("fast", "sum"),
                               _hmin_txappr=("hour", "min"), _hmax_txappr=("hour", "max"))
    return pd.concat([a, b], axis=1)


def ai_features(data_dir):
    """How much the person uses the AI assistant (the prompt text itself is for the Leakage Sentinel)."""
    parts = []
    for c in read_chunks(data_dir, "ai_prompts", ["date", "user"]):
        c = add_time_columns(c)
        parts.append(c.groupby(KEYS, sort=False).agg(
            ai_prompts=("hour", "size"), _hmin_ai=("hour", "min"), _hmax_ai=("hour", "max")).reset_index())
    return _combine(parts, mins=["_hmin_ai"], maxs=["_hmax_ai"])


def load_roles(data_dir):
    """Latest known role per user from the monthly LDAP snapshots."""
    files = sorted((Path(data_dir) / "LDAP").glob("*.csv"))
    if not files:
        print("  [warn] no LDAP folder - every user gets role 'unknown'")
        return pd.Series(dtype=str)
    ldap = pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True)
    return ldap.drop_duplicates("user_id", keep="last").set_index("user_id")["role"]


def load_org_history(data_dir):
    """(user, month) -> role and department as of each monthly LDAP snapshot."""
    rows = []
    for f in sorted((Path(data_dir) / "LDAP").glob("*.csv")):
        d = pd.read_csv(f, dtype=str)
        if "department" not in d:
            d["department"] = ""
        rows.append(d[["user_id", "role", "department"]].assign(month=f.stem))
    if not rows:
        return pd.DataFrame(columns=["user", "month", "role", "department"])
    return pd.concat(rows, ignore_index=True).rename(columns={"user_id": "user"}).fillna("")


def add_org_history(feat, data_dir):
    """v2: role as of that month (rebaseline sees role changes) and department (peer fallback)."""
    org = load_org_history(data_dir)
    month = feat["day"].dt.strftime("%Y-%m")
    m = feat[["user"]].assign(month=month).merge(org, on=["user", "month"], how="left")
    if C.on("rebaseline"):
        feat["role"] = m["role"].replace("", np.nan).fillna(feat["role"]).values
    last_dept = org.drop_duplicates("user", keep="last").set_index("user")["department"]
    feat["department"] = (m["department"].replace("", np.nan).fillna(feat["user"].map(last_dept))
                          .replace("", np.nan).fillna("unknown").values)
    return feat


def main(data_dir, out_dir):
    data_dir, out_dir = Path(data_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    print("[1/5] Building user-day features")
    blocks = []
    groups = [("logon", logon_features), ("device", device_features),
              ("file", file_features), ("email", email_features), ("http", http_features)]
    if C.FINTECH:
        groups += [("access", access_features), ("txns", transaction_features), ("ai", ai_features)]
    for name, fn in groups:
        t = time.time()
        res = fn(data_dir)
        if name == "logon":
            res, primary = res
        blocks.append(res)
        print(f"  {name:<7} {len(res):>9,} user-days  ({time.time() - t:.1f}s)")

    feat = pd.concat(blocks, axis=1)
    hmins = [c for c in feat.columns if c.startswith("_hmin")]
    hmaxs = [c for c in feat.columns if c.startswith("_hmax")]
    feat["first_activity_hour"] = feat[hmins].min(axis=1)
    feat["last_activity_hour"] = feat[hmaxs].max(axis=1)
    feat = feat.drop(columns=hmins + hmaxs)
    for f in C.FEATURE_NAMES:
        if f not in feat:
            feat[f] = 0.0
    hours = ["first_activity_hour", "last_activity_hour"]
    feat[[f for f in C.FEATURE_NAMES if f not in hours]] = \
        feat[[f for f in C.FEATURE_NAMES if f not in hours]].fillna(0)

    feat = feat.reset_index()
    roles = load_roles(data_dir)
    feat.insert(2, "role", feat["user"].map(roles).fillna("unknown"))
    weekend = getattr(C, "WEEKEND_DAYS", (5, 6))
    feat.insert(3, "is_weekend", feat["day"].dt.weekday.isin(weekend).astype(int))
    org_cols = []
    if C.on("rebaseline") or C.on("peer_fallback"):
        feat = add_org_history(feat, data_dir)
        org_cols = ["department"]
    feat = feat[["user", "day", "role", "is_weekend"] + org_cols + C.FEATURE_NAMES]
    feat = feat.sort_values(["user", "day"]).reset_index(drop=True)

    feat.to_csv(out_dir / "features.csv.gz", index=False, float_format="%.4f")
    primary.rename("primary_pc").to_csv(out_dir / "primary_pc.csv")
    print(f"  -> {len(feat):,} user-days, {feat['user'].nunique():,} users, "
          f"{feat['day'].min():%Y-%m-%d} to {feat['day'].max():%Y-%m-%d}  ({time.time() - t0:.1f}s)")
    return feat


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_dataset_arg(p)
    p.add_argument("--data-dir", default=str(C.DEFAULT_DATA_DIR))
    p.add_argument("--out-dir", default=str(C.DEFAULT_OUT_DIR))
    a = p.parse_args()
    main(a.data_dir, a.out_dir)
