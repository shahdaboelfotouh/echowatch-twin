#!/usr/bin/env python3
"""
Run the Digital Twin on the team's FinCo dataset (ECHOWATCH_v1.0_team) and score it with the
team's own evaluation/evaluate.py.

Step 1  prepare  features/user_day.csv + employees.csv + context.csv  ->  <prep>/features.csv.gz
        (one row per employee per active day, in the twin's format), plus labels for the twin's own
        reports. Only what a SOC has is used as input (docs/EVALUATION.md section 1); the label
        column is kept apart and is used for evaluation only.
Step 2  run the normal pipeline on it:
        python run_pipeline.py --dataset finco --reuse-features <prep> --improvements ... --out-dir <out>
Step 3  export   <out>/scores.csv.gz  ->  <out>/finco_scores_<val|test>_<twin|twin_a>.csv
        (employee_id, day, score), ready for:
        python ECHOWATCH_v1.0_team/ECHOWATCH_v1.0_team/evaluation/evaluate.py days <file> --split val

The periods are FinCo's fixed dates (config.FIXED_SPLIT): models are fitted on January-March only,
choices are made on April, May-June is scored once.

Usage:
    python finco_adapter.py prepare --out outputs/finco_prep
    python finco_adapter.py export  --out outputs/finco_v2lite
"""
import argparse
import sys
from pathlib import Path

if "--dataset" not in sys.argv:
    sys.argv += ["--dataset", "finco"]
import numpy as np
import pandas as pd

import config as C

TEAM = C.DEFAULT_DATA_DIR
# twin feature <- user_day column (counts), or (column, transform)
MAP = {
    "logon_count": "n_logon", "failed_logons": "n_failed_logon",
    "first_activity_hour": "first_logon_hour", "last_activity_hour": "last_logoff_hour",
    "session_hours": "session_hours", "after_hours_share": "share_events_after_hours",
    "vpn_share": "share_logon_vpn", "distinct_ips": "n_distinct_ips", "devices_used": "n_devices_used",
    "events_not_own_device": "n_events_not_own_device", "events": "n_events", "systems_used": "n_systems",
    "app_exports": "n_app_export", "loan_decisions": "n_app_decide", "distinct_customers": "n_distinct_customers",
    "log_rows_exported": ("rows_exported", np.log1p), "file_downloads": "n_file_download",
    "file_copies": "n_file_copy", "log_download_bytes": ("download_copy_bytes", np.log1p),
    "usb_connects": "n_usb_connect", "usb_unregistered": "n_usb_unregistered",
    "cloud_uploads": "n_personal_cloud_upload", "log_upload_bytes": ("upload_bytes", np.log1p),
    "emails_sent": "n_email", "external_msgs": "n_external_msg", "attachments": "n_attachments",
    "log_ext_attach_bytes": ("external_attachment_bytes", np.log1p), "distinct_recipients": "n_distinct_recipients",
    "git_clones": "n_git_clone", "db_queries_no_ticket": "n_db_query_no_ticket",
    "log_db_rows": ("db_rows", np.log1p), "ai_external": "n_ai_external",
    "ai_ext_digit_runs": "ai_external_long_digit_runs",
}


def prepare(out, team=TEAM):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cols = sorted({v if isinstance(v, str) else v[0] for v in MAP.values()})
    ud = pd.read_csv(team / "features" / "user_day.csv", usecols=["employee_id", "day", "label"] + cols)
    emp = pd.read_csv(team / "output" / "employees.csv", usecols=["employee_id", "role", "department"])
    ctx = pd.read_csv(team / "output" / "context.csv")
    f = pd.DataFrame({"user": ud.employee_id, "day": pd.to_datetime(ud.day)})
    f = f.merge(emp.rename(columns={"employee_id": "user"}), on="user", how="left")
    f["is_weekend"] = f["day"].dt.weekday.isin(C.WEEKEND_DAYS).astype(int)
    for name, src in MAP.items():
        f[name] = src[1](ud[src[0]].astype(float)) if isinstance(src, tuple) else ud[src].astype(float)
    # HR-recorded team transfers (context.csv, allowed input): the first active day on or after the
    # transfer restarts the person's baseline, like an LDAP role change
    tr = ctx[ctx["type"] == "hr_transfer"][["employee_id", "start"]]
    f = f.sort_values(["user", "day"]).reset_index(drop=True)
    f["org_change"] = 0
    for u, d in zip(tr.employee_id, pd.to_datetime(tr.start)):
        idx = f.index[(f.user == u) & (f.day >= d)]
        if len(idx):
            f.loc[idx[0], "org_change"] = 1
    # business context a SOC has (context.csv): one 0/1 flag per employee-day, used by the "context" switch
    def flag(rows, company_wide=False):
        out = pd.Series(0, index=f.index)
        for emp, st, en in zip(rows.employee_id, rows.start, rows.end.fillna(rows.start)):
            st, en = pd.Timestamp(str(st)[:10]), pd.Timestamp(str(en)[:10])
            m = f.day.between(st, en) & (True if company_wide else f.user.eq(emp))
            out[m] = 1
        return out
    by = {t: ctx[ctx["type"] == t] for t in ctx["type"].unique()}
    empty = ctx.iloc[0:0]
    f["ctx_oncall"] = flag(pd.concat([by.get("oncall", empty), by.get("incident", empty)])) 
    f["ctx_loaner"] = flag(by.get("it_loaner", empty))
    f["ctx_cover"] = flag(by.get("cover_assignment", empty))
    # the month-end close is a company calendar entry, but only Finance does the closing
    f["ctx_month_end"] = flag(by.get("calendar", empty)[by.get("calendar", empty).detail.str.contains("Month-end", na=False)],
                              company_wide=True) * f.department.eq("Finance & Treasury").astype(int)
    f["ctx_data_request"] = flag(by.get("data_request", empty))
    ctx_cols = [c for c in f.columns if c.startswith("ctx_")]
    f = f[["user", "day", "role", "is_weekend", "department", "org_change"] + ctx_cols + C.FEATURE_NAMES]
    f.to_csv(out / "features.csv.gz", index=False, float_format="%.4f")
    # labels: evaluation only, never an input
    lab = pd.DataFrame({"user": ud.employee_id, "day": ud.day, "scenario": 1, "approx": 0})[ud.label == 1]
    lab.to_csv(out / "labels.csv", index=False)
    lab.groupby("user").agg(scenario=("scenario", "first"), first_day=("day", "min"), last_day=("day", "max"),
                            malicious_days=("day", "size")).to_csv(out / "insiders_summary.csv")
    pd.DataFrame({"user": sorted(f.user.unique()), "primary_pc": ""}).to_csv(out / "primary_pc.csv", index=False)
    print(f"prepared {len(f):,} employee-days, {f.user.nunique()} employees, {len(C.FEATURE_NAMES)} features, "
          f"{int(f.org_change.sum())} HR transfers, context days: "
          + ", ".join(f"{c[4:]} {int(f[c].sum())}" for c in ctx_cols) + f" -> {out}")


def export(out):
    from models import percentile_vs
    out = Path(out)
    s = pd.read_csv(out / "scores.csv.gz", parse_dates=["day"])
    t = pd.read_csv(out / "temporal_scores.csv.gz", parse_dates=["day"])
    s = s.merge(t[["user", "day", "unusual_count"]], on=["user", "day"], how="left")
    tr = s["split"] == "train"
    a_pct = percentile_vs(s.loc[tr, "unusual_count"].fillna(0).values, s["unusual_count"].fillna(0).values)
    s["twin_a"] = np.maximum(s["twin_score"].values, a_pct)   # combine.py's "dedup" ranking score
    for split in ("val", "test"):
        part = s[s["split"] == split]
        for name, col in (("twin", "twin_score"), ("twin_a", "twin_a")):
            pd.DataFrame({"employee_id": part["user"], "day": part["day"].dt.strftime("%Y-%m-%d"),
                          "score": part[col].round(6)}).to_csv(out / f"finco_scores_{split}_{name}.csv", index=False)
    print(f"exported finco_scores_<val|test>_<twin|twin_a>.csv to {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["prepare", "export"])
    p.add_argument("--out", required=True)
    p.add_argument("--team-dir", default=str(TEAM))
    p.add_argument("--dataset", default="finco")
    a = p.parse_args()
    prepare(a.out, Path(a.team_dir)) if a.step == "prepare" else export(a.out)
