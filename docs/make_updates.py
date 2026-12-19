"""Build docs/updates.pdf: what changed in response to the design review (v2 improvements)."""
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("updates.pdf")

FONT_DIR = Path("C:/Windows/Fonts")
pdfmetrics.registerFont(TTFont("UI", str(FONT_DIR / "segoeui.ttf")))
pdfmetrics.registerFont(TTFont("UI-Bold", str(FONT_DIR / "segoeuib.ttf")))
pdfmetrics.registerFont(TTFont("UI-Italic", str(FONT_DIR / "segoeuii.ttf")))
pdfmetrics.registerFont(TTFont("UI-Semi", str(FONT_DIR / "seguisb.ttf")))
registerFontFamily("UI", normal="UI", bold="UI-Bold", italic="UI-Italic", boldItalic="UI-Bold")

INK = colors.HexColor("#14171c")
MUTED = colors.HexColor("#5a5f69")
RULE = colors.HexColor("#d9dce1")
ACCENT = colors.HexColor("#1f5fae")
SOFT = colors.HexColor("#eef3fa")
WARN = colors.HexColor("#fdf3e7")
STRIPE = colors.HexColor("#f6f7f9")

body = ParagraphStyle("body", fontName="UI", fontSize=10, leading=14.2, textColor=INK, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=8.6, leading=11.5, textColor=MUTED, spaceAfter=4)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=2, spaceAfter=3)
title = ParagraphStyle("title", fontName="UI-Bold", fontSize=20, leading=24, textColor=INK, spaceAfter=4)
h1 = ParagraphStyle("h1", fontName="UI-Bold", fontSize=14, leading=18, textColor=INK, spaceBefore=10, spaceAfter=6)
h2 = ParagraphStyle("h2", fontName="UI-Semi", fontSize=11.5, leading=15, textColor=ACCENT, spaceBefore=8, spaceAfter=3)
cell = ParagraphStyle("cell", fontName="UI", fontSize=8.6, leading=11, textColor=INK)
head = ParagraphStyle("head", parent=cell, fontName="UI-Semi", textColor=colors.white)
callout = ParagraphStyle("callout", parent=body, fontSize=9.6, leading=13.5, spaceAfter=0)


def P(t, s=body):
    return Paragraph(t, s)


def bullets(items):
    return [Paragraph(t, bullet, bulletText="•") for t in items]


def table(rows, widths):
    data = [[Paragraph(str(c), head if i == 0 else cell) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), ACCENT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE), ("TOPPADDING", (0, 0), (-1, -1), 4),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 5)]
    style += [("BACKGROUND", (0, i), (-1, i), STRIPE) for i in range(2, len(rows), 2)]
    t.setStyle(TableStyle(style))
    return t


def box(text, bg=SOFT):
    t = Table([[Paragraph(text, callout)]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 7),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("UI", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 12 * mm, "ECHOWATCH · Updates after the design review · November 2026")
    canvas.drawRightString(190 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


s = []
s += [P("ECHOWATCH: updates after the design review", title),
      P("Digital Twin + Temporal Detection · what was changed, why, and what we know so far", small),
      Spacer(1, 6)]

s += [box("<b>In one paragraph.</b> The review raised nine problems. Each was answered with code, a test, "
          "or a document. All code changes are <b>switches</b> in <font face='UI-Semi'>config.py</font> that are "
          "<b>off by default</b>, so the original (v1) results still reproduce exactly (checked on the CERT "
          "sample: every metric identical). Turning them all on gives <b>v2</b>: "
          "<font face='UI-Semi'>python run_pipeline.py --improvements all --all-steps</font>, with results in "
          "<font face='UI-Semi'>outputs/&lt;data&gt;_v2</font>. Three of the suggestions did <b>not</b> work as "
          "first written and were corrected (section 3). After testing on SandboxPay and CERT r4.2, the "
          "<b>recommended</b> setting is <b>v2-lite</b> (<font face='UI-Semi'>--improvements lite</font>): every "
          "switch except peer fallback and retraining. On CERT r4.2 it reaches <b>26 of 28</b> test insiders vs 21 "
          "for v1, at slightly lower precision. When a role change is recorded in LDAP, it cuts the false alerts "
          "that follow by about <b>4x</b> (section 4).")]

# ------------------------------------------------------------------ 1
s += [P("1. The nine review points and what was done", h1)]
s += [table([
    ["Review point", "What was done", "Where"],
    ["<b>No attack model</b>", "Written: who the insider is, four knowledge levels (K0 to K3), what they can do, what is "
     "<b>out of scope</b> (a colleague's login, collusion, unlogged channels, very slow theft, admins), and how slow "
     "theft must be to avoid the volume detector. Stress tests assume the strongest level (K3: knows the features, "
     "the 3/8-spread thresholds and their own baseline).", "docs/THREAT_MODEL.md"],
    ["<b>Can be evaded</b> (under 3 spreads / slow ramp)", "New <b>temporal method C (volume)</b>: total events on "
     "exfiltration channels over the last 20 active days vs the user's rate in the 60 days <i>before</i> that window "
     "(the anchor), with the peer rate as a prior. A ramp cannot raise its own expectation.",
     "baseline.py (volume), combine.py (split3)"],
    ["<b>Alerts are noisy</b>", "<b>Cases</b>: one per person per week instead of one alert per day. Policy breaches "
     "can be ranked first, but whether to do so is <b>chosen on the validation period</b> (see section 3).",
     "cases.py"],
    ["<b>First-time rare events score weakly</b>", "For counts the user almost never has (spread below the floor), "
     "the distance is now the <b>Poisson tail probability</b> of today's count under the user's rate, with the peer "
     "rate as a prior (worth 10 days), written as a z-score.", "baseline.py (sparse_poisson)"],
    ["<b>Legitimate changes never become normal</b>", "The self baseline <b>restarts</b> on an LDAP role change, or "
     "when a non-sensitive feature has been shifted (3+ spreads, same direction) on 10 of the last 14 days. "
     "Sensitive features (exfiltration and policy channels) can never trigger a restart. Every restart is logged "
     "for an analyst to confirm.", "baseline.py (rebaseline), baseline_changes.csv"],
    ["<b>Blind spots</b> (new joiners, small roles, weekends)", "New joiners, and users right after a restart, are "
     "scored <b>against peers only</b> instead of not at all. Roles with fewer than 8 people use their "
     "<b>department</b>, then the <b>whole company</b>. Weekends are compared with <b>weekends</b>.",
     "baseline.py (peer_fallback), build_features.py"],
    ["<b>No evidence on real behaviour</b>", "<b>Train / validation / test</b> periods (40/20/40%); choices made on "
     "validation only. <b>User-level bootstrap 95% CIs</b> in every evaluation. <b>Paired</b> v2 vs v1 "
     "difference. A <b>role-change test</b> and an <b>evasion test</b> (synthetic injection).",
     "models.py, evaluate.py, compare.py, stress_tests.py"],
    ["<b>Models never retrained</b>", "Refit every <b>30 days</b> on the previous 120 days that were <b>not "
     "flagged</b>. A <b>drift monitor</b> shows the monthly alert rate and score shift (PSI) for the fitted-once and "
     "retrained models.", "models.py (retrain), drift_monitor.csv"],
    ["<b>Privacy and legal</b>", "Pre-pilot checklist: Egypt PDPL (Law 151/2020), Central Bank of Egypt rules, labour "
     "law, GDPR if relevant; DPIA, notice, purpose limitation, human in the loop, pseudonymisation, retention, "
     "fairness monitoring. Marked <b>not legal advice</b>; needs counsel and DPO sign-off.",
     "docs/PRIVACY_AND_COMPLIANCE.md"],
], [38, 98, 34])]

# ------------------------------------------------------------------ 2
s += [KeepTogether([P("2. How to run it", h1)] + bullets([
    "<font face='UI-Semi'>python run_pipeline.py --dataset fintech --improvements lite --all-steps</font>: the "
    "<b>recommended</b> v2-lite (all switches except peer fallback and retraining; see section 4).",
    "<font face='UI-Semi'>python run_pipeline.py --dataset fintech --improvements all --all-steps</font>: v2 end to "
    "end (twin, temporal, combination, scenario report, cases).",
    "<font face='UI-Semi'>--improvements three_way_split</font>: v1 on the same three periods, to compare fairly.",
    "<font face='UI-Semi'>--reuse-features outputs/r4.2</font>: skip re-reading the large raw logs.",
    "<font face='UI-Semi'>python compare.py --dirs outputs/fintech_v1_3way outputs/fintech_v2 --names v1 v2</font>: "
    "validation and test side by side with CIs and the paired difference.",
    "<font face='UI-Semi'>python stress_tests.py evasion|role-change --source outputs/fintech_v2</font>: the "
    "synthetic attacker and role-change tests.",
    "Each improvement can be switched on alone: three_way_split, sparse_poisson, volume, rebaseline, peer_fallback, "
    "retrain.",
]))]

# ------------------------------------------------------------------ 3
s += [P("3. What did not work as first written (and was fixed)", h1)]
s += [P("These were found on the CERT sample (the small pipeline-check dataset, not a reported one). Each fix was "
        "made <b>before</b> any SandboxPay or CERT r4.2 v2 result was read. The reason for each fix is recorded "
        "next to the setting in config.py.")]
s += [table([
    ["Suggestion", "What went wrong", "Fix"],
    ["Retrain on days that were not flagged", "Calibrating scores on those days (top 1% removed) pushed every later "
     "month to <b>2 to 5 times</b> the alert budget. The drift monitor caught it; no labels were needed.",
     "Fit on unflagged days, but calibrate on <b>all</b> recent days. Months are back at about 1x the budget."],
    ["Feed the 20-day volume into the twin's models", "One harmless burst kept a user's score high for 20 days, and "
     "method A (unusual-day count) collapsed: AP <b>0.58 to 0.09</b>.",
     "Volume is now a <b>separate detector (method C)</b>, scored only on days with activity on that channel. "
     "It enters the queue as a third candidate split, chosen on validation."],
    ["Rank policy breaches first", "With the example rules (personal-cloud sites, after-hours USB), most candidate "
     "cases \"break policy\", so ranking by it caught <b>5/7</b> insiders instead of 7/7.",
     "Policy-first or score-only is <b>chosen on the validation period</b>. Rules must be ones that normal staff "
     "rarely break."],
], [40, 70, 60])]

# ------------------------------------------------------------------ 4
s += [P("4. Results", h1)]
s += [P("All three datasets are <b>synthetic</b>. Test period unless stated; 1% alert budget; intervals are "
        "user-level bootstrap 95% CIs. Full tables: <font face='UI-Semi'>docs/V2_IMPROVEMENTS.md</font>.")]
s += [P("How the decision was made", h2)] + bullets([
    "Built and debugged on the small CERT sample only.",
    "<b>SandboxPay:</b> v2 (all switches) was clearly <b>worse</b> than v1 (twin: 8/12 vs 12/12 insiders). Its "
    "validation period has no insiders, so nothing could be chosen on it.",
    "An ablation pointed to <b>peer fallback</b> (seen on train) and <b>retraining</b> (seen on test only, so not a "
    "clean result). <b>v2-lite</b> (both off) was written down <b>before</b> any CERT r4.2 v2 result was read.",
    "<b>CERT r4.2</b> was the independent check: v1, v2 and v2-lite compared on validation, then on test.",
])
s += [KeepTogether([P("CERT r4.2 (28 test insiders)", h2),
      table([
          ["Variant", "Twin: insiders", "Twin: AP (CI)", "Chosen queue", "Queue: insiders", "Queue: AP (CI)"],
          ["v1", "13/28", "0.018 (0.011-0.031)", "twin + A", "21/28", "0.079 (0.039-0.145)"],
          ["v2 (all)", "16/28", "0.015 (0.009-0.029)", "twin + A + C", "23/28", "0.044 (0.023-0.085)"],
          ["<b>v2-lite</b>", "16/28", "0.020 (0.011-0.035)", "twin + A + C", "<b>26/28</b>", "0.054 (0.029-0.103)"],
      ], [22, 22, 32, 26, 24, 44]),
      P("Paired v2-lite - v1, chosen queue: share of insiders reached <b>+0.175</b> (CI 0.000 to +0.350); AP -0.025 "
        "on test (CI -0.066 to +0.009) and -0.070 on validation (CI -0.147 to -0.001). So: <b>more insiders "
        "reached, slightly lower precision</b>. A trade-off, not a free win. Scenario 1 (often first-time "
        "behaviour): the twin catches <b>10/11</b> vs 7/11 for v1, which is what Poisson scoring was meant to do.",
        small)])]
s += [KeepTogether([P("SandboxPay (12 test insiders)", h2),
      table([
          ["Variant", "Twin: insiders", "Twin: AP (CI)", "Twin + A: insiders", "Twin + A: AP (CI)"],
          ["v1", "12/12", "0.090 (0.041-0.173)", "11/12", "0.188 (0.082-0.297)"],
          ["v2 (all)", "8/12", "0.056 (0.022-0.108)", "8/12", "0.088 (0.028-0.184)"],
          ["v2-lite", "11/12", "0.089 (0.042-0.185)", "11/12", "0.196 (0.088-0.300)"],
      ], [30, 26, 38, 30, 46]),
      P("Paired v2 - v1: AP -0.095 (CI -0.172 to -0.020), clearly worse. v2-lite - v1: +0.009 (CI -0.020 to "
        "+0.043), level. SandboxPay is not independent evidence for v2-lite, because it helped define it.", small)])]
s += [KeepTogether([P("Evasion stress test (SandboxPay, 10 attackers per profile, attacker knows the system)", h2),
      table([
          ["Attacker profile", "v1 twin", "v1 twin + A", "v2-lite twin", "v2-lite twin + A", "v2-lite + A + C"],
          ["Loud (3 days, far above normal)", "10/10", "10/10", "10/10", "10/10", "10/10"],
          ["Under threshold (20 days, each < 3 spreads)", "9/10", "10/10", "10/10", "10/10", "10/10"],
          ["Slow ramp (40 days, up to ~6 spreads)", "10/10", "10/10", "10/10", "10/10", "10/10"],
          ["Short first-time (2 mild days)", "9/10", "<b>3/10</b>", "9/10", "<b>9/10</b>", "8/10"],
      ], [58, 18, 22, 22, 26, 24]),
      P("Almost every injected attacker is reached on SandboxPay, so person counts barely separate the variants. "
        "The clear difference is the <b>short first-time</b> attacker: in v1, sharing the queue with method A pushes "
        "them out (9 to 3 of 10); with Poisson scoring they stay in (9/10). Under-threshold attack days flagged: "
        "33 to 51 (twin) and 103 to 125 (with C). On the noisier CERT sample, under-threshold attackers went "
        "from 0-1/10 to 4/10.", small)])]
s += [KeepTogether([P("Role-change test (20 users take over another role's behaviour; next 30 days)", h2),
      table([
          ["Mode", "Variant", "Users alerted", "False alerts", "Share of queue", "Real insiders"],
          ["Announced (LDAP)", "v1", "8/20", "31", "11.2%", "11/12"],
          ["", "v2", "9/20", "12", "4.3%", "9/12"],
          ["", "<b>v2-lite</b>", "<b>4/20</b>", "<b>7</b>", "<b>2.5%</b>", "11/12"],
          ["Unannounced (same title)", "v1", "9/20", "64", "23.0%", "10/12"],
          ["", "v2", "11/20", "79", "28.4%", "7/12"],
          ["", "v2-lite", "9/20", "65", "23.4%", "10/12"],
      ], [40, 22, 26, 24, 28, 30]),
      P("When HR records the change, restarting the baseline cuts false alerts about 4x without losing insiders. "
        "When it is not recorded, nothing improves: a shift must last 10 of 14 days, and sensitive channels never "
        "trigger a restart (on purpose). <b>Recording role changes matters more than the algorithm.</b>",
        small)])]
s += [P("Cases and retraining", h2)] + bullets([
    "<b>Cases</b> (one per person-week): about 10-20% fewer items than daily alerts on r4.2 and SandboxPay. At "
    "half the analyst capacity, r4.2 loses only 1 of 29 insiders. Policy-first ranking lost on r4.2 validation "
    "(23/37 vs 26/37), because the example rules fire on ~90% of candidate cases.",
    "<b>Retraining</b> keeps the monthly alert rate near the budget, but on SandboxPay turning it off raised the "
    "twin from 8/12 to 11/12 insiders; it probably let an insider's milder days look normal. It stays off until "
    "it excludes whole flagged users and weeks, not just days.",
])

# ------------------------------------------------------------------ 5
s += [P("5. Limits and next steps", h1)]
s += bullets([
    "<b>Synthetic data only</b>; small numbers (28 and 12 test insiders, 10-20 users per stress cell); many CIs "
    "overlap. CERT r4.2 is the only independent check of v2-lite.",
    "Run the stress tests on CERT r4.2 as well (SandboxPay only so far).",
    "Make retraining safe against poisoning (exclude flagged users and neighbouring weeks), then re-test.",
    "Policy rules that normal staff rarely break, so that policy-first ranking can help.",
    "Before any real pilot: the privacy checklist (DPIA, notice, legal and DPO sign-off) and pseudonymisation "
    "in alerts.",
])

s += [P("6. Files added or changed", h1)]
s += [table([
    ["File", "Change"],
    ["config.py", "New block of v2 switches and settings, each fixed before any v2 result; reasons for the 3 fixes; "
     "the 'lite' preset"],
    ["baseline.py", "v2 twin: Poisson sparse scoring, volume (method C), restarts, peer fallback, weekend baselines"],
    ["build_features.py", "Role per month and department from the monthly LDAP snapshots (v2 only)"],
    ["models.py", "Three-way split, retraining schedule, drift monitor, volume_score column"],
    ["combine.py / scenario_report.py", "Choose on validation when it exists; split3 candidate; method C row"],
    ["evaluate.py", "User-level bootstrap 95% CIs; fitted-once row when retraining is on"],
    ["explain.py / report_card.py", "Volume reasons, peer-only context; volume columns in cards"],
    ["run_pipeline.py", "--improvements, --all-steps, --reuse-features; run_settings.json"],
    ["cases.py, compare.py, stress_tests.py", "New (sections 1 and 4)"],
    ["docs/THREAT_MODEL.md, docs/PRIVACY_AND_COMPLIANCE.md", "New"],
    ["docs/V2_IMPROVEMENTS.md", "New: all result tables, the decision protocol and the caveats"],
    ["README.md, .gitignore", "v2 section; small v2 result files are kept"],
    ["requirements.txt", "scipy added (Poisson / normal tails)"],
], [60, 110])]

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="ECHOWATCH updates", author="ECHOWATCH team")
doc.build(s, onFirstPage=footer, onLaterPages=footer)
print(f"wrote {OUT}")
