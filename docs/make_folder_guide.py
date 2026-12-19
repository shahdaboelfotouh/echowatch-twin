"""Build docs/ECHOWATCH_folder_guide.pdf: what is in every folder, what is done, what is next (team guide).

Usage:  python docs/make_folder_guide.py docs/ECHOWATCH_folder_guide.pdf
Needs Windows' Segoe UI fonts (C:/Windows/Fonts).
"""
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(sys.argv[1])

FONT_DIR = Path("C:/Windows/Fonts")
for name, file in [("UI", "segoeui.ttf"), ("UI-Bold", "segoeuib.ttf"), ("UI-Italic", "segoeuii.ttf"),
                   ("UI-Semi", "seguisb.ttf"), ("Mono", "consola.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
registerFontFamily("UI", normal="UI", bold="UI-Bold", italic="UI-Italic", boldItalic="UI-Bold")

INK = colors.HexColor("#14171c")
MUTED = colors.HexColor("#5a5f69")
RULE = colors.HexColor("#d9dce1")
ACCENT = colors.HexColor("#1f5fae")
SOFT = colors.HexColor("#eef3fa")
DONE = colors.HexColor("#1e7a46")
DONE_BG = colors.HexColor("#e8f5ee")
NEXT = colors.HexColor("#b25e00")
NEXT_BG = colors.HexColor("#fdf1e3")
AI_C = colors.HexColor("#6b3fb5")
CY_C = colors.HexColor("#0f7a86")

body = ParagraphStyle("body", fontName="UI", fontSize=9.8, leading=13.8, textColor=INK, spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11.4, textColor=MUTED, spaceAfter=4)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=2, spaceAfter=2.5)
h1 = ParagraphStyle("h1", fontName="UI-Bold", fontSize=15, leading=19, textColor=INK, spaceBefore=4, spaceAfter=7)
h2 = ParagraphStyle("h2", fontName="UI-Semi", fontSize=11.5, leading=15, textColor=ACCENT, spaceBefore=9,
                    spaceAfter=4)
cell = ParagraphStyle("cell", fontName="UI", fontSize=8.5, leading=11, textColor=INK)
cellb = ParagraphStyle("cellb", parent=cell, fontName="UI-Bold")
mono = ParagraphStyle("mono", parent=cell, fontName="Mono", fontSize=8.2, textColor=INK)
head = ParagraphStyle("head", parent=cell, fontName="UI-Semi", textColor=colors.white)
tag_style = ParagraphStyle("tag", parent=cell, fontName="UI-Semi", fontSize=7.8, leading=10)


def P(t, s=body):
    return Paragraph(t, s)


def bullets(items):
    return [Paragraph(t, bullet, bulletText="•") for t in items]


def tag(kind):
    """Coloured label for a table cell: done / next / data / ref / gen."""
    text, fg = {"done": ("DONE", DONE), "next": ("NEXT", NEXT), "ref": ("REFERENCE", MUTED),
                "gen": ("GENERATED", MUTED), "old": ("ORIGINAL", MUTED), "ai": ("AI", AI_C),
                "cyber": ("CYBER", CY_C), "both": ("AI + CYBER", ACCENT)}[kind]
    return Paragraph(f'<font color="{fg.hexval()}">{text}</font>', tag_style)


def table(rows, widths, first_mono=False, header=True):
    data = []
    for i, r in enumerate(rows):
        if header and i == 0:
            data.append([Paragraph(str(c), head) for c in r])
            continue
        out = []
        for j, c in enumerate(r):
            if isinstance(c, Paragraph):
                out.append(c)
            else:
                out.append(Paragraph(str(c), mono if (first_mono and j == 0) else cell))
        data.append(out)
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), ACCENT))
    t.setStyle(TableStyle(style))
    return t


def panel(title, items, fg, bg, width=83 * mm):
    flow = [Paragraph(f'<font color="{fg.hexval()}">{title}</font>',
                      ParagraphStyle("pt", parent=body, fontName="UI-Bold", fontSize=10.5, spaceAfter=4))]
    flow += [Paragraph(t, ParagraphStyle("pb", parent=bullet, fontSize=8.9, leading=12.2), bulletText="•")
             for t in items]
    t = Table([[flow]], colWidths=[width])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEABOVE", (0, 0), (-1, 0), 2.5, fg),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def two(left, right):
    t = Table([[left, right]], colWidths=[85 * mm, 85 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def on_page(c, doc):
    c.saveState()
    c.setFont("UI", 7.8)
    c.setFillColor(MUTED)
    c.drawString(20 * mm, 287 * mm, "ECHOWATCH  ·  Team guide to the project folders")
    c.drawRightString(190 * mm, 287 * mm, "17 November 2026")
    c.setStrokeColor(RULE)
    c.setLineWidth(0.4)
    c.line(20 * mm, 285 * mm, 190 * mm, 285 * mm)
    c.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")
    c.restoreState()


story = []

# ------------------------------------------------------------------ page 1: overview
story += [
    P("ECHOWATCH", ParagraphStyle("t", fontName="UI-Bold", fontSize=26, leading=31, textColor=INK)),
    P("Team guide: what is in every folder, what is done, what is next",
      ParagraphStyle("st", fontName="UI", fontSize=13.5, leading=18, textColor=MUTED, spaceAfter=10)),
    P("Everything lives in <b>OneDrive\\echowatch_fintech\\</b>. Use the <b>echowatch</b> folder for all new "
      "work: it combines the two older code folders, runs both datasets and reproduces their results exactly. "
      "The older folders are kept unchanged for reference."),
    Spacer(1, 3),
    table([["Folder or file", "What it is", ""],
           ["echowatch\\", "<b>The project. Work here.</b> One codebase for the CERT r4.2 benchmark and the "
                           "simulated fintech company, plus results and documents.", tag("done")],
           ["echowatch_twin\\", "Older code folder, CERT r4.2 only. Linked to the GitHub repo "
                                "22-101045/-echowatch_twin.", tag("old")],
           ["echowatch_fintech\\", "Older code folder, simulated fintech company only. Not under git.",
            tag("old")],
           ["ECHOWATCH_Graduation_Project_Proposal__.pdf", "Current proposal: the 4 components, response engine, "
                                                           "investigator, evaluation plan, timeline.", tag("ref")],
           ["ECHOWATCH – Organization Options …pdf", "Fintech vs cybersecurity company comparison (by Jana). The "
                                                     "fintech column is the blueprint for the simulator.",
            tag("ref")]],
          [62 * mm, 86 * mm, 22 * mm], first_mono=True),
    Spacer(1, 10),
    P("Where we are", h1),
    two(panel("Done", [
        "<b>4.1 Digital Twin:</b> learns each employee's normal day and scores how far each new day drifts.",
        "<b>4.2 Temporal Detection:</b> catches slow attacks that build up over weeks.",
        "<b>Baselines:</b> rule-based and \"no twin\" models to compare against.",
        "<b>Simulated fintech company</b> (SandboxPay): 300 staff, 6 insider scenarios, harmless look-alike "
        "events, AI-prompt log.",
        "<b>Evaluated on 2 datasets:</b> CERT r4.2 catches 37 / 48 test insiders; SandboxPay 10 / 12.",
        "<b>Progress report PDF</b> for the supervisor / committee.",
    ], DONE, DONE_BG),
        panel("Next", [
            "<b>4.3 Collusion Graph:</b> catch insiders working together (our weakest case).",
            "<b>4.4 AI Leakage Sentinel:</b> spot sensitive data in prompts sent to AI tools.",
            "<b>5 Response Engine:</b> decide Allow / Log / Alert / Block from risk + policy.",
            "<b>6 Investigator Agent:</b> turn alerts into readable case files.",
            "<b>Dashboard</b> for the analyst.",
            "<b>Realism check:</b> compare simulated data with real reference datasets.",
        ], NEXT, NEXT_BG)),
    Spacer(1, 6),
    P("Both datasets are <b>synthetic</b>: CERT r4.2 is a public benchmark generated by Carnegie Mellon, SandboxPay "
      "is our own simulation. Neither contains real employees, so never present results as real-world "
      "observations.", small),
    PageBreak(),
]

# ------------------------------------------------------------------ page 2: the echowatch code
story += [
    P("Inside echowatch\\ (the project)", h1),
    P("Run everything from this folder. Every script takes <font name='Mono'>--dataset cert</font> (default) or "
      "<font name='Mono'>--dataset fintech</font>. The full pipeline is one command:"),
    table([["Command", "What it does"],
           ["python run_pipeline.py", "CERT-format sample (about 30 s): quick check that everything works"],
           ["python run_pipeline.py --dataset fintech", "Simulated fintech company (about 2.5 min)"],
           ["python run_pipeline.py --data-dir data/r4.2", "Real CERT r4.2 download (about 11 min; data not "
                                                          "included, see docs/README_cert_r42.md)"]],
          [75 * mm, 95 * mm], first_mono=True),
    P("Python code (top level of echowatch\\)", h2),
    P("The pipeline runs in steps; each step reads the previous step's output from the outputs folder.", small),
    table([["File", "What it does", "Area"],
           ["config.py", "<b>All settings in one place</b>, including the cert / fintech switch. Change numbers "
                         "here, not in the scripts.", tag("both")],
           ["generate_sample_data.py", "Step 0 (cert): makes a small fake company in CERT format with 7 planted "
                                       "insiders.", tag("cyber")],
           ["simulate_fintech.py", "Step 0 (fintech): simulates SandboxPay: staff, systems, data classes, "
                                   "maker-checker payments, AI prompts, 6 attack scenarios, look-alike events, answer "
                                   "key.", tag("cyber")],
           ["cert_io.py", "Helpers to read the big CSV log files in chunks.", tag("both")],
           ["build_features.py", "Step 1: turns raw logs into one row per employee per day (23 measurements for "
                                 "CERT, 37 for fintech: logons, USB, email, web, resources, payments ...).",
            tag("both")],
           ["labels.py", "Step 2: reads the answer key to mark which days were malicious. Used only to grade "
                         "results, never to train.", tag("both")],
           ["baseline.py", "Step 3: <b>the Digital Twin</b>. Each employee's normal (last 40 days) and how far "
                           "today differs, vs themselves and vs people in the same role.", tag("ai")],
           ["models.py", "Step 4: Isolation Forest + autoencoder score each day; also the rule-based and "
                         "\"no twin\" baselines.", tag("ai")],
           ["explain.py", "Step 5a: top alerts as JSON with plain-language reasons (input for the Response "
                          "Engine and Investigator later).", tag("both")],
           ["evaluate.py", "Step 5b: metrics (precision, recall, ...) and the report.html charts.", tag("ai")],
           ["temporal.py", "Temporal detectors: count of unusual days, CUSUM, rolling average.", tag("ai")],
           ["combine.py", "Picks how to share the alert queue between twin and temporal detector (on training "
                          "data only).", tag("ai")],
           ["scenario_report.py", "Results per attack scenario and the list of missed insiders.", tag("ai")],
           ["validate.py", "Safe experiments that only use the training period (never peeks at test).",
            tag("ai")],
           ["run_pipeline.py", "Runs steps 0–5 in one go.", tag("both")],
           ["requirements.txt", "Python packages to install (pandas, numpy, scikit-learn, matplotlib, joblib).",
            ""],
           [".gitignore", "Keeps the big data and model files out of git; keeps the small result files.", ""],
           ["README.md", "Short overview, how to run, headline results.", ""]],
          [42 * mm, 108 * mm, 20 * mm], first_mono=True),
    PageBreak(),
]

# ------------------------------------------------------------------ page 3: data, outputs, docs
story += [
    P("echowatch\\data\\ (input logs, not in git)", h2),
    P("Both folders are rebuilt automatically by run_pipeline.py if missing, so it is safe to delete them.", small),
    table([["Folder", "What is inside", ""],
           ["data\\sample_r42\\", "Small CERT-format fake company (120 users, Jan–Oct 2010): logon, device, file, "
                                  "email, http logs, monthly staff lists (LDAP\\) and the answer key (answers\\). "
                                  "About 120 MB.", tag("gen")],
           ["data\\fintech\\", "SandboxPay (about 340 MB). The same 5 CERT-style logs, plus:<br/>"
                               "• <b>access.csv</b>: who touched which system or data, its classification, ticket "
                               "number<br/>"
                               "• <b>transactions.csv</b>: refunds and transfers, who created, who approved, how "
                               "fast<br/>"
                               "• <b>ai_prompts.csv</b>: prompts sent to AI assistants, with text<br/>"
                               "• <b>resources.csv</b>: catalogue of systems, owners and classification<br/>"
                               "• <b>answers\\</b>: insiders.csv, scenarios.csv, <b>ai_leakage_labels.csv</b> "
                               "(which prompts are sensitive), <b>decoys.csv</b> (harmless look-alike events)",
            tag("gen")],
           ["data\\r4.2\\", "Not present. Put the real CERT r4.2 download here to re-run the benchmark.",
            tag("ref")]],
          [36 * mm, 114 * mm, 20 * mm], first_mono=True),
    P("echowatch\\outputs\\ (results)", h2),
    P("One folder per dataset. Open <b>report.html</b> in a browser for charts. Small result files (metrics, "
      "scenario tables, missed insiders) are kept in git; big intermediate files are not.", small),
    table([["Folder", "What is inside", ""],
           ["outputs\\r4.2\\", "<b>Main benchmark results</b> on real CERT r4.2: metrics_table.csv, "
                               "scenario_metrics.csv, missed_insiders.csv, combo_choice.json, alerts, trained "
                               "models.", tag("done")],
           ["outputs\\fintech\\", "<b>SandboxPay results</b>: the same set of files, plus report.html and the top 20 "
                                  "alerts.", tag("done")],
           ["outputs\\sample_r42\\", "Results on the small sample. Pipeline check only, not research results.",
            tag("gen")],
           ["outputs\\validation\\", "Experiments that were tried and rejected (first-time features, threshold "
                                     "change); validation_results.csv summarises them.", tag("done")]],
          [36 * mm, 114 * mm, 20 * mm], first_mono=True),
    P("What the main files in each results folder mean", h2),
    table([["File", "Meaning"],
           ["metrics_table.csv / metrics.json", "Headline scores for every method on the test period"],
           ["scenario_metrics.csv", "The same scores split by attack scenario"],
           ["missed_insiders.csv", "Insiders the twin did not catch, and which other method did"],
           ["combo_choice.json", "Which twin + temporal combination was chosen, and why (training data only)"],
           ["alerts.jsonl / alerts_top20.json", "Alerts with risk level and reasons (the hand-off to the Response "
                                                "Engine)"],
           ["features / twin / scores .csv.gz", "Big intermediate tables from steps 1, 3 and 4"],
           ["models\\*.joblib", "Trained models, so scoring can be repeated without retraining"],
           ["report.html", "Charts and tables to open in a browser"]],
          [58 * mm, 112 * mm], first_mono=True),
    P("echowatch\\docs\\ (documents)", h2),
    table([["File", "What it is"],
           ["ECHOWATCH_progress_report.pdf", "Formal progress report for the supervisor / committee"],
           ["ECHOWATCH_folder_guide.pdf", "This guide"],
           ["README_cert_r42.md", "Full write-up of the CERT r4.2 work: method, results, validation log"],
           ["README_fintech.md", "Full write-up of SandboxPay: company, scenarios, features, results, limits"],
           ["make_report.py, make_folder_guide.py", "Scripts that rebuild the two PDFs"]],
          [58 * mm, 112 * mm], first_mono=True),
    Spacer(1, 4),
    P("The older folders <b>echowatch_twin\\</b> and <b>echowatch_fintech\\</b> have the same layout (code at the "
      "top, data\\, outputs\\, README.md). echowatch_twin also has an <i>install.cmd</i> that is a Claude Code "
      "installer, not part of the project. The older READMEs cite section numbers from an earlier proposal "
      "draft (which had a Red/Blue loop); use the current proposal's numbering in new work.", small),
    PageBreak(),
]

# ------------------------------------------------------------------ page 4: AI vs cyber
story += [
    P("Done and next, by track", h1),
    P("The project has two halves. <b>AI</b> is the detection models and their evaluation. <b>Cyber</b> is the "
      "threat modelling, the simulated organisation, security policy and the response to threats. Most "
      "components need both."),
    P('<font color="%s">AI track</font>' % AI_C.hexval(), h2),
    two(panel("Done", [
        "<b>Digital Twin:</b> per-employee and per-role baselines (median and spread over 40 days), deviation "
        "scores, a guard so slow attackers can't \"teach\" it their behaviour.",
        "<b>Anomaly models:</b> Isolation Forest + autoencoder; twin score as a percentile.",
        "<b>Temporal detection:</b> unusual-day count (adopted), CUSUM, rolling mean (rejected).",
        "<b>Split alert budget:</b> half the alerts from the twin, half from the temporal detector. "
        "37 / 48 insiders on CERT vs 28 for the twin alone.",
        "<b>Fair evaluation:</b> time-based split, top-1% alert budget, choices made on training data only, "
        "stable over 50 random tie-breaks.",
        "<b>Explanations:</b> each alert lists the top reasons in plain language.",
    ], DONE, DONE_BG),
        panel("Next", [
            "<b>Collusion Graph (4.3):</b> graph of employee → resource → transaction and person → person "
            "links (NetworkX). Test on F-C1, F-C2, F-C3, which the twin misses most.",
            "<b>AI Leakage Sentinel (4.4):</b> detect national IDs, card numbers, IBANs, API keys and contract "
            "text in prompts. Labels ready: 789 sensitive out of about 65,000.",
            "<b>Investigator Agent (6):</b> LLM summaries of alerts into case files with timelines and "
            "evidence.",
            "<b>Optional:</b> sequence model (e.g. LSTM) instead of the simple count; check the 50/50 split "
            "on training data.",
        ], NEXT, NEXT_BG)),
    Spacer(1, 4),
    P('<font color="%s">Cyber track</font>' % CY_C.hexval(), h2),
    two(panel("Done", [
        "<b>Threat model:</b> 6 fintech insider scenarios (code theft, data harvesting, DB dump, maker-checker "
        "fraud, code + data, group resignation) from the Organization Options doc.",
        "<b>Simulated organisation:</b> 10 departments, roles, data classes (Public → Restricted), "
        "maker-checker approvals, change tickets, VPN vs office.",
        "<b>Honest false alarms:</b> harmless look-alikes (on-call nights, month-end close, audits, "
        "resignations without theft).",
        "<b>Rule baseline</b> incl. policy-style rules (Restricted access without a ticket, large exports).",
        "<b>Benchmark:</b> CERT r4.2 results for comparison with other work.",
        "<b>Alert format</b> (JSON with risk level HIGH / MEDIUM / LOW) ready for the response layer.",
    ], DONE, DONE_BG),
        panel("Next", [
            "<b>Response Engine (5):</b> policy rules + behavioural risk → Allow / Allow + Log / Allow + Alert "
            "/ Block + Alert. Example: Restricted export with no ticket = Block + Alert.",
            "<b>Controlled AI interface</b> for the Sentinel: intercept the prompt before it is sent and apply "
            "the policy.",
            "<b>Realism check:</b> compare simulated behaviour with reference data (TWOS, Enron, LANL, PaySim) "
            "as the Organization Options doc plans.",
            "<b>Analyst dashboard:</b> alerts, timelines, relationship graph, case files, responses taken.",
            "<b>Response accuracy test:</b> does the engine pick the right action for each situation (proposal "
            "§11)?",
        ], NEXT, NEXT_BG)),
    P("Good to know", h2),
        *bullets([
            "<b>Weakest case:</b> insiders working together. Each person looks only slightly odd alone, so the "
            "Collusion Graph is the most useful next step.",
            "<b>Most false alarms are allowed but unusual</b> (month-end exports, on-call nights). The Response "
            "Engine should Allow + Alert these, not block them.",
            "<b>Before changing any setting</b>, test it on the training period only (validate.py). Never tune on "
            "test results; the reports depend on that.",
        ]),
]

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm,
                        bottomMargin=17 * mm, title="ECHOWATCH team folder guide", author="ECHOWATCH team")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print("wrote", OUT)
