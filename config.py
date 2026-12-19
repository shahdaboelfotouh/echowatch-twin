"""
ECHOWATCH Digital Twin - central settings.

Every tunable number lives here so the scripts stay clean.
Change values here, not inside the scripts.

One project, two datasets (pick one with --dataset on any script, or the
ECHOWATCH_DATASET environment variable; default: cert):
  cert      CERT Insider Threat r4.2 format: the public benchmark (data/r4.2)
            or the small synthetic sample (data/sample_r42). 23 features.
  fintech   SandboxPay, the simulated fintech company (simulate_fintech.py).
            The same 23 features plus 14 fintech ones.
The twin, models, temporal detectors and combination settings are the SAME
for both datasets; only the dataset-specific values below differ.
"""
import os
import sys
from pathlib import Path

DATASETS = ("cert", "fintech", "finco")


def _dataset_choice():
    """--dataset NAME on the command line, else ECHOWATCH_DATASET, else "cert".
    Read when this module is imported, because the pipeline modules copy the
    feature list at import time."""
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == "--dataset" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--dataset="):
            return a.split("=", 1)[1]
    return os.environ.get("ECHOWATCH_DATASET", "cert")


DATASET = _dataset_choice()
if DATASET not in DATASETS:
    raise SystemExit(f"unknown dataset {DATASET!r} - choose one of {', '.join(DATASETS)}")
FINTECH = DATASET == "fintech"
FINCO = DATASET == "finco"     # the team's FinCo dataset (ECHOWATCH_v1.0_team), read by finco_adapter.py


def add_dataset_arg(parser):
    """Every script accepts --dataset (the value itself is read above, at import)."""
    parser.add_argument("--dataset", choices=DATASETS, default=DATASET,
                        help="cert (CERT r4.2 format), fintech (simulated SandboxPay) or finco (team dataset); default: %(default)s")


# ---------------------------------------------------------------- paths
PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = PROJECT_DIR / "data" / ("fintech" if FINTECH else "sample_r42")   # both rebuilt automatically
if FINCO:
    DEFAULT_DATA_DIR = PROJECT_DIR / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"   # never regenerated here
DEFAULT_OUT_DIR = PROJECT_DIR / "outputs"

# ---------------------------------------------------------------- dataset
if FINTECH or FINCO:
    DATASET_VERSION = "1"                    # which rows of answers/insiders.csv to use
    INTERNAL_DOMAIN = "sandboxpay.example"   # the simulated fintech company's email domain
else:
    DATASET_VERSION = "4.2"
    INTERNAL_DOMAIN = "dtaa.com"             # CERT's fictional company domain
DATE_FORMAT = "%m/%d/%Y %H:%M:%S"
READ_CHUNKSIZE = 1_000_000       # rows per chunk for the big email/http files

# ---------------------------------------------------------------- working hours
WORK_START_HOUR = 7    # activity before 07:00 counts as after-hours
WORK_END_HOUR = 19     # activity at/after 19:00 counts as after-hours
PRIMARY_PC_DAYS = 30   # a user's "own" PC = most used PC in their first N days
# Mon=0 ... Sun=6. Fintech: Egyptian work week (Friday and Saturday off). CERT: Saturday and Sunday.
WEEKEND_DAYS = (4, 5) if (FINTECH or FINCO) else (5, 6)

# ---------------------------------------------------------------- web/file keyword lists
if FINTECH:
    JOB_SITE_KEYWORDS = ["wuzzuf", "bayt.com", "forasna", "glassdoor", "linkedin.com/jobs",
                         "careerbuilder", "indeed", "monster", "job", "career", "hiring"]
else:
    JOB_SITE_KEYWORDS = ["careerbuilder", "indeed", "monster", "simplyhired",
                         "jobhuntersbible", "craigslist", "linkedin", "job", "career", "hiring"]
CLOUD_UPLOAD_KEYWORDS = ["wikileaks", "dropbox", "box.com", "drive.google", "onedrive",
                         "mega.nz", "4shared", "mediafire", "pastebin", "wetransfer"]
HACKING_KEYWORDS = ["keylog", "hack", "exploit", "crack", "spyware", "malware", "rootkit"]
ARCHIVE_EXTENSIONS = (".zip", ".rar", ".7z", ".tar", ".gz")
EXE_EXTENSIONS = (".exe", ".msi", ".bat", ".dll", ".scr")

# ---------------------------------------------------------------- features
# name: (scale floor, readable label, kind)
#   floor = smallest "normal spread" allowed, so a user who never uses USB
#           doesn't get an infinite deviation from a single USB connect
#   kind  = count (only increases are suspicious) | hour (both directions)
#           | logsize (log of bytes, increases are suspicious)
FEATURES = {
    "logon_count":         (1.0, "Logons", "count"),
    "first_activity_hour": (1.0, "First activity", "hour"),
    "last_activity_hour":  (1.0, "Last activity", "hour"),
    "after_hours_logons":  (1.0, "After-hours logons", "count"),
    "distinct_pcs":        (1.0, "Different PCs used", "count"),
    "other_pc_logons":     (1.0, "Logons on someone else's PC", "count"),
    "usb_connects":        (1.0, "USB device connects", "count"),
    "after_hours_usb":     (1.0, "After-hours USB connects", "count"),
    "file_copies":         (1.0, "Files copied to removable media", "count"),
    "exe_files":           (1.0, "Executable files copied", "count"),
    "archive_files":       (1.0, "Archive files copied", "count"),
    "emails_sent":         (2.0, "Emails sent", "count"),
    "email_recipients":    (2.0, "Total email recipients", "count"),
    "external_emails":     (1.0, "Emails to external addresses", "count"),
    "external_recipients": (1.0, "External recipients", "count"),
    "attachments":         (1.0, "Email attachments", "count"),
    "log_email_bytes":     (0.5, "Email volume", "logsize"),
    "after_hours_emails":  (1.0, "After-hours emails", "count"),
    "web_visits":          (5.0, "Web visits", "count"),
    "job_site_visits":     (1.0, "Job-site visits", "count"),
    "cloud_upload_visits": (1.0, "Cloud/leak-site visits", "count"),
    "hacking_site_visits": (1.0, "Hacking-tool site visits", "count"),
    "after_hours_web":     (1.0, "After-hours web visits", "count"),
}
# ---- fintech only: location, resources ("is it normal for THIS person to touch?"), maker-checker, AI use
#      kind "logcount" = log(1 + records), shown to the analyst as a record count
FINTECH_FEATURES = {
    "vpn_logons":            (1.0, "Logons over VPN", "count"),
    "resources_touched":     (2.0, "Different resources accessed", "count"),
    "new_resources":         (1.0, "Resources accessed for the first time", "count"),
    "out_of_team_access":    (1.0, "Accesses to resources owned by another team", "count"),
    "restricted_access":     (2.0, "Accesses to Restricted data", "count"),
    "customer_records_viewed": (3.0, "Customer records viewed", "count"),
    "no_ticket_restricted":  (1.0, "Restricted-data accesses without a ticket", "count"),
    "log_records_exported":  (0.5, "Records exported or downloaded", "logcount"),
    "repo_clones":           (1.0, "Repositories cloned", "count"),
    "txns_created":          (2.0, "Refunds/transfers created", "count"),
    "repeat_beneficiary_txns": (1.0, "Payments to a beneficiary this user already paid recently", "count"),
    "approvals_given":       (2.0, "Refunds/transfers approved", "count"),
    "fast_approvals":        (1.0, "Approvals in under 2 minutes", "count"),
    "ai_prompts":            (1.0, "AI-assistant prompts", "count"),
}
if FINTECH:
    FEATURES.update(FINTECH_FEATURES)
# ---- FinCo: built by finco_adapter.py from the team's features/user_day.csv (only columns a SOC has).
#      Hour names match the CERT ones so profiles and report cards work unchanged.
#      kind "share" = a fraction of the day's events (only increases are suspicious, no Poisson scoring).
FINCO_FEATURES = {
    "logon_count":            (1.0, "Log-ons", "count"),
    "failed_logons":          (1.0, "Failed log-ons", "count"),
    "first_activity_hour":    (1.0, "First log-on", "hour"),
    "last_activity_hour":     (1.0, "Last log-off", "hour"),
    "session_hours":          (1.0, "Session length (hours)", "hour"),
    "after_hours_share":      (0.1, "Share of events outside 08-18", "share"),
    "vpn_share":              (0.1, "Share of log-ons over VPN", "share"),
    "distinct_ips":           (1.0, "Different IP addresses", "count"),
    "devices_used":           (1.0, "Different devices used", "count"),
    "events_not_own_device":  (1.0, "Events on someone else's device", "count"),
    "events":                 (5.0, "All events", "count"),
    "systems_used":           (1.0, "Different business systems used", "count"),
    "app_exports":            (1.0, "Exports from business systems", "count"),
    "loan_decisions":         (1.0, "Loan decisions", "count"),
    "distinct_customers":     (2.0, "Different customers touched", "count"),
    "log_rows_exported":      (0.5, "Rows exported", "logcount"),
    "file_downloads":         (1.0, "File downloads", "count"),
    "file_copies":            (1.0, "File copies", "count"),
    "log_download_bytes":     (0.5, "Bytes downloaded or copied", "logsize"),
    "usb_connects":           (1.0, "USB connects", "count"),
    "usb_unregistered":       (1.0, "Unregistered USB connects", "count"),
    "cloud_uploads":          (1.0, "Uploads to personal cloud", "count"),
    "log_upload_bytes":       (0.5, "Bytes uploaded", "logsize"),
    "emails_sent":            (2.0, "E-mails sent", "count"),
    "external_msgs":          (1.0, "Messages to outside FinCo", "count"),
    "attachments":            (1.0, "Attachments sent", "count"),
    "log_ext_attach_bytes":   (0.5, "Attachment bytes sent outside", "logsize"),
    "distinct_recipients":    (2.0, "Different recipients", "count"),
    "git_clones":             (1.0, "Git clones", "count"),
    "db_queries_no_ticket":   (1.0, "Database queries without a ticket", "count"),
    "log_db_rows":            (0.5, "Database rows read", "logcount"),
    "ai_external":            (1.0, "Prompts to external AI tools", "count"),
    "ai_ext_digit_runs":      (1.0, "Long digit runs sent to external AI", "count"),
}
if FINCO:
    FEATURES = dict(FINCO_FEATURES)
FEATURE_NAMES = list(FEATURES)

# fintech feature settings (fixed before any result was seen)
FAST_APPROVAL_SECS = 120       # an approval faster than this counts as "fast"
REPEAT_BENEFICIARY_DAYS = 30   # paying a beneficiary this user already paid within N days
EXPORT_ACTIONS = ("export", "download")
CUSTOMER_DATA_RESOURCES = ["crm:customer_profiles", "kyc_store", "proddb:customers", "proddb:cards",
                           "proddb:accounts", "proddb:kyc_documents"]

# Scenario numbers in answers/insiders.csv (used by the per-scenario reports)
if FINCO:
    SCENARIOS = (1,)        # FinCo is scored per scenario by the team's evaluation/evaluate.py
    SCENARIO_NAMES = {1: "FinCo attack (any scenario)"}
elif FINTECH:
    SCENARIOS = (1, 2, 3, 4, 5, 6)
    SCENARIO_NAMES = {1: "F-T1 code theft", 2: "F-T2 data harvesting", 3: "F-T3 DB exfiltration",
                      4: "F-C1 maker-checker", 5: "F-C2 code + data", 6: "F-C3 group resignation"}
else:
    SCENARIOS = (1, 2, 3)
    SCENARIO_NAMES = {s: f"scenario {s}" for s in SCENARIOS}

# "First time" features (experiment, see validate.py). OFF by default so the reported
# results are unchanged. Each is based only on the user's own earlier days.
# Floor 0.25 (fixed in advance): a never-before event = 4 spreads, above
# REASON_MIN_DEVIATION (so explanations name it) and below GUARD_THRESHOLD.
FIRST_TIME_FEATURES = False
FIRST_TIME_FEATURE_DEFS = {
    "first_usb_day":    (0.25, "First-ever USB use", "count"),
    "new_pc_logons":    (0.25, "Logons on a PC never used before", "count"),
    "new_leak_domains": (0.25, "Leak/cloud sites visited for the first time", "count"),
}


def enable_first_time_features(names=None):
    """Switch first-time features on (all, or only `names`). Call BEFORE importing pipeline modules."""
    global FIRST_TIME_FEATURES, FEATURE_NAMES
    FIRST_TIME_FEATURES = True
    names = list(names or FIRST_TIME_FEATURE_DEFS)
    FEATURES.update({n: FIRST_TIME_FEATURE_DEFS[n] for n in names})
    FEATURE_NAMES = list(FEATURES)

# ---------------------------------------------------------------- digital twin baseline
BASELINE_WINDOW = 40      # the twin remembers the user's last 40 active days
MIN_HISTORY = 15          # days needed before the twin is "ready" (warm-up)
GUARD_THRESHOLD = 8.0     # days this far from normal are kept OUT of the baseline,
                          # so a slow insider can't "teach" the twin bad habits
DEVIATION_CLIP = 20.0     # cap deviations so one crazy value doesn't dominate
PEER_WINDOW = 40          # role/peer baseline memory (role-days)
PEER_MIN_HISTORY = 10

# ---------------------------------------------------------------- models & evaluation
TRAIN_FRACTION = 0.5      # first 50% of (post warm-up) dates = train, rest = test
ALERT_BUDGET = 0.01       # analyst reviews the top 1% most anomalous user-days
RANDOM_SEED = 42
AE_HIDDEN_LAYERS = (32, 8, 32)
AE_MAX_TRAIN_ROWS = 150_000

# ---------------------------------------------------------------- temporal detectors (temporal.py)
# ALL values below were fixed BEFORE looking at any test result. Do not tune them on
# the test period. Per-user statistics come from TRAIN-period days only.
# Windows count the user's active days, including today, past only.
TEMPORAL_WINDOW = 14            # (baseline) mean twin_score over the last 14 active days
UNUSUAL_COUNT_WINDOW = 14       # (A) look-back for the unusual-day count
UNUSUAL_DAY_QUANTILE = 0.90     # (A) "unusual" = twin_score above the user's own train p90
CUSUM_K = 0.5                   # (B) slack: only days > 0.5 SD above the user's normal add up
CUSUM_SD_FLOOR = 0.05           # (B) minimum per-user SD of twin_score (avoids huge z for flat users)
TEMPORAL_MIN_TRAIN_DAYS = 20    # users with fewer train days use the company-wide values below
P90_EXCLUDE_GUARDED = False     # (A, experiment) leave twin-guarded days out of the user's p90.
                                # OFF by default so the reported results are unchanged.
# twin_score is a percentile vs training days, so company-wide on train it is ~uniform(0, 1):
TEMPORAL_FALLBACK_P90 = 0.90
TEMPORAL_FALLBACK_MEAN = 0.5
TEMPORAL_FALLBACK_SD = 0.2887   # SD of uniform(0, 1) = 1/sqrt(12)

# ---------------------------------------------------------------- twin + method A combinations (combine.py)
# Fixed BEFORE any result was seen. Both keep the alert budget at ALERT_BUDGET.
# 1) "split": half the queue from the twin's ranking, half from method A's ranking.
#    The two rankings are merged by alternating (best twin day, best A day, 2nd twin day ...),
#    skipping duplicates, until the budget is full.
# 2) "dedup": rank by max(twin_score, method-A percentile vs train). A user who already has
#    an alert on any of their previous COMBO_DEDUP_WINDOW active days does not take a new slot.
#    The queue is filled down the ranking until the budget is full. Dedup history starts empty
#    at the start of each evaluated period.
COMBO_SPLIT_TWIN_SHARE = 0.5
COMBO_DEDUP_WINDOW = 14
# Choosing between them uses ONLY the train period and its insiders (validation):
#   1st: more insiders caught at the budget; 2nd (tie): higher recall of malicious days;
#   3rd (still tied): "split", the simpler one. The chosen one is then run once on test.
COMBO_CANDIDATES = ("split", "dedup")
# v2 (volume on): a third candidate, "split3" = a third of the queue each from the twin, method A
# and method C (volume_score), merged by alternating. Same selection rule; on a full tie the order
# of preference is split, dedup, split3 (simplest first).
COMBO_CANDIDATES_V2 = ("split", "dedup", "split3")

# ---------------------------------------------------------------- v2 improvements (design review, Nov 2026)
# Each one is OFF by default so the v1 results above stay reproducible. Switch them on with
# run_pipeline.py --improvements all (or a comma list); results then go to outputs/<data>_v2.
# Every value in this block was fixed BEFORE any v2 result was seen. Choices between variants
# use the VALIDATION period only (three_way_split); the test period is read once, at the end.
IMPROVEMENTS = {
    "three_way_split": False,  # train / validation / test periods instead of train / test
    "sparse_poisson": False,   # rare counts scored by Poisson tail probability (peer rate as prior)
    "volume": False,           # cumulative volume on exfiltration channels vs an earlier, anchored rate
    "rebaseline": False,       # reset the self baseline on an LDAP role change or a sustained benign shift
    "peer_fallback": False,    # new joiners vs peers; small roles -> department -> company; weekend baselines
    "retrain": False,          # refit IF + AE monthly on recent unflagged days; drift monitor
    "daytype": False,          # (Dec 2026) separate baselines for workdays, days off and Ramadan workdays
    "upward_only": False,      # (Dec 2026) counts and volumes: only increases feed the models (drops are not suspicious)
    "guard_cell": False,       # (Dec 2026) poisoning guard drops only the extreme feature, not the whole day
    "joiner_peer": False,      # (Dec 2026) users still warming up (new joiners, after a restart) are scored vs role peers
    "smallrole_peer": False,   # (Dec 2026) roles under PEER_MIN_USERS are compared with their department, then the company
    "context": False,          # (Dec 2026) a recorded business reason (on-call, loaner laptop, ...) explains the behaviour it covers
    "role_match": False,       # (Dec 2026) someone who now looks like another role's normal is moved to that peer group
    "habit_range": False,      # (Dec 2026) distance from the person's usual range (p10-p90), not from their median day
}


# v2-lite: all improvements except retrain and peer_fallback. Decided on SandboxPay before any
# CERT r4.2 v2 result was read, then confirmed on r4.2 (outputs/v2_lite_decision.md, docs/V2_IMPROVEMENTS.md).
LITE_IMPROVEMENTS = ("three_way_split", "sparse_poisson", "volume", "rebaseline")
# v3 (Dec 2026 review): v2-lite + upward_only + context, chosen on the validation periods of CERT r4.2
# and FinCo. context changes nothing on data without context flags (CERT, SandboxPay).
# daytype, guard_cell, joiner_peer and smallrole_peer were tested the same way and are NOT in v3
# (neutral or worse on validation); they stay available as switches. See outputs/fixes_dec2026_results.md.
V3_IMPROVEMENTS = LITE_IMPROVEMENTS + ("upward_only", "context")
# v4 (Dec 2026, second round): v3 + habit_range, chosen on the same validation periods.
# role_match is NOT in v4 (mixed on validation: worse on CERT, better on FinCo) but cuts false alerts from
# role changes HR didn't record by about a quarter in the stress test: turn it on where HR records are poor.
V4_IMPROVEMENTS = V3_IMPROVEMENTS + ("habit_range",)


def enable_improvements(names="all"):
    """Switch v2 improvements on: "all", "lite", "v3", "v4", "none" or a comma list / iterable of names."""
    if isinstance(names, str):
        names = (list(IMPROVEMENTS) if names == "all" else list(LITE_IMPROVEMENTS) if names == "lite"
                 else [] if names in ("", "none") else names.split(","))
    # presets ("lite", "v3", "v4") can also be items of a comma list, e.g. "lite,daytype" or "v4,role_match"
    presets = {"lite": LITE_IMPROVEMENTS, "v3": V3_IMPROVEMENTS, "v4": V4_IMPROVEMENTS}
    names = [n for x in names for n in presets.get(x, [x])]
    unknown = set(names) - set(IMPROVEMENTS)
    if unknown:
        raise SystemExit(f"unknown improvement(s): {', '.join(sorted(unknown))} - choose from {', '.join(IMPROVEMENTS)}")
    for n in names:
        IMPROVEMENTS[n] = True


def on(name):
    return IMPROVEMENTS[name]


# three_way_split: share of the post-warm-up dates in each period (train, validation, test)
SPLIT_FRACTIONS = (0.4, 0.2, 0.4)

# sparse_poisson: a count feature is "sparse" for a user on a day when their spread (IQR) is
# below the floor, i.e. the spread distance is not meaningful. Then the self distance is the
# Poisson tail probability of today's count, written as a normal z ("spread-equivalents"):
#     rate   = (user's events in their window + PRIOR_DAYS * peer rate) / (user's days + PRIOR_DAYS)
#     z      = Phi^-1(1 - P(X >= today | rate))       (only upward; downward keeps the spread distance)
# The peer distance uses the peer rate alone. A brand-new user is judged on the peer rate only.
POISSON_PRIOR_DAYS = 10.0       # the peer rate counts as 10 days of evidence
POISSON_MIN_RATE = 0.002        # ~1 event a year: a rate of exactly 0 would make any event infinite

# volume: over the user's last VOLUME_WINDOW active days, total events on an exfiltration channel
# vs what their ANCHOR rate predicts. The anchor is their guarded history BEFORE that window
# (ANCHOR_WINDOW days ending VOLUME_WINDOW days ago), so a slow ramp inside the volume window
# cannot raise its own expectation. Distance = (total - n * rate) / sqrt(n * max(variance, rate, floor)),
# counted only on days with activity on that channel above the usual daily rate (0 otherwise).
# Without that rule one benign burst raised every later day for 20 days and method A's unusual-day
# count collapsed (AP 0.58 -> 0.09 on the CERT sample, the pipeline-check data; found and fixed before
# any fintech or r4.2 v2 result was read).
VOLUME_WINDOW = 20
ANCHOR_WINDOW = 60
ANCHOR_MIN_DAYS = 15
VOLUME_VAR_FLOOR = 0.25         # daily SD floor 0.5: one lone event in 20 days is ~0.45, not news
_VOLUME_CERT = ["usb_connects", "file_copies", "archive_files", "external_emails", "attachments",
                "cloud_upload_visits"]
_VOLUME_FINTECH = ["no_ticket_restricted", "customer_records_viewed", "log_records_exported",
                   "repo_clones", "out_of_team_access", "repeat_beneficiary_txns", "fast_approvals"]
_VOLUME_FINCO = ["file_downloads", "file_copies", "usb_connects", "cloud_uploads", "external_msgs", "attachments",
                 "git_clones", "db_queries_no_ticket", "ai_external", "ai_ext_digit_runs", "distinct_customers",
                 "app_exports"]
VOLUME_FEATURES = _VOLUME_FINCO if FINCO else _VOLUME_CERT + (_VOLUME_FINTECH if FINTECH else [])

# rebaseline: a sustained shift = one feature beyond SHIFT_MIN_DEVIATION spreads, same direction,
# on SHIFT_MIN_DAYS of the user's last SHIFT_WINDOW active days. If that feature is NOT sensitive,
# the user's self baseline restarts the next day (peer-only scoring while it warms up again) and
# the change is written to baseline_changes.csv for an analyst to confirm. Sensitive features
# (exfiltration channels and policy-relevant ones) never restart a baseline by themselves.
# An LDAP role change always restarts it.
SHIFT_MIN_DEVIATION = 3.0
SHIFT_WINDOW = 14
SHIFT_MIN_DAYS = 10
SENSITIVE_FEATURES = sorted(set(VOLUME_FEATURES) | {"after_hours_usb", "exe_files", "hacking_site_visits",
                                                   "other_pc_logons", "job_site_visits"}
                            | ({"restricted_access", "new_resources", "txns_created", "approvals_given"}
                               if FINTECH else set()))

# daytype (issues 1 and 2 of the Dec 2026 review). Each user-day gets a day type:
#   0 workday | 1 day off (weekend or public holiday) | 2 Ramadan workday
# and is compared only with the same day type: the user's own days of that type first, then (for
# days off and Ramadan days, while the user's own history of that type is still short) peers of the
# same role on the same day type, then the whole company on the same day type. Workdays are scored
# exactly as before. Without it, a quiet Saturday is judged against busy workdays, and Ramadan's
# shorter hours are first flagged, then learnt, then the return to normal hours is flagged again.
# The calendar below is EMPTY for CERT and SandboxPay (neither simulates Ramadan or holidays),
# so there day types are just workday / weekend. Set it per dataset, e.g. FinCo: FINCO_CALENDAR.
RAMADAN_PERIODS = []            # [(first day, last day), ...] inclusive, "YYYY-MM-DD"
PUBLIC_HOLIDAYS = []            # ["YYYY-MM-DD", ...]  -> treated as days off
DAYTYPE_PEER_MIN_HISTORY = 3    # peer baselines for days off / Ramadan need only 3 earlier days of that type
                                # (whole-role or whole-company days, so already many person-days)
# FinCo (ECHOWATCH_v1.0_team/generator/config.yaml), for the FinCo adapter:
FINCO_CALENDAR = {
    "ramadan": [("2026-02-19", "2026-03-19")],
    "holidays": ["2026-01-07", "2026-01-25", "2026-03-20", "2026-03-21", "2026-03-22", "2026-04-13",
                 "2026-04-25", "2026-05-01", "2026-05-26", "2026-05-27", "2026-05-28", "2026-06-16"],
}


if FINCO:
    RAMADAN_PERIODS = list(FINCO_CALENDAR["ramadan"])
    PUBLIC_HOLIDAYS = list(FINCO_CALENDAR["holidays"])

# FinCo's protocol fixes the periods by date (docs/EVALUATION.md): train Jan-Mar (no attacks), validation
# April, test May-June. When set, models.time_split uses these dates instead of SPLIT_FRACTIONS.
FIXED_SPLIT = ("2026-03-31", "2026-04-30") if FINCO else None


def set_calendar(ramadan=None, holidays=None):
    """Replace the Ramadan periods and public holidays (call before running the twin)."""
    global RAMADAN_PERIODS, PUBLIC_HOLIDAYS
    if ramadan is not None:
        RAMADAN_PERIODS = [tuple(r) for r in ramadan]
    if holidays is not None:
        PUBLIC_HOLIDAYS = list(holidays)


# context: per-day flags built from records a SOC has (FinCo: output/context.csv, by finco_adapter.py).
# On a flagged day, ONLY the listed features are treated as explained: their distances are set to 0
# (hours) or capped at 0 (counts), for the model and the explanations. Exfiltration channels (USB,
# personal cloud, external messages and attachments, git clones, AI prompts, queries without a ticket)
# are never in these lists, so an insider can't hide theft behind an on-call week.
CONTEXT_EXPLAINS = {
    "ctx_oncall": ["first_activity_hour", "last_activity_hour", "session_hours", "after_hours_share", "vpn_share",
                   "distinct_ips", "logon_count", "events", "systems_used"],
    "ctx_loaner": ["events_not_own_device", "devices_used", "distinct_ips"],
    "ctx_cover": ["distinct_ips", "devices_used", "events_not_own_device", "distinct_customers", "systems_used",
                  "loan_decisions"],
    "ctx_month_end": ["last_activity_hour", "session_hours", "after_hours_share", "events"],
    "ctx_data_request": ["app_exports", "log_rows_exported"],
}


# role_match (issue 7: a role change HR didn't record). Role profiles = median and IQR of every
# feature over the role's TRAIN-period person-days. Each day, a person's distance to a role = mean over
# ALL features of |today - role median| / role spread (capped at ROLE_MATCH_CAP). Over their last
# ROLE_MATCH_WINDOW active days (at least ROLE_MATCH_MIN_DAYS): if another role is close
# (mean distance <= ROLE_MATCH_MAX_DIST) and much closer than their own (<= ROLE_MATCH_RATIO x own),
# the person moves to that role's peer group from the next day, their own baseline restarts, and the
# move is logged to baseline_changes.csv for an analyst to confirm. Theft channels count in the distance
# too, and theft looks like no role's normal, so it cannot cause a move by itself.
ROLE_MATCH_WINDOW = 14
ROLE_MATCH_MIN_DAYS = 10
ROLE_MATCH_MAX_DIST = 1.0
ROLE_MATCH_RATIO = 0.5
ROLE_MATCH_CAP = 5.0

# habit_range: the self distance is measured from the person's usual range over their baseline window,
# HABIT_LOW to HABIT_HIGH quantile, instead of from the median: 0 inside the range, (today - edge) /
# spread outside it. Something a person does on 1 day in 5 (a remote afternoon) is then not unusual.
# Hours use both edges; counts, sizes and shares use the upper edge (with upward_only, drops are 0 anyway).
HABIT_LOW = 0.10
HABIT_HIGH = 0.90


# peer_fallback
PEER_MIN_USERS = 8              # roles with fewer users use their department, then the whole company
SEPARATE_WEEKEND_BASELINE = True  # weekend days are compared with weekend days (own, then peers)

# retrain: refit both models at the start of every RETRAIN_EVERY_DAYS block after the train
# period, on the previous RETRAIN_HISTORY_DAYS of days that were NOT flagged (twin_score below
# 1 - ALERT_BUDGET under the model in force at the time). Percentiles are calibrated on ALL of
# those recent days (flagged ones included); calibrating on the unflagged ones only made every
# later month run at 2-5x the budget (a bug found with the drift monitor, which needs no labels,
# on the first sample run, and fixed before any v2 result was recorded). Drift monitor: monthly alert rate
# and population stability index (PSI) of the raw score vs the model's own training days.
RETRAIN_EVERY_DAYS = 30
RETRAIN_HISTORY_DAYS = 120
DRIFT_ALERT_RATE_RATIO = 2.0    # warn when a month's alert rate is over 2x the budget
DRIFT_PSI_WARN = 0.2            # common rule of thumb: PSI > 0.2 = the population has shifted

# alert cases (cases.py): one case per person per week instead of one alert per day.
# A case is "policy" if any of its days breaks a written rule below, "unusual" otherwise.
# Policy cases are ranked above unusual ones; within a tier, by the case's highest day score.
# These rules are EXAMPLES of policies a company might write; replace them with your own.
CASE_PERIOD = "W"               # pandas period: one case per user per calendar week
CASE_MIN_SCORE = 0.99           # a user-week becomes a candidate case if a day scores >= this
POLICY_RULES = {} if FINCO else {
    "cloud_upload_visits": "Visited a personal cloud / leak site (blocked by policy)",
    "hacking_site_visits": "Visited a hacking-tool site",
    "exe_files": "Copied executables to removable media",
    "after_hours_usb": "Used removable media outside working hours",
}
if FINTECH:
    POLICY_RULES["no_ticket_restricted"] = "Accessed Restricted data without a ticket"
if FINCO:
    POLICY_RULES.update({"cloud_uploads": "Uploaded to a personal cloud", "usb_unregistered": "Used an unregistered USB device",
                         "db_queries_no_ticket": "Queried a database without a ticket"})
BOOTSTRAP_REPS = 1000           # user-level bootstrap for confidence intervals
CI_LEVEL = 0.95

# ---------------------------------------------------------------- explanations
HIGH_RISK_PERCENTILE = 0.999    # twin_score >= this -> HIGH
MEDIUM_RISK_PERCENTILE = 0.99   # twin_score >= this -> MEDIUM, else LOW
REASON_MIN_DEVIATION = 3.0      # only explain features at least 3 spreads from normal
REASON_FALLBACK_DEVIATION = 1.5 # (Dec 2026) if no feature reaches 3, show the largest ones >= 1.5 as "smaller changes"
MAX_REASONS = 3
