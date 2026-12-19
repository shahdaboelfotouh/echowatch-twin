"""Build docs/ECHOWATCH_progress_report.pdf (Digital Twin + Temporal Detection progress report)."""
import io
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

OUT = Path(sys.argv[1])

FONT_DIR = Path("C:/Windows/Fonts")
pdfmetrics.registerFont(TTFont("UI", str(FONT_DIR / "segoeui.ttf")))
pdfmetrics.registerFont(TTFont("UI-Bold", str(FONT_DIR / "segoeuib.ttf")))
pdfmetrics.registerFont(TTFont("UI-Italic", str(FONT_DIR / "segoeuii.ttf")))
pdfmetrics.registerFont(TTFont("UI-Semi", str(FONT_DIR / "seguisb.ttf")))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily("UI", normal="UI", bold="UI-Bold", italic="UI-Italic", boldItalic="UI-Bold")

INK = colors.HexColor("#14171c")
MUTED = colors.HexColor("#5a5f69")
RULE = colors.HexColor("#d9dce1")
ACCENT = colors.HexColor("#1f5fae")
SOFT = colors.HexColor("#eef3fa")
STRIPE = colors.HexColor("#f6f7f9")

body = ParagraphStyle("body", fontName="UI", fontSize=10, leading=14.2, textColor=INK, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=8.6, leading=11.5, textColor=MUTED, spaceAfter=4)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=2, spaceAfter=3)
h1 = ParagraphStyle("h1", fontName="UI-Bold", fontSize=15, leading=19, textColor=INK, spaceBefore=6, spaceAfter=8)
h2 = ParagraphStyle("h2", fontName="UI-Semi", fontSize=11.5, leading=15, textColor=ACCENT, spaceBefore=10, spaceAfter=4)
cell = ParagraphStyle("cell", fontName="UI", fontSize=8.6, leading=11, textColor=INK)
cellb = ParagraphStyle("cellb", parent=cell, fontName="UI-Bold")
head = ParagraphStyle("head", parent=cell, fontName="UI-Semi", textColor=colors.white)
callout = ParagraphStyle("callout", parent=body, fontSize=9.6, leading=13.5, spaceAfter=0)


def P(t, s=body):
    return Paragraph(t, s)


def bullets(items, style=bullet):
    return [Paragraph(t, style, bulletText="•") for t in items]


def table(rows, widths, bold_rows=(), bold_first_col=False, align_right_from=None):
    data = []
    for i, r in enumerate(rows):
        if i == 0:
            data.append([Paragraph(str(c), head) for c in r])
        else:
            st = cellb if i in bold_rows else cell
            data.append([Paragraph(str(c), cellb if (bold_first_col and j == 0) else st) for j, c in enumerate(r)])
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in bold_rows:
        style.append(("BACKGROUND", (0, i), (-1, i), SOFT))
    t.setStyle(TableStyle(style))
    return t


def box(flowables):
    t = Table([[flowables]], colWidths=[170 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT),
                           ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


def chart():
    methods = ["Rule-based", "Global IF\n(no twin)", "Temporal A", "Twin\n(IF + AE)", "Twin + A\nsplit budget"]
    caught = {"CERT r4.2": [8 / 48, 18 / 48, 19 / 48, 28 / 48, 37 / 48],
              "SandboxPay": [5 / 12, 10 / 12, 7 / 12, 10 / 12, 10 / 12]}
    ap = {"CERT r4.2": [0.004, 0.016, 0.174, 0.032, 0.128],
          "SandboxPay": [0.013, 0.024, 0.096, 0.060, 0.117]}
    labels = {"CERT r4.2": ["8/48", "18/48", "19/48", "28/48", "37/48"],
              "SandboxPay": ["5/12", "10/12", "7/12", "10/12", "10/12"]}
    col = {"CERT r4.2": "#1f5fae", "SandboxPay": "#e08a1e"}
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.15))
    x = np.arange(len(methods))
    w = 0.38
    for ax, data, title, fmt in [(axes[0], caught, "Share of test insiders caught (top 1% budget)", None),
                                 (axes[1], ap, "Average precision on test days", "{:.3f}")]:
        for k, (name, vals) in enumerate(data.items()):
            pos = x + (k - 0.5) * w
            ax.bar(pos, vals, w, color=col[name], label=name)
            for px, v, lab in zip(pos, vals, labels[name] if fmt is None else [fmt.format(v) for v in vals]):
                ax.text(px, v + (0.015 if fmt is None else 0.003), lab, ha="center", va="bottom", fontsize=6.3,
                        color="#14171c", rotation=0 if fmt is None else 90)
        ax.set_xticks(x)
        ax.set_xticklabels(methods, fontsize=7.2, color="#5a5f69")
        ax.set_title(title, fontsize=9, loc="left", color="#14171c")
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#d9dce1")
        ax.tick_params(axis="y", labelsize=7, colors="#5a5f69", length=0)
        ax.grid(axis="y", color="#e6e8eb", linewidth=0.6)
        ax.set_axisbelow(True)
    axes[0].set_ylim(0, 1.05)
    axes[0].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    axes[1].set_ylim(0, 0.215)
    axes[0].legend(fontsize=7.2, frameon=False, loc="upper left")
    fig.tight_layout(w_pad=2.5)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=170 * mm, height=170 * mm * 3.15 / 8.6)


def on_page(c, doc):
    c.saveState()
    c.setFont("UI", 7.8)
    c.setFillColor(MUTED)
    if doc.page > 1:
        c.drawString(20 * mm, 287 * mm, "ECHOWATCH  ·  Progress report: Digital Twin and Temporal Detection")
        c.drawRightString(190 * mm, 287 * mm, "17 November 2026")
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.line(20 * mm, 285 * mm, 190 * mm, 285 * mm)
    c.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")
    c.restoreState()


story = []

# ------------------------------------------------------------------ cover
story += [Spacer(1, 52 * mm),
          P("GRADUATION PROJECT  ·  AI &amp; CYBERSECURITY", ParagraphStyle("k", parent=small, fontName="UI-Semi",
                                                                         textColor=ACCENT, fontSize=9)),
          Spacer(1, 4),
          P("ECHOWATCH", ParagraphStyle("t", fontName="UI-Bold", fontSize=34, leading=40, textColor=INK)),
          P("Progress report: Digital Twin and Temporal Detection",
            ParagraphStyle("st", fontName="UI", fontSize=17, leading=22, textColor=INK, spaceAfter=14)),
          P("What has been built and measured so far for proposal components 4.1 (Digital Twin) and 4.2 "
            "(Temporal Insider Threat Detection), evaluated on two synthetic datasets: the public CERT r4.2 "
            "benchmark and SandboxPay, the team's simulated fintech company.",
            ParagraphStyle("lead", parent=body, fontSize=11, leading=16, textColor=MUTED)),
          Spacer(1, 30 * mm),
          P("[Team Member Names]", ParagraphStyle("n", parent=body, fontName="UI-Semi")),
          P("17 November 2026", small),
          PageBreak()]

# ------------------------------------------------------------------ 1 summary
story += [P("1. Summary", h1),
          P("Two of the proposal's four detection components are implemented, evaluated and documented: the "
            "<b>Digital Twin</b> (§4.1) and <b>Temporal Insider Threat Detection</b> (§4.2), together with the "
            "rule-based and classical anomaly-detection baselines that §10 (Phase 2) and §11 require. They run as one "
            "Python codebase that can be pointed at either dataset."),
          box([P("<b>Main results</b> (test period only, analyst reviews the top 1% of user-days)", callout),
               Spacer(1, 3)] + bullets([
              "<b>CERT r4.2:</b> the twin combined with temporal method A catches <b>37 of 48</b> test insiders, "
              "against 18 for the same algorithm without a twin and 8 for fixed rules. Average precision rises from "
              "0.004 (rules) and 0.016 (no twin) to 0.128.",
              "<b>SandboxPay (fintech):</b> the same code with the same settings catches <b>10 of 12</b> test "
              "insiders. Average precision is 0.117, against 0.024 without the twin and 0.013 for rules.",
              "<b>On both datasets</b>, the twin catches loud, short attacks and the temporal method catches slow ones. "
              "Splitting the alert queue between them keeps both strengths.",
              "<b>Weak spot:</b> insiders who act together (collusion) are the hardest to catch one person at a time. "
              "This is the case the Collusion Graph (§4.3) is meant to address, and it is the next component.",
          ], ParagraphStyle("cb", parent=bullet, fontSize=9.6, leading=13.5))),
          Spacer(1, 8),
          P("All model settings were fixed before test results were seen. Every choice between methods was made on "
            "the training period only, and the test period was scored once. Labels are used only for evaluation; "
            "the models never see them."),
          P("2. Status against the proposal", h1),
          table([["Proposal item", "Status", "Notes"],
                 ["§4.1 Digital Twin", "<b>Done</b>",
                  "Per-user and per-role baselines, deviation scores, poisoning guard, explained alerts (JSON)."],
                 ["§4.2 Temporal Detection", "<b>Done</b>",
                  "Three temporal detectors tested; unusual-day count (A) adopted and combined with the twin."],
                 ["Baselines (§10 Phase 2, §11)", "<b>Done</b>",
                  "Rule-based baseline and a global Isolation Forest without the twin."],
                 ["Synthetic enterprise (§9, Phase 2)", "<b>Done</b>",
                  "SandboxPay simulator: 300 staff, 6 insider scenarios, benign decoys, AI-prompt log."],
                 ["§4.3 Collusion Graph", "Next", "Data ready: maker-checker transactions and email links."],
                 ["§4.4 AI Leakage Sentinel", "Data ready",
                  "About 65,000 simulated prompts, 789 labelled as sensitive."],
                 ["§5 Adaptive Response Engine", "Not started",
                  "Alert JSON already carries the behavioural risk level it will need."],
                 ["§6 Investigator Agent, dashboard", "Not started",
                  "Alert JSON gives reasons in plain language as a starting point."]],
                [52 * mm, 24 * mm, 94 * mm]),
          PageBreak()]

# ------------------------------------------------------------------ 3 datasets
story += [P("3. Data", h1),
          P("Real insider-threat data from a company is not available, so, as proposal §9 plans, the work uses a "
            "public reference dataset and a project-built simulation. <b>Both are synthetic.</b> Neither contains "
            "real employees, and the results below are not real-world observations."),
          table([["", "CERT r4.2", "SandboxPay (fintech)"],
                 ["Source", "CERT Division, Carnegie Mellon University. Public, widely used benchmark generated "
                            "independently of this project.",
                  "The team's simulator (simulate_fintech.py), built from the Organization Options document "
                  "(Fintech column)."],
                 ["Company", "Fictional company, 1,000 users", "Cairo payments, wallet and lending company, 300 staff "
                                                              "in 10 departments; Sunday–Thursday work week"],
                 ["Period", "2 Jan 2010 – 17 May 2011 (330,452 user-days)", "5 Jan – 31 Dec 2025 (73,001 user-days)"],
                 ["Logs", "Logon, USB device, file, email, web, monthly staff list",
                  "The same, plus resource access (with data classification and tickets), maker-checker "
                  "transactions, AI-assistant prompts and VPN logons"],
                 ["Insiders", "70 insiders in 3 scenarios; 48 fall in the test period",
                  "22 insiders in 14 cases across 6 scenarios; 12 in the test period"],
                 ["Role in the project", "Independent benchmark: results comparable with other work",
                  "Tests the fintech setting the team chose, including collusion and AI leakage"]],
                [30 * mm, 70 * mm, 70 * mm], bold_first_col=True),
          Spacer(1, 4),
          P("A third, small dataset (a CERT-format sample with 120 users and 7 planted insiders) is generated "
            "automatically and serves only to check that the pipeline runs.", small),
          P("Insider scenarios", h2),
          table([["Dataset", "Scenario", "What happens"],
                 ["CERT", "S1", "After-hours logons, USB use and uploads to a leak site, over 1–2 days"],
                 ["CERT", "S2", "Job hunting, then slow data theft by USB over about 2 months"],
                 ["CERT", "S3", "System administrator installs a keylogger and acts as their supervisor"],
                 ["Fintech", "F-T1", "Developer: late VPN login, clones other teams' repos, archives and uploads them, "
                                     "then resigns"],
                 ["Fintech", "F-T2", "Support agent slowly harvests customer profiles without tickets over 4 weeks, "
                                     "exports and emails them out"],
                 ["Fintech", "F-T3", "DBA queries customer and card tables without a change ticket, dumps them, "
                                     "copies to USB"],
                 ["Fintech", "F-C1", "Refund officer and supervisor: fraudulent refunds to 3 controlled accounts, "
                                     "always approved fast by the same supervisor"],
                 ["Fintech", "F-C2", "Developer and support agent combine code and customer data and send both to "
                                     "the same outside address"],
                 ["Fintech", "F-C3", "Three staff from different teams collect files in the same week, then resign"]],
                [18 * mm, 18 * mm, 134 * mm]),
          Spacer(1, 6),
          P("To measure false alarms honestly, the simulator also adds <b>benign events that look suspicious</b>: "
            "DevOps on-call nights, month-end close in Finance, a support surge week, a ticketed audit export, team "
            "transfers, new laptops, resignations without theft, new hires, and ordinary day-to-day variation "
            "(late days, forgotten tickets, occasional odd but innocent actions)."),
          PageBreak()]

# ------------------------------------------------------------------ 4 method
story += [P("4. What was built", h1),
          P("The pipeline turns raw logs into one row per employee per active day, builds each employee's twin, "
            "scores every day, and explains the highest-scoring days."),
          table([["Step", "Script", "What it does"],
                 ["0", "generate_sample_data.py / simulate_fintech.py", "Creates the synthetic data and answer key"],
                 ["1", "build_features.py", "Logs to user-day features: 23 for CERT; 37 for fintech"],
                 ["2", "labels.py", "Answer key to malicious user-days (evaluation only)"],
                 ["3", "baseline.py", "The Digital Twin: per-user and per-role baselines and deviations"],
                 ["4", "models.py", "Isolation Forest and autoencoder on the deviations; the two baselines"],
                 ["5", "explain.py, evaluate.py", "Alerts with plain-language reasons; metrics and HTML report"],
                 ["+", "temporal.py, combine.py", "Temporal detectors; twin + temporal combination chosen on train"],
                 ["+", "scenario_report.py, validate.py", "Per-scenario results; train-only experiments"]],
                [12 * mm, 62 * mm, 96 * mm]),
          P("4.1 Digital Twin", h2),
          P("For each employee and each day, the twin looks only at the past: the employee's last 40 active days. "
            "From that history it takes the median of each feature as the baseline and the interquartile range, with a "
            "minimum floor, as the normal spread. Today's <b>self deviation</b> is (today − baseline) / spread. A "
            "<b>peer deviation</b> is computed the same way against everyone in the same role, which catches "
            "employees whose own habits are already unusual for their job."),
          P("A <b>poisoning guard</b> keeps days more than 8 spreads from normal out of the baseline, so a slow "
            "insider cannot gradually teach the twin that theft is normal."),
          P("The features follow the profile items listed in proposal §4.1:"),
          table([["Profile item (§4.1)", "Features"],
                 ["Working hours", "First and last activity hour; after-hours logons, emails, web visits and USB use"],
                 ["Accessed resources", "Fintech: resources touched, first-time resources, resources owned by "
                                        "another team, Restricted-data access, access without a ticket"],
                 ["File and data activity", "USB connects, file copies, archives and executables; fintech: customer "
                                            "records viewed, records exported, repositories cloned"],
                 ["Application use", "Web categories (job sites, cloud/leak sites, hacking sites); fintech: AI prompts"],
                 ["Communication", "Emails, recipients, external recipients, attachments, volume"],
                 ["Devices and locations", "Distinct PCs, logons on someone else's PC; fintech: VPN logons"],
                 ["Role context", "Peer deviation against the same role from the monthly staff list"],
                 ["Maker-checker (fintech)", "Refunds and transfers created, repeat beneficiaries, approvals given, "
                                             "approvals in under 2 minutes"]],
                [42 * mm, 128 * mm]),
          P("4.2 Anomaly models and baselines", h2),
          *bullets([
              "<b>Twin + Isolation Forest</b> (300 trees) and <b>twin + autoencoder</b> (32-8-32 neural network) "
              "score the deviation vectors. Their average, as a percentile against training days, is the "
              "<b>twin score</b>.",
              "<b>Rule-based baseline:</b> fixed red-flag rules such as after-hours logon, USB above the company-wide "
              "99th percentile and leak-site visits. Fintech adds four policy-style rules, for example Restricted "
              "access without a ticket.",
              "<b>Global Isolation Forest:</b> the same algorithm on raw features with no per-user twin. It shows what "
              "the twin itself adds.",
          ]),
          P("4.3 Temporal detection", h2),
          P("The twin judges one day at a time, so an insider who is only slightly unusual every day for weeks never "
            "reaches the alert queue. Three detectors on the twin's daily scores were tested:"),
          *bullets([
              "<b>Rolling mean</b> of the twin score over 14 days. Rejected: it fills the queue with employees who are "
              "always unusual rather than those who became unusual.",
              "<b>A: unusual-day count.</b> How many of the employee's last 14 active days scored above their own "
              "90th percentile from the training period. Adopted.",
              "<b>B: CUSUM.</b> Small, steady excesses over the employee's normal add up; normal days drain them. "
              "Kept as a comparison.",
          ]),
          P("Combining the twin with method A by taking the higher score let method A fill the queue. Two fairer "
            "combinations were fixed in advance and compared on the training period only. The <b>split budget</b> "
            "won on both datasets: half the alert queue comes from the twin's ranking and half from method A's."),
          P("4.4 Evaluation protocol", h2),
          *bullets([
              "<b>Time split</b>, never random: the first half of the dates trains the models; the second half is "
              "the test period.",
              "<b>Alert budget:</b> an analyst reviews the top 1% of test user-days (1,508 on CERT r4.2, 348 on "
              "SandboxPay).",
              "<b>Metrics</b> (§11): ROC-AUC, average precision, precision, recall, F1 and false-positive rate at the "
              "budget, plus insiders caught (at least one malicious day in the queue) and days to detection.",
              "<b>Ties</b> are broken randomly with a fixed seed, and the final result is repeated over 50 seeds to "
              "show it is stable.",
          ]),
          PageBreak()]

# ------------------------------------------------------------------ 5 results
story += [P("5. Results", h1),
          chart(),
          P("Bars compare the five main methods on the test period of each dataset. Labels on the left chart show insiders "
            "caught out of insiders in the test period.", small),
          P("5.1 CERT r4.2", h2),
          P("Test period: 150,774 user-days, 558 malicious, 48 insiders (S1: 22, S2: 21, S3: 5). Cells show "
            "average precision · insiders caught.", small),
          table([["Method", "All (48)", "S1 (22)", "S2 (21)", "S3 (5)"],
                 ["Twin (IF + AE)", "0.032 · 28", "0.078 · 18", "0.015 · 5", "0.087 · 5"],
                 ["Temporal A: unusual-day count", "0.174 · 19", "0.004 · 2", "0.186 · 17", "0.000 · 0"],
                 ["Twin + A, split budget", "0.128 · 37", "0.046 · 16", "0.103 · 16", "0.045 · 5"],
                 ["Global Isolation Forest (no twin)", "0.016 · 18", "0.039 · 12", "0.006 · 1", "0.112 · 5"],
                 ["Rule-based", "0.004 · 8", "0.003 · 6", "0.003 · 1", "0.001 · 1"]],
                [62 * mm, 27 * mm, 27 * mm, 27 * mm, 27 * mm], bold_rows=(3,)),
          Spacer(1, 4),
          P("Over 50 tie-break seeds the split budget catches 37–38 insiders (median 37), with recall of malicious "
            "days 0.427–0.444.", small),
          P("5.2 SandboxPay (fintech)", h2),
          P("Test period: 34,726 user-days, 128 malicious, 12 insiders. Cells show average precision · insiders "
            "caught.", small),
          table([["Method", "All (12)", "F-T1 (2)", "F-T2 (2)", "F-T3 (1)", "F-C1 (2)", "F-C2 (2)", "F-C3 (3)"],
                 ["Twin (IF + AE)", "0.060 · 10", "0.215 · 2", "0.017 · 2", "0.013 · 1", "0.007 · 1", "0.006 · 1",
                  "0.020 · 3"],
                 ["Temporal A", "0.096 · 7", "0.004 · 2", "0.180 · 2", "0.000 · 0", "0.022 · 1", "0.003 · 1",
                  "0.003 · 1"],
                 ["Twin + A, split budget", "0.117 · 10", "0.176 · 2", "0.137 · 2", "0.007 · 1", "0.015 · 2",
                  "0.005 · 1", "0.013 · 2"],
                 ["Global IF (no twin)", "0.024 · 10", "0.011 · 2", "0.002 · 1", "0.007 · 1", "0.010 · 2",
                  "0.004 · 2", "0.010 · 2"],
                 ["Rule-based", "0.013 · 5", "0.001 · 0", "0.004 · 2", "0.002 · 1", "0.009 · 1", "0.001 · 1",
                  "0.000 · 0"]],
                [37 * mm, 19 * mm, 19 * mm, 19 * mm, 19 * mm, 19 * mm, 19 * mm, 19 * mm], bold_rows=(3,)),
          Spacer(1, 4),
          P("Over 50 tie-break seeds the split budget catches 10 of 12 insiders for every seed, with recall "
            "0.273–0.320. The autoencoder on its own catches 11 of 12 (recall 0.312), but the combined twin score was "
            "kept because that choice was fixed before the fintech run.", small),
          PageBreak()]

# ------------------------------------------------------------------ 6 findings
story += [P("6. What the results show", h1),
          P("1. The per-employee twin is what makes the ranking useful", h2),
          P("On CERT r4.2 the same Isolation Forest doubles its average precision once it works on per-employee "
            "deviations (0.016 to 0.032) and catches 10 more insiders (18 to 28). On SandboxPay the global model "
            "also reaches 10 of 12 insiders at least once, but ranks malicious days much lower: average precision "
            "0.024 against 0.060 for the twin. Fixed rules perform close to chance on CERT (ROC-AUC 0.51)."),
          P("2. Twin and temporal detection are complementary", h2),
          P("The same pattern appears on both datasets. The twin is strongest on loud, short attacks that involve "
            "something the employee never normally does: CERT S1 and S3, fintech code theft (F-T1) and the database "
            "dump (F-T3). Method A is strongest on slow theft: on CERT S2 it catches 17 of 21 insiders against 5 for "
            "the twin, and on fintech F-T2 its average precision is 0.180 against 0.017. The split budget keeps both: "
            "37 of 48 on CERT, against 28 for the twin alone and 19 for method A alone."),
          P("3. Collusion is the weak spot", h2),
          P("Both SandboxPay test insiders the twin misses are colluders. The F-C1 supervisor's fraudulent "
            "approvals add only a few fast approvals to a normal load of 30 or more per day. The F-C2 developer "
            "clones repositories of their own team, which is normal for them. Each looks only slightly unusual "
            "alone; the signal is in the pair (same maker, same checker, same beneficiaries; two people suddenly "
            "emailing each other and the same outside address). This is direct evidence for the Collusion Graph "
            "(§4.3)."),
          P("4. Most false alarms are unusual but authorised", h2),
          P("Precision at the budget is low on both datasets: about 4% of twin alerts on CERT and 7% on SandboxPay "
            "are malicious days. On SandboxPay most false alarms come from the planted benign decoys: month-end "
            "and audit exports, after-hours work and on-call database access. This is the \"authorised but highly "
            "unusual\" case for which the proposal's response engine prescribes <b>Allow + Alert</b> rather than "
            "blocking (§5)."),
          P("7. Experiments that were tried and rejected", h1),
          P("Possible improvements were judged on the CERT training period only, with the decision rule written "
            "down before each run. The test period was not scored for any of them."),
          table([["Change", "Training-period result (split budget)", "Decision"],
                 ["Reference configuration", "26 of 31 insiders; median 27 over 50 seeds; recall 0.346", "Kept"],
                 ["Method A thresholds without guarded days", "26 of 31; method A alone drops from 22 to 18",
                  "Rejected"],
                 ["\"First-time\" features (first USB use, new PC, new leak site)",
                  "27 of 31, within the reference's tie-break range; recall lower (0.316)", "Rejected"],
                 ["Both together", "27 of 31; method A alone drops to 16", "Rejected"],
                 ["First-time features without \"new PC\"", "Median 27, not above the reference; recall 0.257",
                  "Rejected"]],
                [62 * mm, 82 * mm, 26 * mm]),
          Spacer(1, 4),
          P("The final CERT test run used the reference configuration once: 37 of 48 insiders (median 37 over 50 "
            "seeds), recall 0.434. Test recall was higher than training-period recall, so the validation numbers "
            "did not overstate the method.", small),
          PageBreak()]

# ------------------------------------------------------------------ 8 limits
story += [P("8. Limitations", h1),
          *bullets([
              "<b>Both datasets are synthetic.</b> CERT r4.2 is generated by CERT from a behavioural model, and "
              "SandboxPay by the team. Results describe how the methods behave on these datasets, not on real "
              "employees.",
              "<b>The fintech simulator and detector were built by the same team.</b> Its attacks follow the "
              "Organization Options document closely and are probably easier to spot than real ones. The simulator "
              "was adjusted once, before the reported run, to make normal behaviour less regular (the first version "
              "made every insider trivially detectable). No detector setting was changed for the fintech data.",
              "<b>Realism not yet checked.</b> The Organization Options document (§10) plans to compare simulated "
              "behaviour against real reference datasets (for example TWOS, the Enron email corpus, LANL and "
              "PaySim). This has not been done yet.",
              "<b>Few insiders.</b> SandboxPay has 12 test insiders, so one insider is 8 percentage points. "
              "Per-scenario results there are indicative only.",
              "<b>Low precision.</b> Malicious days are under 0.4% of test days, so most alerts are false alarms "
              "even for the best method. The response engine and the investigator are meant to make these "
              "manageable.",
              "<b>Working hours.</b> The after-hours window (07:00–19:00) is kept from the CERT run so that settings "
              "stay identical across datasets, although the Organization Options document describes fintech work "
              "as mostly 9 to 5.",
          ]),
          P("9. Next steps", h1),
          table([["Proposal item", "Plan"],
                 ["§4.3 Collusion Graph", "Build an employee–resource–transaction graph from transactions.csv and "
                                          "email.csv (maker → checker → beneficiary; person → person). Test on "
                                          "F-C1, F-C2 and F-C3, the scenarios the twin finds hardest."],
                 ["§4.4 AI Leakage Sentinel", "Detect sensitive patterns (national IDs, card numbers, IBANs, API "
                                              "keys, contract clauses) in the simulated prompts and score against "
                                              "the existing labels."],
                 ["§5 Response Engine", "Combine the twin's alerts with policy checks: for example, a Restricted "
                                        "export without a ticket gives Block + Alert, a highly unusual but ticketed "
                                        "export gives Allow + Alert."],
                 ["§6 Investigator Agent and dashboard", "Turn the alert JSON (reasons, timeline, deviations) into "
                                                         "case files and an analyst view."],
                 ["Data realism", "Compare simulated activity with the reference datasets named in the Organization "
                                  "Options document."]],
                [50 * mm, 120 * mm]),
          P("Appendix: code and reproduction", h1),
          P("The two earlier folders (<i>echowatch_twin</i> for CERT and <i>echowatch_fintech</i> for SandboxPay) "
            "have been merged into a single project, <i>echowatch</i>. One setting selects the dataset; the twin, "
            "models, temporal detectors and combination rule are shared code with the same settings. Running the "
            "merged code reproduced the earlier saved results exactly for the CERT-format sample and for SandboxPay. "
            "The full CERT r4.2 download is not stored in the project, so its results are carried over from the "
            "earlier run with the same code path."),
          table([["Run", "Command"],
                 ["CERT-format sample", "python run_pipeline.py"],
                 ["CERT r4.2", "python run_pipeline.py --data-dir data/r4.2"],
                 ["SandboxPay", "python run_pipeline.py --dataset fintech"],
                 ["Temporal, combination, per-scenario",
                  "python temporal.py / combine.py / scenario_report.py --dataset &lt;name&gt; --out-dir "
                  "outputs/&lt;folder&gt;"]],
                [50 * mm, 120 * mm]),
          ]

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm,
                        bottomMargin=17 * mm, title="ECHOWATCH progress report",
                        author="ECHOWATCH team", subject="Digital Twin and Temporal Detection")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print("wrote", OUT)
