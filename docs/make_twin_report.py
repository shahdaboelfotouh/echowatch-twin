"""Build docs/ECHOWATCH_twin_detailed_report.pdf: every file, every concept, example outputs, open work.

Example values are read from the pipeline outputs, so run these first:
    python run_pipeline.py                                   (outputs/sample_r42, incl. report cards)
    python run_pipeline.py --data-dir data/r4.2 + temporal/combine/scenario_report   (outputs/r4.2)
    python run_pipeline.py --dataset fintech + scenario_report                       (outputs/fintech)
Usage:
    python docs/make_twin_report.py docs/ECHOWATCH_twin_detailed_report.pdf
"""
import io
import json
import sys
import textwrap
from html import escape
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C                      # noqa: E402  (cert feature list; fintech extras in C.FINTECH_FEATURES)

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "ECHOWATCH_twin_detailed_report.pdf"
SAMPLE = ROOT / "outputs" / "sample_r42"
R42 = ROOT / "outputs" / "r4.2"
FIN = ROOT / "outputs" / "fintech"
EX_USER, EX_DAY = "FAA8019", "2010-09-09"     # top sample alert, used as the running example

FONT_DIR = Path("C:/Windows/Fonts")
pdfmetrics.registerFont(TTFont("UI", str(FONT_DIR / "segoeui.ttf")))
pdfmetrics.registerFont(TTFont("UI-Bold", str(FONT_DIR / "segoeuib.ttf")))
pdfmetrics.registerFont(TTFont("UI-Italic", str(FONT_DIR / "segoeuii.ttf")))
pdfmetrics.registerFont(TTFont("UI-Semi", str(FONT_DIR / "seguisb.ttf")))
pdfmetrics.registerFont(TTFont("Mono", str(FONT_DIR / "consola.ttf")))
registerFontFamily("UI", normal="UI", bold="UI-Bold", italic="UI-Italic", boldItalic="UI-Bold")

INK = colors.HexColor("#14171c")
MUTED = colors.HexColor("#5a5f69")
RULE = colors.HexColor("#d9dce1")
ACCENT = colors.HexColor("#1f5fae")
SOFT = colors.HexColor("#eef3fa")
WARN = colors.HexColor("#b25e00")
WARN_BG = colors.HexColor("#fdf1e3")

body = ParagraphStyle("body", fontName="UI", fontSize=10, leading=14.2, textColor=INK, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=8.6, leading=11.5, textColor=MUTED, spaceAfter=4)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=2, spaceAfter=3)
h1 = ParagraphStyle("h1", fontName="UI-Bold", fontSize=16, leading=20, textColor=INK, spaceBefore=4, spaceAfter=8)
h2 = ParagraphStyle("h2", fontName="UI-Semi", fontSize=12, leading=15, textColor=ACCENT, spaceBefore=10, spaceAfter=4)
h3 = ParagraphStyle("h3", fontName="UI-Bold", fontSize=10, leading=13, textColor=INK, spaceBefore=6, spaceAfter=2)
cell = ParagraphStyle("cell", fontName="UI", fontSize=8.4, leading=10.8, textColor=INK)
cellb = ParagraphStyle("cellb", parent=cell, fontName="UI-Bold")
head = ParagraphStyle("head", parent=cell, fontName="UI-Semi", textColor=colors.white)
code = ParagraphStyle("code", fontName="Mono", fontSize=7.4, leading=9.4, textColor=INK)
title_st = ParagraphStyle("title", fontName="UI-Bold", fontSize=26, leading=31, textColor=INK, spaceAfter=6)
sub_st = ParagraphStyle("sub", fontName="UI", fontSize=12.5, leading=17, textColor=MUTED, spaceAfter=18)
W = 170 * mm


def P(t, s=body):
    return Paragraph(t, s)


def bullets(items):
    return [Paragraph(t, bullet, bulletText="•") for t in items]


def table(rows, widths, bold_rows=(), bold_first_col=False, hl_rows=()):
    data = []
    for i, r in enumerate(rows):
        if i == 0:
            data.append([Paragraph(str(c), head) for c in r])
        else:
            st = cellb if i in bold_rows else cell
            data.append([Paragraph(str(c), cellb if (bold_first_col and j == 0) else st) for j, c in enumerate(r)])
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), ACCENT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for i in list(bold_rows) + list(hl_rows):
        style.append(("BACKGROUND", (0, i), (-1, i), SOFT if i in bold_rows else colors.HexColor("#fdf1f0")))
    t.setStyle(TableStyle(style))
    return t


def box(flowables, fg=ACCENT, bg=SOFT):
    t = Table([[flowables]], colWidths=[W], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 2.5, fg),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


def codeblock(text):
    t = Table([[Preformatted(text, code)]], colWidths=[W], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6f7f9")),
                           ("BOX", (0, 0), (-1, -1), 0.4, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def fig_image(fig, width=W):
    w, h = fig.get_size_inches()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=width, height=width * h / w)


def style_ax(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#d9dce1")
    ax.tick_params(labelsize=7, colors="#5a5f69", length=0)
    ax.grid(axis="y", color="#e6e8eb", linewidth=0.6)
    ax.set_axisbelow(True)


def caption(t):
    return P(t, small)


# ---------------------------------------------------------------- data for examples
def load_examples():
    ex = {}
    cards = pd.read_csv(SAMPLE / "report_cards.csv.gz", parse_dates=["day"])
    ex["n_cards"] = len(cards)
    ex["card"] = cards[(cards.user == EX_USER) & (cards.day == EX_DAY)].iloc[0]
    twin = pd.read_csv(SAMPLE / "twin.csv.gz", parse_dates=["day"])
    ex["user_twin"] = twin[twin.user == EX_USER].sort_values("day")
    ex["twin_cols"] = twin.shape[1]
    ex["twin_rows"], ex["warmup"], ex["guarded"] = len(twin), int(twin.warmup.sum()), int(twin.guarded.sum())
    scores = pd.read_csv(SAMPLE / "scores.csv.gz", parse_dates=["day"])
    ex["user_scores"] = scores[scores.user == EX_USER].sort_values("day")
    ex["scores_row"] = scores[(scores.user == EX_USER) & (scores.day == EX_DAY)].iloc[0]
    ex["labels"] = pd.read_csv(SAMPLE / "labels.csv", parse_dates=["day"])
    feat = pd.read_csv(SAMPLE / "features.csv.gz", parse_dates=["day"])
    ex["feat_row"] = feat[(feat.user == EX_USER) & (feat.day == EX_DAY)].iloc[0]
    ex["feat_rows"], ex["users"] = len(feat), feat.user.nunique()
    ex["sample_split"] = json.loads((SAMPLE / "split.json").read_text())
    ex["sample_alert"] = next(a for a in json.loads((SAMPLE / "alerts_top20.json").read_text())
                              if a["user"] == EX_USER and a["date"] == EX_DAY)
    ex["profile"] = json.loads((SAMPLE / "twin_profiles.json").read_text())[EX_USER]
    ex["r42_metrics"] = pd.read_csv(R42 / "metrics_table.csv", index_col=0)
    ex["r42_scen"] = pd.read_csv(R42 / "scenario_metrics.csv")
    ex["r42_missed"] = pd.read_csv(R42 / "missed_insiders.csv")
    ex["r42_split"] = json.loads((R42 / "split.json").read_text())
    ex["r42_combo"] = json.loads((R42 / "combo_choice.json").read_text())
    ex["fin_metrics"] = pd.read_csv(FIN / "metrics_table.csv", index_col=0)
    ex["fin_scen"] = pd.read_csv(FIN / "scenario_metrics.csv")
    ex["sample_metrics"] = pd.read_csv(SAMPLE / "metrics_table.csv", index_col=0)
    return ex


# ---------------------------------------------------------------- figures
def pipeline_figure():
    fig, ax = plt.subplots(figsize=(8.6, 2.9))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 34)
    ax.axis("off")
    steps = [("Raw logs", "logon, device, file,\nemail, http, LDAP"), ("1  Features", "build_features.py\n23 numbers / user-day"),
             ("3  Digital Twin", "baseline.py\nnormal + distance"), ("4  AI models", "models.py\nIsolation Forest\n+ Autoencoder"),
             ("5  Outputs", "explain / evaluate\nreport_card.py")]
    xs = [1, 21, 41, 61, 81]
    for (t, s), x in zip(steps, xs):
        hl = t.startswith(("3", "4"))
        ax.add_patch(matplotlib.patches.FancyBboxPatch((x, 15), 17, 16, boxstyle="round,pad=0.4,rounding_size=1.2",
                     fc="#eef3fa" if hl else "#f6f7f9", ec="#1f5fae" if hl else "#c9ced6", lw=0.9))
        ax.text(x + 8.5, 27.5, t, ha="center", va="center", fontsize=8.2, weight="bold", color="#14171c")
        ax.text(x + 8.5, 21, s, ha="center", va="center", fontsize=6.6, color="#5a5f69", linespacing=1.25)
    for x in xs[:-1]:
        ax.annotate("", xy=(x + 20.2, 23), xytext=(x + 17.8, 23), arrowprops=dict(arrowstyle="-|>", color="#5a5f69", lw=0.9))
    ax.add_patch(matplotlib.patches.FancyBboxPatch((81, 1.5), 17, 9, boxstyle="round,pad=0.4,rounding_size=1.2",
                 fc="#fdf1e3", ec="#b25e00", lw=0.9))
    ax.text(89.5, 6, "2  Labels (answer key)\nlabels.py: grading only", ha="center", va="center", fontsize=6.6, color="#14171c")
    ax.annotate("", xy=(89.5, 14.6), xytext=(89.5, 11), arrowprops=dict(arrowstyle="-|>", color="#b25e00", lw=0.8, ls="--"))
    ax.add_patch(matplotlib.patches.FancyBboxPatch((61, 1.5), 17, 9, boxstyle="round,pad=0.4,rounding_size=1.2",
                 fc="#f6f7f9", ec="#c9ced6", lw=0.9))
    ax.text(69.5, 6, "Temporal detectors\ntemporal / combine", ha="center", va="center", fontsize=6.6, color="#14171c")
    ax.annotate("", xy=(69.5, 11), xytext=(69.5, 14.6), arrowprops=dict(arrowstyle="-|>", color="#5a5f69", lw=0.8))
    return fig_image(fig)


def baseline_figure(ex):
    """One feature for the example user: history, 40-day median and IQR band, today."""
    t = ex["user_twin"]
    f = "last_activity_hour"
    day = pd.Timestamp(EX_DAY)
    hist = t[t.day <= day].tail(70)
    fig, ax = plt.subplots(figsize=(8.6, 2.7))
    base, spread = hist[f + "__base"], hist[f + "__spread"].clip(lower=C.FEATURES[f][0])
    ax.fill_between(hist.day, base - spread / 2, base + spread / 2, color="#1f5fae", alpha=0.13, lw=0,
                    label="normal band (median ± half the spread)")
    ax.plot(hist.day, base, color="#1f5fae", lw=1.4, label="own normal: median of last 40 active days")
    ax.plot(hist.day, hist[f + "__peer_base"], color="#e08a1e", lw=1.1, ls="--", label="peers' normal (same role)")
    ax.scatter(hist.day[hist.day < day], hist[f][hist.day < day], s=7, color="#5a5f69", label="what they actually did")
    today = hist[hist.day == day].iloc[0]
    ax.scatter([day], [today[f]], s=40, color="#e34948", zorder=5, label="today")
    ax.annotate(f"today {today[f]:.1f}h  →  {today[f + '__self_dev']:+.1f} spreads from own normal",
                (day, today[f]), xytext=(-250, -4), textcoords="offset points", fontsize=7, color="#e34948")
    ax.set_title(f"Last activity hour of {EX_USER}: how the twin learns 'normal'", fontsize=9, loc="left")
    ax.set_ylabel("hour of day", fontsize=7.5, color="#5a5f69")
    style_ax(ax)
    ax.legend(fontsize=6.4, frameon=False, loc="upper left", ncol=2)
    ax.set_ylim(hist[f].min() - 1, hist[f].max() + 3.2)
    fig.autofmt_xdate()
    return fig_image(fig)


def card_figure(ex):
    c = ex["card"]
    F = C.FEATURE_NAMES
    s = np.array([c[f + "__distance_self"] for f in F], float)
    p = np.array([c[f + "__distance_peers"] for f in F], float)
    labels = [C.FEATURES[f][1] for f in F]
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    y = np.arange(len(F))[::-1]
    ax.barh(y + 0.2, s, 0.4, color="#1f5fae", label="distance from own normal")
    ax.barh(y - 0.2, p, 0.4, color="#e08a1e", label="distance from peers' normal")
    ax.axvline(C.REASON_MIN_DEVIATION, color="#e34948", lw=0.8, ls="--")
    ax.text(C.REASON_MIN_DEVIATION + 0.1, len(F) - 0.4, "3 spreads = 'unusual'", fontsize=6.5, color="#e34948")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=6.6)
    ax.set_xlabel("spreads from normal", fontsize=7.5, color="#5a5f69")
    ax.set_title(f"Report card distances: {EX_USER} on {EX_DAY}", fontsize=9, loc="left")
    style_ax(ax)
    ax.grid(axis="x", color="#e6e8eb", linewidth=0.6)
    ax.grid(axis="y", visible=False)
    ax.legend(fontsize=6.8, frameon=False, loc="lower right")
    return fig_image(fig)


def timeline_figure(ex):
    sc = ex["user_scores"]
    lab = ex["labels"]
    bad = set(lab[lab.user == EX_USER].day)
    fig, ax = plt.subplots(figsize=(8.6, 2.5))
    ax.plot(sc.day, sc.twin_score, color="#1f5fae", lw=0.9, label="twin_score")
    m = sc.day.isin(bad)
    ax.scatter(sc.day[m], sc.twin_score[m], color="#e34948", s=14, zorder=5, label="malicious day (answer key)")
    split_end = pd.Timestamp(ex["sample_split"]["train_end"])
    ax.axvline(split_end, color="#5a5f69", lw=0.8, ls=":")
    ax.text(split_end, 0.03, "  train | test", fontsize=6.5, color="#5a5f69")
    ax.axhline(C.MEDIUM_RISK_PERCENTILE, color="#b25e00", lw=0.7, ls="--")
    ax.set_ylim(0, 1.04)
    ax.set_title(f"Daily twin_score for {EX_USER} (sample data)", fontsize=9, loc="left")
    style_ax(ax)
    ax.legend(fontsize=6.8, frameon=False, loc="lower left")
    fig.autofmt_xdate()
    return fig_image(fig)


def results_figure(ex):
    sc = ex["r42_scen"]
    s = sc[sc.scenario == "all"].set_index("method")
    names = [("Rule-based", "Baseline: rule-based"), ("Global IF\n(no twin)", "Baseline: global Isolation Forest (no twin)"),
             ("Twin\nIF only", "Twin + Isolation Forest only"), ("Twin\nAE only", "Twin + Autoencoder only"),
             ("Twin\n(IF + AE)", "ECHOWATCH Digital Twin (IF + AE)"),
             ("Temporal A", "Temporal A: unusual-day count (14 days)"),
             ("Twin + A\nsplit", "Twin + A: split budget (0.5% + 0.5%) [chosen on train]")]
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 2.9))
    x = np.arange(len(names))
    caught = [s.loc[m, "insiders_caught"] / s.loc[m, "insiders_in_test"] for _, m in names]
    ap = [s.loc[m, "average_precision"] for _, m in names]
    cols = ["#b5b3ad"] * 2 + ["#8fb3e3"] * 2 + ["#1f5fae"] + ["#b5b3ad"] + ["#e08a1e"]
    for ax, vals, title, fmt in [(axes[0], caught, "CERT r4.2: share of 48 test insiders caught", "{:.0%}"),
                                 (axes[1], ap, "CERT r4.2: average precision (test days)", "{:.3f}")]:
        ax.bar(x, vals, 0.65, color=cols)
        for px, v in zip(x, vals):
            ax.text(px, v, fmt.format(v), ha="center", va="bottom", fontsize=6.3)
        ax.set_xticks(x)
        ax.set_xticklabels([n for n, _ in names], fontsize=6.2)
        ax.set_title(title, fontsize=8.6, loc="left")
        style_ax(ax)
    fig.tight_layout(w_pad=2)
    return fig_image(fig)


# ---------------------------------------------------------------- page decoration
def on_page(c, doc):
    c.saveState()
    c.setFont("UI", 7.8)
    c.setFillColor(MUTED)
    if doc.page > 1:
        c.drawString(20 * mm, 287 * mm, "ECHOWATCH  ·  Digital Twin: detailed technical report")
        c.drawRightString(190 * mm, 287 * mm, "22 November 2026")
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.line(20 * mm, 285 * mm, 190 * mm, 285 * mm)
    c.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")
    c.restoreState()


def f3(v):
    return f"{v:.3f}"


# ---------------------------------------------------------------- content
def build(ex):
    s = []
    r42 = ex["r42_scen"]
    r42all = r42[r42.scenario == "all"].set_index("method")
    twin_r42 = r42all.loc["ECHOWATCH Digital Twin (IF + AE)"]
    combo_r42 = r42all.loc["Twin + A: split budget (0.5% + 0.5%) [chosen on train]"]
    fin = ex["fin_scen"]
    finall = fin[fin.scenario == "all"].set_index("method")
    card = ex["card"]

    # ---------- cover
    s += [Spacer(1, 40 * mm), P("ECHOWATCH Digital Twin", title_st),
          P("Detailed technical report: what is in every file, how each idea works, example outputs, "
            "and what still needs work", sub_st)]
    s.append(box([P("<b>In one paragraph.</b> For every employee and every day they are active, the Digital Twin "
                    "writes a <b>daily report card</b> of 23 behaviour numbers (logons, working hours, USB, file copies, "
                    "email, web). It learns what is <b>normal</b> for that person from their own last 40 active days, and "
                    "what is normal for their <b>job</b> from everyone in the same role. It then measures <b>how far today is "
                    "from normal</b>, and two AI models, an <b>Isolation Forest</b> and an <b>Autoencoder</b>, turn those "
                    "distances into a single risk score. The analyst reviews the top 1% of days, each with plain-language "
                    "reasons.", body)]))
    s.append(Spacer(1, 6 * mm))
    s.append(table([
        ["", "CERT r4.2 (public benchmark)", "SandboxPay fintech (own simulation)"],
        ["Features per user-day", "23", "37 (23 + 14 fintech)"],
        ["Twin (IF + AE): insiders caught, top 1%", f"{int(twin_r42.insiders_caught)} / {int(twin_r42.insiders_in_test)}",
         f"{int(finall.loc['ECHOWATCH Digital Twin (IF + AE)'].insiders_caught)} / 12"],
        ["Twin + temporal A (split budget)", f"{int(combo_r42.insiders_caught)} / {int(combo_r42.insiders_in_test)}",
         f"{int(finall.loc['Twin + A: split budget (0.5% + 0.5%) [chosen on train]'].insiders_caught)} / 12"],
        ["Rule-based baseline", f"{int(r42all.loc['Baseline: rule-based'].insiders_caught)} / 48",
         f"{int(ex['fin_metrics'].loc['Baseline: rule-based'].insiders_caught)} / 12"],
    ], [70 * mm, 50 * mm, 50 * mm], bold_first_col=True))
    s.append(Spacer(1, 6 * mm))
    s.append(P("Both datasets are synthetic: neither contains real employees. Numbers in this report come from the files "
               "in <font face='Mono'>outputs/</font> and are rebuilt by <font face='Mono'>docs/make_twin_report.py</font>.", small))
    s.append(PageBreak())

    # ---------- contents
    s.append(P("Contents", h1))
    for line in ["1. The big picture: the pipeline in one diagram",
                 "2. What is in every file (code, inputs, outputs)",
                 "3. Concepts explained in detail",
                 "    3.1 User-day and the 23 features · 3.2 Learning what is normal · 3.3 Measuring the distance · "
                 "3.4 Same-job peers · 3.5 Poisoning guard · 3.6 Isolation Forest · 3.7 Autoencoder · "
                 "3.8 From model outputs to one twin_score · 3.9 Time split · 3.10 Alert budget and metrics · "
                 "3.11 Baselines · 3.12 Explanations · 3.13 Temporal detectors · 3.14 Combining twin + temporal · "
                 "3.15 Validation discipline · 3.16 The daily report card",
                 "4. Example outputs, step by step (one insider followed through the whole pipeline)",
                 "5. Results",
                 "6. What might need more work",
                 "7. Glossary"]:
        s.append(P(line, body))
    s.append(PageBreak())

    # ---------- 1 big picture
    s.append(P("1. The big picture", h1))
    s.append(P("The project is a chain of small scripts. Each reads the previous step's file from the output folder and "
               "writes its own, so any step can be re-run alone. <font face='Mono'>run_pipeline.py</font> runs steps 0-5 "
               "in order; the temporal scripts are run afterwards."))
    s.append(pipeline_figure())
    s.append(caption("Blue boxes are the Digital Twin itself. The answer key (orange) is used only to grade results, "
                     "never to train anything."))
    s.append(table([
        ["Step", "Script", "Reads", "Writes", "In one sentence"],
        ["0", "generate_sample_data.py / simulate_fintech.py", "-", "data/&lt;name&gt;/*.csv", "Makes synthetic logs with planted insiders"],
        ["1", "build_features.py", "raw logs", "features.csv.gz, primary_pc.csv", "One row per person per active day, 23 numbers"],
        ["2", "labels.py", "answers/", "labels.csv", "Which person-days were malicious (grading only)"],
        ["3", "baseline.py", "features", "twin.csv.gz, twin_profiles.json", "Own + peer normal, distance from each"],
        ["4", "models.py", "twin", "scores.csv.gz, models/*.joblib", "Isolation Forest + Autoencoder score every day"],
        ["5a", "explain.py", "scores + twin", "alerts.jsonl", "Top 1% of days with written reasons"],
        ["5b", "evaluate.py", "scores + labels", "metrics.json, report.html", "How well each method finds insiders"],
        ["5c", "report_card.py", "twin + scores", "report_cards.csv.gz / .html", "The daily report card, one per person-day"],
        ["+", "temporal.py", "scores", "temporal_scores.csv.gz", "Adds memory: slow, repeated oddness"],
        ["+", "combine.py", "scores, temporal", "combo_choice.json", "Picks how to share the alert queue (train only)"],
        ["+", "scenario_report.py", "all", "scenario_metrics.csv, missed_insiders.csv", "Breakdown by attack type"],
        ["+", "validate.py", "train period", "outputs/validation/", "Tests ideas without touching test data"],
    ], [9 * mm, 42 * mm, 25 * mm, 42 * mm, 52 * mm]))
    s.append(PageBreak())

    # ---------- 2 files
    s.append(P("2. What is in every file", h1))
    s.append(P("2.1 Code", h2))
    files = [
        ["File", "What it contains", "Key functions"],
        ["config.py", "Every tunable number in one place: dataset switch (cert / fintech), working hours (07:00-19:00), "
         "weekend days, keyword lists for job / cloud / hacking sites, the feature list with floors, twin window (40), "
         "warm-up (15), guard (8 spreads), model sizes, alert budget (1%), temporal and combination settings, "
         "explanation thresholds.", "add_dataset_arg, enable_first_time_features"],
        ["cert_io.py", "Reads CERT CSVs that may or may not have a header row; reads big files in 1M-row chunks so "
         "the 14 GB http.csv fits on a laptop; parses dates; adds hour / day / weekend columns.",
         "has_header, read_chunks, parse_dates, add_time_columns"],
        ["generate_sample_data.py", "Builds a small CERT-format company (120 users, ~10 months) with 7 planted insiders "
         "across the 3 CERT scenarios, plus an answers folder. Used to check the pipeline runs in ~30 s.", "main"],
        ["simulate_fintech.py", "Simulates SandboxPay, a Cairo fintech: teams, roles, VPN, resource access, maker-checker "
         "refunds/transfers, AI-assistant prompts, and 6 insider scenarios (code theft, data harvesting, DB exfiltration, "
         "maker-checker fraud, code + data, group resignation).", "main"],
        ["build_features.py", "Turns each raw log into per-user-per-day counts and joins them. Also finds each user's "
         "'own' PC (most used in first 30 days) so logons elsewhere can be counted. Fintech adds access, transaction and "
         "AI-prompt features.", "logon_features, device_features, file_features, email_features, http_features, "
         "access_features, transaction_features, ai_features, load_roles"],
        ["labels.py", "Reads the answer key and marks each malicious user-day with its scenario. If an insider's detail "
         "file is missing, all active days in their window are used (flag approx=1).", "main"],
        ["baseline.py", "The Digital Twin: past-only rolling median and IQR per user (40 days) and per role (40 days), "
         "two-pass poisoning guard, self and peer deviations, current profile per user.",
         "self_baseline, peer_baseline, build_profiles"],
        ["models.py", "Time split; fits Isolation Forest and Autoencoder on train days' deviations; converts both to "
         "percentiles and averages them into twin_score; rule-based and global (no-twin) Isolation Forest baselines.",
         "time_split, fit_isolation_forest, fit_autoencoder, ae_errors, rule_scores, percentile_vs"],
        ["explain.py", "Takes the top 1% of test days and writes, for each, up to 3 features that are furthest from normal "
         "in a readable sentence, plus risk level and both model scores.", "reasons_for, risk_level, fmt_value"],
        ["evaluate.py", "Grades every method on the test period: ROC-AUC, average precision, precision / recall / F1 / "
         "false-positive rate at the budget, insiders caught, days to detect. Writes report.html with charts.",
         "evaluate_method, ranked_flags, html_report"],
        ["report_card.py", "<b>New.</b> One card per person per day: the 23 values, own normal, peers' normal, both "
         "distances, Isolation Forest / Autoencoder / twin scores, risk level, and each feature's share of the "
         "Autoencoder's error. CSV for all days, HTML for selected days, terminal print for one person.",
         "build_cards, ae_shares, select, print_card, html_cards"],
        ["temporal.py", "Detectors with memory on top of twin_score: 14-day rolling mean, A = unusual-day count, "
         "B = CUSUM, and max(twin, CUSUM percentile).", "user_train_stats, add_temporal_scores"],
        ["combine.py", "Two ways to share the 1% queue between the twin and method A ('split' and 'dedup'); chooses one "
         "using train-period insiders only.", "split_budget, dedup_budget, run_combo"],
        ["scenario_report.py", "Per-scenario metrics for every method, list of missed insiders with their top deviations, "
         "tie-break sensitivity.", "scenario_table, missed_insiders, tie_break_range"],
        ["validate.py", "Runs experiments (first-time features, guarded p90) and reports train-period results only.",
         "build, report, validation_counts"],
        ["run_pipeline.py", "Runs steps 0 to 5c in order with one command.", "main"],
        ["docs/make_*.py", "Build the PDFs in docs/: progress report, folder guide, and this report.", "-"],
    ]
    s.append(table(files, [32 * mm, 95 * mm, 43 * mm], bold_first_col=True))

    s.append(P("2.2 Input data (per dataset folder)", h2))
    s.append(table([
        ["File", "One row is…", "Used for"],
        ["logon.csv", "a logon or logoff on a PC (fintech: + office / VPN channel)", "logons, hours, PCs, after-hours"],
        ["device.csv", "a USB connect / disconnect", "USB features"],
        ["file.csv", "a file copied to removable media", "file copies, .exe, archives"],
        ["email.csv", "a sent email with recipients, size, attachments", "email features, external recipients"],
        ["http.csv", "a web page visit (URL)", "job / cloud-leak / hacking sites (keyword match)"],
        ["LDAP/*.csv", "the monthly employee list with role", "role = the peer group"],
        ["answers/", "the insider answer key", "labels only (evaluation)"],
        ["access.csv, transactions.csv, ai_prompts.csv", "fintech only: resource access, refunds / transfers, AI use",
         "the 14 fintech features"],
    ], [42 * mm, 75 * mm, 53 * mm]))

    s.append(P("2.3 Output files (per output folder, e.g. outputs/r4.2)", h2))
    s.append(table([
        ["File", "Contents", "Size on the sample"],
        ["features.csv.gz", "user, day, role, is_weekend + the 23 features", f"{ex['feat_rows']:,} rows, {ex['users']} users"],
        ["primary_pc.csv", "each user's own PC", f"{ex['users']} rows"],
        ["labels.csv / insiders_summary.csv", "malicious user-days / one row per insider", "110 days, 7 insiders"],
        ["twin.csv.gz", "per user-day: values, own normal (__base), spread (__spread), own distance (__self_dev), "
         "peer distance (__peer_dev), peer normal (__peer_base), warmup and guarded flags",
         f"{ex['twin_rows']:,} rows × {ex['twin_cols']} columns"],
        ["twin_profiles.json", "each user's latest twin: typical hours, baseline values, guarded-day count", f"{ex['users']} profiles"],
        ["scores.csv.gz", "twin_score, if_pct, ae_pct, raw scores, rule_score, global_if_score, train/test",
         f"{ex['n_cards']:,} rows"],
        ["models/*.joblib", "fitted Isolation Forest, Autoencoder (+ scaler), global IF, score calibration", "4 files"],
        ["split.json", "train end date, row counts, rule list, autoencoder epochs", "-"],
        ["alerts.jsonl / alerts_top20.json", "explained alerts (JSON contract for Risk Fusion)", "114 alerts"],
        ["metrics.json / metrics_table.csv / report.html", "evaluation of all methods", "5 methods"],
        ["report_cards.csv.gz / report_cards.html", "<b>new</b>: the daily report card", f"{ex['n_cards']:,} cards × 126 columns"],
        ["temporal_scores.csv.gz, combo_choice.json, scenario_metrics.csv, missed_insiders.csv, insider_split.csv",
         "temporal scores and extra evaluation (r4.2 and fintech)", "-"],
    ], [48 * mm, 87 * mm, 35 * mm]))
    s.append(PageBreak())

    # ---------- 3 concepts
    s.append(P("3. Concepts explained in detail", h1))
    s.append(box([P("<b>The core idea, by analogy.</b> Your bank knows you usually spend about 200 EGP at a café near "
                    "home, so a 20,000 EGP purchase abroad at 3 AM stands out. It doesn't compare you with a fixed rule "
                    "('flag anything over 10,000'); it compares you with <i>you</i>. The Digital Twin does the same for "
                    "each employee's work habits, and also compares them with colleagues who do the same job.", body)]))

    s.append(P("3.1 The user-day and the 23 features", h2))
    s.append(P("The unit of everything is a <b>user-day</b>: one person on one day they were active. Days with no "
               "activity are skipped, so 'the last 40 days' always means the last 40 <i>active</i> days. For each "
               "user-day, <font face='Mono'>build_features.py</font> counts 23 things. Each feature has a <b>kind</b> "
               "that decides which direction is suspicious, and a <b>floor</b> (explained in 3.3)."))
    rows = [["#", "Feature", "Meaning", "Kind", "Floor"]]
    for i, (f, (floor, label, kind)) in enumerate(C.FEATURES.items(), 1):
        rows.append([i, f"<font face='Mono'>{f}</font>", label, kind, f"{floor:g}"])
    s.append(table(rows, [8 * mm, 45 * mm, 77 * mm, 20 * mm, 20 * mm]))
    s.append(P("Kinds: <b>count</b> - only <i>more</i> than usual is suspicious; <b>hour</b> - both earlier and later "
               "are suspicious; <b>logsize</b> - email bytes on a log scale, so 10 MB vs 1 MB counts like 1 MB vs 100 KB. "
               "'After-hours' means before 07:00 or from 19:00, or on a weekend (Sat/Sun for CERT, Fri/Sat for "
               "SandboxPay). Web categories are found by keywords in the URL (lists in config.py).", small))
    s.append(P("The fintech dataset adds 14 features: " + ", ".join(
        f"<font face='Mono'>{f}</font>" for f in C.FINTECH_FEATURES) + ". They answer 'is it normal for <i>this</i> "
        "person to touch this resource, approve this fast, export this much?'", small))

    s.append(P("3.2 Learning what is normal (own baseline)", h2))
    s.append(P("For every user-day, the twin looks <b>only at that user's past</b>: the previous "
               f"{C.BASELINE_WINDOW} active days, never today and never the future. From those days it computes two "
               "numbers per feature:"))
    s += bullets([
        "<b>Normal = the median.</b> Sort the 40 values and take the middle one. The median is used instead of the "
        "average because one crazy day (e.g. a 500-email day) moves the average a lot but barely moves the median.",
        "<b>Spread = the interquartile range (IQR)</b>: the 75th percentile minus the 25th percentile, i.e. how wide the "
        "middle half of the person's days is. A person whose logoff time varies between 17:00 and 19:00 has a wider "
        "spread than one who always leaves at 17:30, so the same 21:00 logoff is less surprising for the first.",
        f"<b>Warm-up.</b> Until a user has {C.MIN_HISTORY} past active days, the twin is not 'ready' and the day is not "
        f"scored (on the sample: {ex['warmup']:,} warm-up days). This avoids judging a new joiner on two days of history.",
        "<b>Past-only (no leakage).</b> Technically, values are shifted by one day before the rolling window, so today "
        "never counts towards its own normal. This is what makes the system usable live: tomorrow's data is never "
        "needed to score today.",
    ])
    s.append(baseline_figure(ex))
    s.append(caption("Real sample data. The blue line is the user's own normal and moves slowly as the 40-day window "
                     "slides; the shaded band shows the spread; the orange line is the same-role peers' normal."))

    s.append(P("3.3 Measuring how far today is from normal", h2))
    s.append(P("The distance (called <b>deviation</b> in the code) is a robust z-score:"))
    s.append(codeblock("distance = (today - normal) / max(spread, floor)          then clipped to [-20, +20]"))
    s.append(P("It is measured in <b>spreads</b>: 0 means a typical day, +1 means one spread above normal, and 3 or "
               "more is treated as clearly unusual (<font face='Mono'>REASON_MIN_DEVIATION = 3</font>). Three details "
               "matter:"))
    s += bullets([
        "<b>The floor.</b> If someone has never used USB, their median and IQR are both 0, and one USB connect "
        "would be 1 / 0 = infinity. The floor sets a minimum spread per feature (1 for most counts, 2 for emails, 5 for "
        "web visits, 0.5 for email volume). One USB connect for a never-USB user is therefore 1 / 1 = 1 spread: "
        "noted, but not alarming.",
        "<b>The clip at ±20</b> stops a single absurd value (e.g. 400 file copies) from dominating everything the models "
        "see; 20 spreads is already off the charts.",
        "<b>Worked example</b> from the report card in section 4: "
        f"{EX_USER} copied {card['file_copies__today']:g} files to USB; their normal is "
        f"{card['file_copies__normal_self']:g} with spread 0 → floor 1, so distance = "
        f"({card['file_copies__today']:g} − {card['file_copies__normal_self']:g}) / 1 = "
        f"{card['file_copies__distance_self']:+.1f} spreads.",
    ])

    s.append(P("3.4 Same-job peers (peer baseline)", h2))
    s.append(P("The own baseline has a blind spot: if someone has <i>always</i> behaved oddly for their job (for "
               "example an accountant who has always copied files to USB), their own normal already includes it. The "
               "peer baseline compares them with colleagues instead."))
    s += bullets([
        "Peers = everyone with the same <b>role</b> in the LDAP employee list (e.g. ProductionLineWorker, "
        "SoftwareEngineer). In SandboxPay the roles come from the simulated org chart.",
        "For each role and day the twin takes the median and IQR across the role's members, then a past-only "
        f"rolling median of those over the last {C.PEER_WINDOW} role-days (ready after {C.PEER_MIN_HISTORY}).",
        "Peer distance = (today − peers' normal) / max(peers' spread, floor), clipped like the own distance.",
        "Peers' baselines are built from <b>guarded</b> history (next section), so one insider's extreme days don't "
        "shift what is 'normal' for the whole role.",
        "Each day therefore has <b>46 distance numbers</b>: 23 from own normal + 23 from peers' normal. These 46 numbers "
        "are what the two AI models read.",
    ])

    s.append(P("3.5 Poisoning guard", h2))
    s.append(P("A patient insider could try to 'teach' the twin: steal a little, then a bit more, until exfiltration "
               "looks normal. The twin defends against this with two passes:"))
    s += bullets([
        f"<b>Pass 1:</b> compute baselines and distances normally. Any day with a feature more than "
        f"{C.GUARD_THRESHOLD:g} spreads from normal is marked <b>guarded</b>.",
        "<b>Pass 2:</b> recompute every baseline with guarded days removed from the history. Guarded days are still "
        "scored and alerted on; they just never become part of 'normal'.",
        f"On the sample, {ex['guarded']:,} of {ex['twin_rows']:,} days were guarded. This links to the Red/Blue loop in the "
        "proposal (§6): the Red agent can test how slowly an attack must grow to slip under the guard.",
    ])

    s.append(P("3.6 AI model 1: Isolation Forest", h2))
    s.append(P("<b>Idea.</b> Unusual points are <i>easy to isolate</i>. Imagine playing '20 questions' with random "
               "yes/no splits like 'is file-copy distance above 4.2?'. A normal day sits in a crowd of similar days and "
               "needs many splits before it is alone; an odd day (far out on several features) gets separated after only "
               "a few. The Isolation Forest builds many random trees and measures the average number of splits (path "
               "length) needed to isolate each day. <b>Short path = anomalous.</b>"))
    s += bullets([
        "Input: the 46 distances of each user-day (missing values set to 0 = 'normal').",
        "Settings (models.py): 300 trees, each built on a random sample of up to 4,096 training days, fixed seed 42.",
        "Trained on <b>train-period days only</b>, with no labels (unsupervised): it never learns who the insiders are.",
        "Output: <font face='Mono'>if_raw = −score_samples(X)</font>, higher = more unusual; then turned into a "
        "percentile (3.8).",
        "Strengths: fast, handles many features, good at days that are extreme on one or two features. "
        "Weakness: weaker at spotting an unusual <i>combination</i> of individually mild values.",
    ])

    s.append(P("3.7 AI model 2: Autoencoder", h2))
    s.append(P("<b>Idea.</b> An autoencoder is a neural network trained to <i>copy its input to its output</i> through a "
               "narrow middle layer (the bottleneck). Because it cannot store everything, it has to learn the typical "
               "patterns of normal days: e.g. 'more emails usually come with more recipients', 'USB connects come with "
               "file copies'. When a day follows those patterns it is rebuilt well; when it breaks them, the "
               "<b>reconstruction error</b> is high. <b>High error = anomalous.</b>"))
    s.append(codeblock("46 distances  ->  32 neurons  ->  8 (bottleneck)  ->  32 neurons  ->  46 rebuilt distances\n"
                       "error = mean over the 46 inputs of (rebuilt - original)^2     (after standardising each input)"))
    s += bullets([
        "Implemented with scikit-learn's MLPRegressor trained with input = target; ReLU activation, Adam optimiser "
        "(learning rate 0.001), small L2 penalty (alpha 1e-4), up to 200 epochs with early stopping after 8 epochs "
        "without improvement on a held-out 10%.",
        "Each input is standardised (mean 0, SD 1 on train days) first, so a feature with large numbers doesn't "
        "dominate the error.",
        f"Trained on up to {C.AE_MAX_TRAIN_ROWS:,} random train-period days (r4.2 has 164,678; the cap keeps training "
        f"to minutes). On r4.2 it stopped after {ex['r42_split']['ae_iterations']} epochs.",
        "Strength: catches odd <i>combinations</i> the forest misses. The report card also shows which features "
        "made up most of the error ('Share of AE error'), which acts as an explanation for this model.",
    ])

    s.append(P("3.8 From two model outputs to one twin_score", h2))
    s.append(P("The two models produce numbers on different scales (path lengths vs squared errors), so they can't be "
               "averaged directly. Each is first converted to a <b>percentile against training days</b>:"))
    s.append(codeblock("if_pct     = share of train days whose IF score  <= today's IF score\n"
                       "ae_pct     = share of train days whose AE error  <= today's AE error\n"
                       "twin_score = percentile of (if_pct + ae_pct) / 2 against the same average on train days"))
    s.append(P("So <font face='Mono'>twin_score = 0.99</font> reads as 'more unusual than 99% of normal training "
               f"days'. Risk levels: <b>HIGH</b> if ≥ {C.HIGH_RISK_PERCENTILE}, <b>MEDIUM</b> if ≥ "
               f"{C.MEDIUM_RISK_PERCENTILE}, else LOW. The equal 50/50 weighting was fixed in advance, not tuned."))

    s.append(P("3.9 Time split (train / test)", h2))
    s.append(P("After warm-up, the dates are cut in half by time: the first 50% of dates are <b>train</b>, the rest "
               f"<b>test</b> (r4.2: train up to {ex['r42_split']['train_end']}, {ex['r42_split']['train_rows']:,} train "
               f"and {ex['r42_split']['test_rows']:,} test user-days). It is never a random split: a random split would "
               "let the models see the future (e.g. a Friday's pattern while judging the Thursday before), which looks "
               "good on paper and fails in real use. All reported numbers are on the test period."))

    s.append(P("3.10 Alert budget and evaluation metrics", h2))
    s.append(P(f"A real security team can only review so many cases a day. The <b>alert budget</b> is the top "
               f"{C.ALERT_BUDGET:.0%} of test user-days by score (r4.2: 1,508 days). Metrics:"))
    s.append(table([
        ["Metric", "Question it answers"],
        ["Insiders caught", "Of the insiders active in the test period, how many had at least one malicious day in the alert queue? "
         "The most practical number: one good alert is enough to open an investigation."],
        ["Average precision (AP)", "Area under the precision-recall curve. Because malicious days are rare (558 of 150,774 on r4.2), "
         "this is the most honest single number; a random ranking scores about 0.004."],
        ["ROC-AUC", "Chance that a random malicious day scores above a random normal day. Looks high for every method when "
         "positives are rare, so read it together with AP."],
        ["Precision / recall @ budget", "Of the alerts, how many were malicious? Of the malicious days, how many were alerted?"],
        ["False-positive rate", "Share of normal days that got an alert (≈ 1% by design)."],
        ["Days to detect", "From an insider's first malicious day to their first alerted day."],
    ], [42 * mm, 128 * mm], bold_first_col=True))

    s.append(P("3.11 Baselines (what the twin is compared with)", h2))
    s += bullets([
        "<b>Rule-based:</b> counts how many classic red-flag rules fire on a day: after-hours logon, USB / file copies / "
        "job sites / external recipients above the company-wide 99th percentile, any leak-site or hacking-site visit "
        "(fintech adds restricted access without ticket, big exports, many clones, many fast approvals). This is "
        "roughly what a traditional DLP/SIEM rule set does.",
        "<b>Global Isolation Forest (no twin):</b> the same algorithm on the raw 23 values, with no per-person normal. "
        "The gap between this and the twin measures what the <i>personal</i> baseline adds.",
        "<b>Single models:</b> Twin + Isolation Forest only and Twin + Autoencoder only, to see what each model "
        "contributes to the combined score.",
    ])

    s.append(P("3.12 Explanations", h2))
    s.append(P("An alert an analyst can't understand is not useful. For each alert, <font face='Mono'>explain.py</font> "
               "lists up to 3 features at least 3 spreads from normal (own or peer), strongest first, as a sentence: "
               "<i>\"Files copied to removable media: 27 today vs a usual 0 for this user (20.0 spreads above their "
               "normal), and 20.0 spreads above ProductionLineWorker peers.\"</i> For count features only increases are "
               "reported; for hours both directions. When no single feature reaches 3 spreads, the alert is an 'unusual "
               "combination' found by the models (7 of 114 alerts on the sample)."))

    s.append(P("3.13 Temporal detectors (memory across days)", h2))
    s.append(P("The twin judges each day on its own. A slow thief who is only <i>a bit</i> odd every day for weeks "
               "never makes the top 1%. The temporal detectors read the daily twin_scores and add memory. They never "
               "change the twin's scores, and they only use today and earlier days."))
    s += bullets([
        f"<b>Rolling mean (baseline):</b> mean twin_score over the last {C.TEMPORAL_WINDOW} active days. Failed on r4.2 "
        "because it rewards people who are <i>always</i> a bit odd.",
        f"<b>A, unusual-day count:</b> how many of the last {C.UNUSUAL_COUNT_WINDOW} active days had a twin_score above the "
        f"user's own train-period {C.UNUSUAL_DAY_QUANTILE:.0%} percentile. Every user is 'unusual' about 10% of the time "
        "by construction, so chronically erratic users don't dominate, while a sudden run of odd days stands out.",
        f"<b>B, CUSUM:</b> standardise the score per user (z = (score − user mean) / user SD), then "
        f"S<sub>t</sub> = max(0, S<sub>t−1</sub> + z<sub>t</sub> − {C.CUSUM_K}). Small but steady excesses add up; "
        "normal days drain it back to 0. A classic quality-control method for spotting a shift.",
        "<b>Twin + temporal:</b> max(twin_score, CUSUM percentile): alert on one loud day or a slow build-up.",
    ])

    s.append(P("3.14 Combining the twin with method A", h2))
    s.append(P("Twin and method A catch different insiders (loud one-day thefts vs slow theft), so the 1% queue is "
               "shared. Two candidate rules were fixed in advance:"))
    s += bullets([
        "<b>split:</b> half the queue from the twin's ranking, half from method A's, alternating and skipping duplicates.",
        f"<b>dedup:</b> rank by the higher of the two scores; a user already alerted in their previous "
        f"{C.COMBO_DEDUP_WINDOW} active days doesn't take a new slot.",
        f"The choice used <b>train-period insiders only</b>: split caught {ex['r42_combo']['candidates']['split']['insiders_caught']}"
        f"/{ex['r42_combo']['candidates']['split']['insiders']} vs dedup "
        f"{ex['r42_combo']['candidates']['dedup']['insiders_caught']}/{ex['r42_combo']['candidates']['dedup']['insiders']}, "
        "so 'split' was chosen and then run once on test.",
    ])

    s.append(P("3.15 Validation discipline", h2))
    s.append(P("Every number that could be 'tuned' (window lengths, thresholds, weights) was fixed before the test "
               "results were seen, and is listed as such in config.py. New ideas are tried with "
               "<font face='Mono'>validate.py</font> on the train period only. Two ideas were tried and rejected this way: "
               "'first-time' features (first-ever USB, new PC, new leak site) and leaving guarded days out of method A's "
               "threshold. This matters because tuning on the test period would make the reported results look better "
               "than they would be in real use."))

    s.append(P("3.16 The daily report card", h2))
    s.append(P("The report card (<font face='Mono'>report_card.py</font>, added in this round) puts everything above in one place "
               "for each person-day. Nothing new is learned; it collects what baseline.py and models.py produced, so it "
               "always agrees with the alerts. For each of the 23 features (37 for fintech) it shows: today's value, "
               "own normal, peers' normal, distance from each, and the feature's share of the Autoencoder's error. "
               "Above the table: twin_score, Isolation Forest and Autoencoder percentiles, risk level, number of "
               "unusual features, and whether the day was guarded. To produce the peers' normal column, "
               "<font face='Mono'>baseline.py</font> now also saves <font face='Mono'>__peer_base</font> columns."))
    s.append(codeblock("python report_card.py --out-dir outputs/sample_r42                              # top 20 test days -> HTML\n"
                       f"python report_card.py --out-dir outputs/sample_r42 --user {EX_USER}              # last 7 days, printed\n"
                       f"python report_card.py --out-dir outputs/sample_r42 --user {EX_USER} --day {EX_DAY}"))
    s.append(PageBreak())

    # ---------- 4 examples
    s.append(P("4. Example outputs, step by step", h1))
    s.append(P(f"This section follows one planted insider in the sample data, <b>{EX_USER}</b> "
               f"({ex['profile']['role']}), on <b>{EX_DAY}</b>, through every output file. It is the highest-scoring "
               "alert in the sample's test period."))

    fr = ex["feat_row"]
    s.append(P("Step 1 · features.csv.gz (one row, first 12 of 23 features)", h3))
    cols = ["logon_count", "first_activity_hour", "last_activity_hour", "after_hours_logons", "usb_connects",
            "after_hours_usb", "file_copies", "archive_files", "emails_sent", "external_recipients",
            "cloud_upload_visits", "after_hours_web"]
    s.append(codeblock(f"user={fr.user}  day={fr.day:%Y-%m-%d}  role={fr.role}  is_weekend={fr.is_weekend}\n" +
                       "\n".join("".join(f"{c}={fr[c]:g}".ljust(31) for c in cols[i:i + 4]) for i in range(0, 12, 4))))

    s.append(P("Step 3 · twin.csv.gz (the columns for one feature, file_copies)", h3))
    tw = ex["user_twin"]
    tr = tw[tw.day == EX_DAY].iloc[0]
    s.append(codeblock("file_copies  __base  __spread  __self_dev  __peer_base  __peer_dev  warmup  guarded\n" +
                       f"{tr.file_copies:>11g}  {tr.file_copies__base:>6g}  {tr.file_copies__spread:>8g}  "
                       f"{tr.file_copies__self_dev:>10g}  {tr.file_copies__peer_base:>11g}  {tr.file_copies__peer_dev:>10g}  "
                       f"{str(tr.warmup):>6}  {str(tr.guarded):>7}"))
    s.append(P("twin_profiles.json (this user's current twin, abridged)", h3))
    prof = ex["profile"]
    pshort = {k: prof[k] for k in ["user", "role", "primary_pc", "active_days", "baseline_as_of", "typical_hours",
                                   "guarded_days"]}
    pshort["baseline"] = {k: prof["baseline"][k] for k in ["logon_count", "usb_connects", "file_copies", "emails_sent",
                                                           "web_visits"]}
    s.append(codeblock(json.dumps(pshort, indent=1)))

    sr = ex["scores_row"]
    s.append(P("Step 4 · scores.csv.gz (one row)", h3))
    s.append(codeblock("user,day,role,split,twin_score,if_pct,ae_pct,if_raw,ae_raw,rule_score,global_if_score\n" +
                       f"{sr.user},{sr.day:%Y-%m-%d},{sr.role},{sr.split},{sr.twin_score:.6f},{sr.if_pct:.6f},"
                       f"{sr.ae_pct:.6f},{sr.if_raw:.6f},{sr.ae_raw:.6f},{sr.rule_score:g},{sr.global_if_score:.6f}"))
    s.append(P("Both models independently put this day above 99.99% of training days. The rule-based baseline fired "
               f"{sr.rule_score:g} of its rules.", small))

    s.append(P("Step 5a · alerts.jsonl (this alert)", h3))
    a = dict(ex["sample_alert"])
    a["reasons"] = [{k: r[k] for k in ("feature", "value", "baseline", "self_deviation", "peer_deviation", "text")}
                    for r in a["reasons"]]
    txt = json.dumps(a, indent=1)
    s.append(codeblock("\n".join("\n".join(textwrap.wrap(line, 118, subsequent_indent="     ")) or line
                                for line in txt.splitlines())))

    s.append(P("Step 5c · the daily report card", h3))
    s.append(P(f"<b>{EX_USER} · {EX_DAY} · {card.role}</b> · risk <b>{card.risk_level}</b> · twin_score "
               f"{card.twin_score:.4f} · Isolation Forest {card.isolation_forest_pct:.4f} · Autoencoder "
               f"{card.autoencoder_pct:.4f} · {int(card.unusual_features)} unusual feature(s)"
               f"{' · kept out of baseline (guarded)' if card.guarded else ''}"))
    shares = card_ae_shares(ex)
    rows = [["Feature", "Today", "Own normal", "Peers' normal", "Dist. own", "Dist. peers", "AE error share"]]
    hl = []
    from explain import fmt_value
    for i, f in enumerate(C.FEATURE_NAMES):
        ds, dp = round(card[f + "__distance_self"], 1) + 0.0, round(card[f + "__distance_peers"], 1) + 0.0   # no "-0.0"
        strong = max(abs(ds), abs(dp)) if C.FEATURES[f][2] == "hour" else max(ds, dp)
        if strong >= C.REASON_MIN_DEVIATION:
            hl.append(i + 1)
        rows.append([C.FEATURES[f][1], fmt_value(f, card[f + "__today"]), fmt_value(f, card[f + "__normal_self"]),
                     fmt_value(f, card[f + "__normal_peers"]), f"{ds:+.1f}", f"{dp:+.1f}", f"{shares[i]:.0%}"])
    s.append(table(rows, [52 * mm, 18 * mm, 21 * mm, 23 * mm, 17 * mm, 19 * mm, 20 * mm], hl_rows=hl))
    s.append(caption("Highlighted rows are 3+ spreads from normal. Reading it: the person stayed until 23:21 (normally "
                     "~18:00), connected a USB device after hours, copied 7 files including 4 archives (normally none), and "
                     "visited cloud/leak sites. The Autoencoder's error came mostly from the file-copy and archive features."))
    s.append(card_figure(ex))
    s.append(timeline_figure(ex))
    s.append(caption("Each dot of the line is one report card's twin_score. Red dots are the malicious days from the "
                     "answer key. The dashed line is the MEDIUM-risk threshold (0.99)."))
    s.append(PageBreak())

    # ---------- 5 results
    s.append(P("5. Results", h1))
    s.append(P("5.1 CERT r4.2, test period, top 1% budget", h2))
    m = ex["r42_metrics"]
    rows = [["Method", "ROC-AUC", "Avg precision", "Precision@1%", "Recall@1%", "Insiders caught"]]
    for name in m.index:
        r = m.loc[name]
        rows.append([name, f3(r.roc_auc), f3(r.average_precision), f3(r.precision_at_budget), f3(r.recall_at_budget),
                     f"{int(r.insiders_caught)} / {int(r.insiders_in_test)}"])
    rows.append(["Twin + temporal A, split budget (chosen on train)", f3(combo_r42.roc_auc), f3(combo_r42.average_precision),
                 "-", f3(combo_r42.recall_at_budget), f"{int(combo_r42.insiders_caught)} / {int(combo_r42.insiders_in_test)}"])
    s.append(table(rows, [64 * mm, 18 * mm, 22 * mm, 23 * mm, 19 * mm, 24 * mm], bold_rows=(1, len(rows) - 1)))
    s.append(results_figure(ex))

    s.append(P("5.2 By CERT scenario (insiders caught at 1%)", h2))
    meth = [("Twin (IF + AE)", "ECHOWATCH Digital Twin (IF + AE)"), ("Temporal A", "Temporal A: unusual-day count (14 days)"),
            ("Twin + A split", "Twin + A: split budget (0.5% + 0.5%) [chosen on train]"), ("Rule-based", "Baseline: rule-based")]
    desc = {"1": "S1: after-hours logons, USB, leak-site upload (short)", "2": "S2: job hunting, then slow USB theft over weeks",
            "3": "S3: admin installs keylogger, logs in as boss, mass email"}
    rows = [["Scenario"] + [n for n, _ in meth]]
    for sc in ["1", "2", "3"]:
        sub = r42[r42.scenario == sc].set_index("method")
        rows.append([desc[sc]] + [f"{int(sub.loc[x].insiders_caught)} / {int(sub.loc[x].insiders_in_test)}" for _, x in meth])
    s.append(table(rows, [70 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm]))
    s.append(P("The twin is strong on loud, short attacks (S1, S3) and weak on the slow S2 theft. Method A is the "
               "opposite, which is why sharing the queue between them works best overall.", small))

    s.append(P("5.3 SandboxPay fintech, test period", h2))
    fm = ex["fin_metrics"]
    rows = [["Method", "ROC-AUC", "Avg precision", "Recall@1%", "Insiders caught"]]
    for name in fm.index:
        r = fm.loc[name]
        rows.append([name, f3(r.roc_auc), f3(r.average_precision), f3(r.recall_at_budget), f"{int(r.insiders_caught)} / 12"])
    fc = finall.loc["Twin + A: split budget (0.5% + 0.5%) [chosen on train]"]
    rows.append(["Twin + temporal A, split budget", f3(fc.roc_auc), f3(fc.average_precision), f3(fc.recall_at_budget),
                 f"{int(fc.insiders_caught)} / 12"])
    s.append(table(rows, [72 * mm, 22 * mm, 26 * mm, 24 * mm, 26 * mm], bold_rows=(1,)))
    rows = [["Scenario", "Twin", "Temporal A", "Twin + A split"]]
    for sc in (1, 2, 3, 4, 5, 6):
        sub = fin[fin.scenario == str(sc)].set_index("method")
        name = {1: "F-T1 code theft", 2: "F-T2 data harvesting", 3: "F-T3 DB exfiltration", 4: "F-C1 maker-checker",
                5: "F-C2 code + data", 6: "F-C3 group resignation"}[sc]
        rows.append([name] + [f"{int(sub.loc[x].insiders_caught)} / {int(sub.loc[x].insiders_in_test)}" for _, x in meth[:3]])
    s.append(Spacer(1, 4 * mm))
    s.append(KeepTogether([P("By fintech scenario (insiders caught at 1%)", h3),
                           table(rows, [70 * mm, 33 * mm, 33 * mm, 34 * mm])]))

    s.append(P("5.4 Who the twin misses (r4.2)", h2))
    mi = ex["r42_missed"]
    s.append(P(f"{len(mi)} test insiders have no malicious day in the twin's top 1%. Examples:"))
    rows = [["User", "Scen.", "Malicious test days", "Best rank", "Top deviations on their best day"]]
    for _, r in mi.head(6).iterrows():
        rows.append([r.user, r.scenario, r.malicious_test_days, f"{r.best_rank:,}", escape(r.top_deviations)])
    s.append(table(rows, [20 * mm, 12 * mm, 28 * mm, 18 * mm, 92 * mm]))
    s.append(P("Two patterns: S1 insiders with only 1-2 mild days (a single leak-site visit is only 1-3 spreads), and S2 "
               "insiders whose daily theft is just below the top-1% line (rank 1,900-4,600 of 150,774) but repeated for "
               "weeks: exactly the case for temporal detection.", small))
    s.append(PageBreak())

    # ---------- 6 more work
    s.append(P("6. What might need more work", h1))
    s.append(P("Ordered roughly by impact. Each item says why it matters and a concrete next step. Anything that changes "
               "results should be tried with validate.py on the train period first (section 3.15)."))
    twin_r42_m = ex["r42_metrics"].loc["ECHOWATCH Digital Twin (IF + AE)"]
    work = [
        ("Precision is low on r4.2",
         f"At the 1% budget the twin's precision is {f3(twin_r42_m.precision_at_budget)}: about 1 in 27 alerts is a "
         f"malicious day (average precision {f3(twin_r42.average_precision)}). "
         "For a real team that is a lot of noise.",
         "Use the per-day reasons to group alerts by person (one case per person per week rather than one per day); "
         "feed alerts to Risk Fusion together with policy checks, so 'unusual and against policy' ranks above 'just unusual'."),
        ("Slow insiders (CERT S2) are mostly missed by the twin alone",
         "S2 thieves stay under the 1% line every single day: the twin alone catches 5 of 21. Method A alone catches 17 and "
         "the chosen split 16, so 4-5 are still missed, mostly insiders whose theft largely happened before the split date.",
         "Try a sequence model (e.g. LSTM or a 1-D CNN) on the last 14-30 days of 46-number distance vectors; test window "
         "lengths on train only. Also check how sensitive the result is to the 50/50 queue split."),
        ("Peers = job title only",
         "LDAP roles are coarse (all 'Salesman' are one group) and some roles are tiny. A small role gives an unstable peer normal.",
         "Add department/team or a behaviour-based peer group (cluster users on their twin profiles); fall back to "
         "the company normal when a role has fewer than N members."),
        ("Weekdays and weekends share one normal",
         "A Saturday is compared with a 40-day median of mostly weekdays, which inflates distances on weekends for people "
         "who sometimes work them.",
         "Keep separate baselines for workdays and weekends, or add is_weekend as a model input to the twin models (the "
         "global baseline already has it)."),
        ("Feature floors and thresholds are hand-picked",
         "Floors (1, 2, 5, 0.5), guard 8, clip 20 and the 3-spread reason threshold were fixed by judgement. They were not "
         "tuned on test, which is good, but they were not checked either.",
         "Run a small sensitivity study on train: vary each by ±50% and report how insiders caught changes."),
        ("The two models are averaged 50/50 and never retrained",
         "Fixed equal weights. The Autoencoder alone has higher average precision than the combination on the fintech data "
         "(0.085 vs 0.060) and the sample, though not on r4.2 (0.029 vs 0.032), so the best weight depends on the data. "
         "Models are fitted once on the train half; in real use behaviour drifts.",
         "Choose the weight on train-period validation; add scheduled retraining (e.g. monthly, on the last N guarded days)."),
        ("Isolation Forest has no per-feature explanation",
         "The report card shows the Autoencoder's error share per feature, but not why the forest scored a day high.",
         "Add SHAP values (TreeExplainer supports Isolation Forest) or a simple 'which splits isolated it' count."),
        ("Autoencoder is a basic scikit-learn MLP",
         "Limited control (no dropout, no custom loss, CPU only). Fine for now but not easily extended.",
         "Port to PyTorch behind the same fit_autoencoder / ae_errors functions; try a variational or denoising AE."),
        ("Report card: existing results folders are out of date",
         "outputs/r4.2 and outputs/fintech were built before baseline.py saved peer normals, so their cards would show "
         "blank 'peers' columns. The full r4.2 card file will also be large (~315,000 rows × 126 columns).",
         "Re-run the pipeline for r4.2 and fintech. If size is a problem, write only test-period cards or switch to Parquet."),
        ("New joiners are invisible for their first 15 days",
         "Warm-up days have no report card and no score, yet the first weeks can matter (and the last weeks before leaving).",
         "Score warm-up days against the peer baseline only, flagged as 'peer-only'."),
        ("Only synthetic data",
         "Both datasets are generated; real behaviour is messier (holidays, shared accounts, role changes).",
         "Report results as synthetic (proposal §9); if any real logs become available, run the pipeline unchanged and "
         "compare. Add a test where a user changes role mid-period."),
        ("Remaining ECHOWATCH components",
         "The twin is one part of the proposal.",
         "Collusion Graph (§4.3, uses transactions + email), AI Leakage Sentinel (§4.4, ai_prompts.csv is ready), Red agent "
         "(§6, make attacks quieter and measure the drop), Risk Fusion / Response (§5, consume alerts.jsonl)."),
        ("Code health",
         "There are no automated tests; correctness is checked by re-running and comparing metrics.",
         "Add a few pytest checks: no future leakage in baselines (delete future rows → same past scores), report card "
         "matches alerts, pipeline runs on the sample in under a minute."),
    ]
    for title, why, nxt in work:
        s.append(KeepTogether([P(title, h3), P(f"<b>Why:</b> {why}", body), P(f"<b>Next step:</b> {nxt}", body)]))
    s.append(PageBreak())

    # ---------- 7 glossary
    s.append(P("7. Glossary", h1))
    s.append(table([
        ["Term", "Meaning"],
        ["User-day", "One person on one day they were active. The unit that gets a report card and a score."],
        ["Feature", "One of the 23 daily numbers (37 for fintech)."],
        ["Baseline / own normal", "Median of the person's last 40 active days, past only."],
        ["Spread", "Interquartile range of the same days (75th − 25th percentile), never below the feature's floor."],
        ["Deviation / distance", "(today − normal) / spread, in spreads; clipped at ±20."],
        ["Peer baseline", "The same, computed over everyone in the same role."],
        ["Warm-up", "First 15 active days of a user: not scored yet."],
        ["Guarded day", "A day more than 8 spreads from normal; kept out of future baselines."],
        ["Isolation Forest", "Random trees; days that are isolated in few splits are anomalous."],
        ["Autoencoder", "Neural network that rebuilds its input through a bottleneck; poorly rebuilt days are anomalous."],
        ["Percentile vs train", "Share of training days with a lower or equal score."],
        ["twin_score", "Percentile of the average of the two model percentiles; 0.99 = more unusual than 99% of normal days."],
        ["Alert budget", "The share of days an analyst can review (1%)."],
        ["Average precision", "Area under precision-recall; the honest metric for rare events."],
        ["CUSUM", "Cumulative sum detector for small, steady shifts."],
        ["Unusual-day count", "How many of the last 14 days were above the user's own 90th percentile."],
        ["Train / test", "First and second half of the timeline; models learn on train, results reported on test."],
    ], [40 * mm, 130 * mm], bold_first_col=True))
    return s


def card_ae_shares(ex):
    import joblib
    from report_card import ae_shares
    bundle = joblib.load(SAMPLE / "models" / "twin_autoencoder.joblib")
    return ae_shares(bundle, ex["card"].to_frame().T.infer_objects())[0]


def main():
    ex = load_examples()
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm,
                            bottomMargin=17 * mm, title="ECHOWATCH Digital Twin - detailed technical report",
                            author="ECHOWATCH team")
    doc.build(build(ex), onFirstPage=on_page, onLaterPages=on_page)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
