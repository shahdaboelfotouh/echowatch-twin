#!/usr/bin/env python3
"""
Simulated fintech company for testing the ECHOWATCH Digital Twin.

Built from the team's "Organization Options: Fintech vs Cybersecurity Company"
document (Fintech column). No public dataset has fintech EMPLOYEE activity with
labelled insiders, so - as that document says - the main data source is this
simulator.

Company: "SandboxPay" (fictional), a digital payments / wallet / lending company
in Cairo. 300 employees, 1 calendar year, Egyptian work week (Sun-Thu; Fri/Sat
weekend). Domain: sandboxpay.example (".example" is reserved, so it can never be
a real company).

Departments and roles (options doc section 2):
  Engineering (payments, wallet, lending, mobile teams), DevOps/Infrastructure,
  Operations (makers), Approvals/Supervision (checkers), Customer Support,
  Compliance & Risk, Finance, Legal, HR, Management.

Output, in data/fintech/ (CERT r4.2 layout so the existing pipeline reads it):
  logon.csv   device.csv   file.csv   email.csv   http.csv      (CERT columns)
      logon.csv has one extra column: channel = office | vpn
  access.csv        resource access: repos, prod DB, CRM, back-office, KYC ...
  transactions.csv  maker-checker: refunds/transfers created and approved
  ai_prompts.csv    prompts sent to an internal / external AI assistant
  resources.csv     resource catalogue: type, classification, owning team
  LDAP/YYYY-MM.csv  monthly staff list (role, department, team, supervisor)
  answers/          insider answer key in CERT format (used ONLY for evaluation)
      insiders.csv, scenarios.csv, r1-<scenario>/<case>.csv
      ai_leakage_labels.csv   ground truth for the AI Leakage Sentinel (4.4)
      decoys.csv              benign-but-unusual events (to study false alarms)

Insider scenarios (options doc sections 6 and 7) - one case in the training
half of the year and one or two in the test half, so combine.py can choose on
train insiders only:
  1  F-T1  Pre-resignation code theft      (backend developer)
  2  F-T2  Slow customer-data harvesting   (support agent)
  3  F-T3  Database exfiltration           (DBA)
  4  F-C1  Maker-checker fraud             (refund officer + supervisor)
  5  F-C2  Code + data combination         (developer + support agent)
  6  F-C3  Group resignation               (3 people from different teams)

Benign decoys (to measure false alarms honestly):
  DevOps on-call nights, month-end close in Finance, a support surge week,
  a one-off compliance audit export, team transfers, normal resignations
  (with job-site browsing but no theft), and new hires.

Usage:
    python simulate_fintech.py                  # -> data/fintech
    python simulate_fintech.py --out data/x --seed 3
"""
import argparse
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

FMT = "%m/%d/%Y %H:%M:%S"
DOMAIN = "sandboxpay.example"
START = date(2025, 1, 5)          # a Sunday
END = date(2025, 12, 31)
WEEKEND = (4, 5)                  # Friday, Saturday (Python weekday numbers)
DATASET = "1"                     # answers/insiders.csv "dataset" value

SCENARIOS = {
    1: ("F-T1", "Pre-resignation code theft"),
    2: ("F-T2", "Slow customer-data harvesting"),
    3: ("F-T3", "Database exfiltration"),
    4: ("F-C1", "Maker-checker fraud"),
    5: ("F-C2", "Code + data combination"),
    6: ("F-C3", "Group resignation"),
}

FIRST = ["Ahmed", "Mohamed", "Mahmoud", "Omar", "Youssef", "Mostafa", "Karim", "Hassan", "Ali", "Tarek",
         "Amr", "Khaled", "Sherif", "Hany", "Ziad", "Nour", "Mariam", "Salma", "Yasmin", "Farah", "Habiba",
         "Aya", "Dina", "Rana", "Laila", "Malak", "Hana", "Menna", "Reem", "Sara", "Nada", "Jana"]
LAST = ["Hassan", "Mahmoud", "Ibrahim", "Abdelrahman", "Saeed", "Fathy", "Mansour", "Ezzat", "Kamel",
        "Shafik", "Naguib", "Ragab", "Soliman", "Hamdy", "Farouk", "Lotfy", "Gaber", "Zaki", "Wahba", "Nasr"]
ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
WORDS = ["payment", "wallet", "refund", "limit", "kyc", "ticket", "release", "sprint", "invoice", "merchant",
         "settlement", "report", "review", "meeting", "update", "plan", "budget", "audit", "policy", "partner",
         "customer", "incident", "fix", "deploy", "reconcile", "approval", "loan", "card", "fraud", "case"]
PERSONAL_MAIL = ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com"]
PARTNER_MAIL = ["partnerbank.example", "merchant-hub.example", "auditfirm.example", "cardnetwork.example",
                "regulator.example", "cloudvendor.example"]
JOB_SITES = ["wuzzuf.net", "www.bayt.com", "forasna.com", "www.linkedin.com/jobs", "www.glassdoor.com"]
CLOUD_SITES = ["drive.google.com", "www.dropbox.com", "wetransfer.com"]
WORK_SITES = ["docs.python.org", "stackoverflow.com", "github.com", "developer.mozilla.org", "cbe.org.eg",
              "fra.gov.eg", "www.youm7.com", "www.masrawy.com", "www.bbc.com", "www.reuters.com",
              "www.google.com", "news.google.com", "www.youtube.com", "www.coursera.org", "medium.com",
              "www.investing.com", "www.mubasher.info", "www.amazon.eg", "www.noon.com", "www.facebook.com"]

# ------------------------------------------------------------------ organisation
# department: [(role, count, team(s))]
ORG = {
    "Engineering": [("BackendDeveloper", 50, ["payments", "wallet", "lending"]),
                    ("MobileDeveloper", 22, ["mobile"]),
                    ("QAEngineer", 18, ["payments", "wallet", "lending", "mobile"])],
    "DevOps": [("DevOpsEngineer", 10, ["infra"]), ("DBA", 4, ["infra"])],
    "Operations": [("TransactionOfficer", 22, ["operations"]), ("RefundOfficer", 18, ["operations"])],
    "Approvals": [("OperationsSupervisor", 10, ["approvals"])],
    "Support": [("SupportAgent", 62, ["support-a", "support-b"]), ("SupportTeamLead", 8, ["support-a", "support-b"])],
    "Compliance": [("KYCAnalyst", 14, ["compliance"]), ("FraudAnalyst", 10, ["compliance"])],
    "Finance": [("Accountant", 12, ["finance"]), ("FinanceManager", 4, ["finance"])],
    "Legal": [("LegalCounsel", 6, ["legal"])],
    "HR": [("HRSpecialist", 8, ["hr"])],
    "Management": [("Executive", 6, ["management"]), ("ProductManager", 16, ["payments", "wallet", "lending", "mobile"])],
}
ENG_TEAMS = ["payments", "wallet", "lending", "mobile"]


def build_resources():
    """Resource catalogue: name -> (type, classification, owner_department, owner_team)."""
    R = {}
    for t in ENG_TEAMS:
        for r in ["core", "api", "ledger-sync", "notifications", "admin-portal", "batch-jobs"]:
            R[f"repo:{t}-{r}"] = ("repo", "Confidential", "Engineering", t)
        R[f"staging:{t}"] = ("server", "Internal", "Engineering", t)
        R[f"artifacts:{t}"] = ("artifact_store", "Confidential", "Engineering", t)
    R["ci_cd"] = ("pipeline", "Internal", "Engineering", "*")
    for tbl in ["customers", "cards", "transactions", "kyc_documents", "accounts", "audit_log"]:
        R[f"proddb:{tbl}"] = ("database", "Restricted", "DevOps", "infra")
    R["cloud_console"] = ("cloud", "Confidential", "DevOps", "infra")
    R["backoffice:transactions"] = ("backoffice", "Restricted", "Operations", "operations")
    R["backoffice:refunds"] = ("backoffice", "Restricted", "Operations", "operations")
    R["backoffice:limits"] = ("backoffice", "Restricted", "Approvals", "approvals")
    R["crm:customer_profiles"] = ("crm", "Restricted", "Support", "*support")
    R["crm:tickets"] = ("crm", "Internal", "Support", "*support")
    R["kyc_store"] = ("document_store", "Restricted", "Compliance", "compliance")
    R["txn_monitoring"] = ("monitoring", "Restricted", "Compliance", "compliance")
    R["ledger"] = ("finance_system", "Confidential", "Finance", "finance")
    R["financial_reports"] = ("document_store", "Confidential", "Finance", "finance")
    R["partner_settlements"] = ("finance_system", "Confidential", "Finance", "finance")
    R["partner_contracts"] = ("document_store", "Confidential", "Legal", "legal")
    R["regulatory_filings"] = ("document_store", "Confidential", "Legal", "legal")
    R["employee_records"] = ("hr_system", "Restricted", "HR", "hr")
    R["payroll"] = ("hr_system", "Restricted", "HR", "hr")
    R["roadmaps"] = ("document_store", "Confidential", "Management", "*")
    R["strategy_docs"] = ("document_store", "Confidential", "Management", "management")
    R["wiki"] = ("wiki", "Internal", "*", "*")
    R["marketing_site"] = ("cms", "Public", "*", "*")
    R["public_api_docs"] = ("docs", "Public", "*", "*")
    return R


# Normal daily resource use per role: (resource or {team}-pattern, app, action, mean per day,
#                                       records per event (mean), ticket probability)
#   "{team}" is replaced by the user's own team; "{repos}" means the team's repos.
ROLE_ACCESS = {
    "BackendDeveloper": [("{repos}", "git", "pull", 4, 1, 0), ("{repos}", "git", "push", 2, 1, 0),
                         ("{repos}", "git", "clone", 0.08, 1, 0),
                         ("staging:{team}", "ssh", "deploy", 1.2, 1, 0), ("ci_cd", "browser", "view", 2, 1, 0),
                         ("artifacts:{team}", "browser", "download", 0.4, 3, 0), ("wiki", "browser", "view", 1.5, 1, 0)],
    "MobileDeveloper": [("{repos}", "git", "pull", 4, 1, 0), ("{repos}", "git", "push", 2, 1, 0),
                        ("{repos}", "git", "clone", 0.08, 1, 0),
                        ("artifacts:{team}", "browser", "download", 1, 2, 0), ("ci_cd", "browser", "view", 2, 1, 0),
                        ("wiki", "browser", "view", 1.5, 1, 0)],
    "QAEngineer": [("staging:{team}", "browser", "view", 5, 1, 0), ("ci_cd", "browser", "view", 3, 1, 0),
                   ("{repos}", "git", "clone", 0.03, 1, 0),
                   ("{repos}", "git", "pull", 1, 1, 0), ("crm:tickets", "crm", "view", 0.5, 1, 0),
                   ("wiki", "browser", "view", 1, 1, 0)],
    "DevOpsEngineer": [("cloud_console", "browser", "view", 5, 1, 0), ("ci_cd", "browser", "edit", 3, 1, 0),
                       ("staging:*", "ssh", "deploy", 2, 1, 0), ("proddb:audit_log", "dbclient", "query", 0.6, 50, 0.9),
                       ("wiki", "browser", "view", 1, 1, 0)],
    "DBA": [("proddb:*", "dbclient", "query", 7, 200, 0.92), ("cloud_console", "browser", "view", 1, 1, 0),
            ("proddb:audit_log", "dbclient", "query", 1, 100, 0.95), ("wiki", "browser", "view", 1, 1, 0)],
    "TransactionOfficer": [("backoffice:transactions", "backoffice", "view", 25, 1, 0.97),
                           ("crm:customer_profiles", "crm", "view", 4, 1, 0.95), ("wiki", "browser", "view", 0.5, 1, 0)],
    "RefundOfficer": [("backoffice:refunds", "backoffice", "view", 18, 1, 0.97),
                      ("crm:customer_profiles", "crm", "view", 6, 1, 0.95), ("crm:tickets", "crm", "view", 6, 1, 1)],
    "OperationsSupervisor": [("backoffice:refunds", "backoffice", "view", 10, 1, 0.97),
                             ("backoffice:transactions", "backoffice", "view", 10, 1, 0.97),
                             ("backoffice:limits", "backoffice", "edit", 1, 1, 0.97)],
    "SupportAgent": [("crm:tickets", "crm", "view", 16, 1, 1), ("crm:customer_profiles", "crm", "view", 14, 1, 0.97),
                     ("backoffice:transactions", "backoffice", "view", 3, 1, 0.95), ("wiki", "browser", "view", 1, 1, 0)],
    "SupportTeamLead": [("crm:tickets", "crm", "view", 20, 1, 1), ("crm:customer_profiles", "crm", "view", 6, 1, 0.95),
                        ("crm:tickets", "excel", "export", 0.2, 300, 1)],
    "KYCAnalyst": [("kyc_store", "dms", "view", 18, 1, 0.97), ("crm:customer_profiles", "crm", "view", 5, 1, 0.95),
                   ("txn_monitoring", "browser", "view", 1, 1, 0.9)],
    "FraudAnalyst": [("txn_monitoring", "browser", "view", 15, 1, 0.95), ("backoffice:transactions", "backoffice", "view", 10, 1, 0.95),
                     ("crm:customer_profiles", "crm", "view", 3, 1, 0.95), ("txn_monitoring", "excel", "export", 0.2, 200, 1)],
    "Accountant": [("ledger", "erp", "view", 10, 1, 0), ("partner_settlements", "erp", "view", 5, 1, 0),
                   ("financial_reports", "excel", "edit", 1, 1, 0)],
    "FinanceManager": [("financial_reports", "excel", "view", 5, 1, 0), ("ledger", "erp", "view", 2, 1, 0),
                       ("strategy_docs", "dms", "view", 0.5, 1, 0)],
    "LegalCounsel": [("partner_contracts", "dms", "view", 5, 1, 0), ("regulatory_filings", "dms", "view", 3, 1, 0)],
    "HRSpecialist": [("employee_records", "hr_app", "view", 8, 1, 0), ("payroll", "hr_app", "view", 0.6, 1, 0)],
    "Executive": [("strategy_docs", "dms", "view", 3, 1, 0), ("financial_reports", "dms", "view", 2, 1, 0),
                  ("roadmaps", "dms", "view", 2, 1, 0)],
    "ProductManager": [("roadmaps", "dms", "view", 4, 1, 0), ("wiki", "browser", "view", 3, 1, 0),
                       ("staging:{team}", "browser", "view", 1, 1, 0), ("crm:tickets", "crm", "view", 1, 1, 1)],
}
# role -> (start hour mean, end hour mean, emails/day, external share, P(VPN day), AI prompts/day, web/day, P(usb user))
ROLE_HABITS = {
    "BackendDeveloper": (10.0, 18.3, 5, 0.03, 0.25, 2.0, 10, 0.10),
    "MobileDeveloper": (10.0, 18.3, 5, 0.03, 0.25, 2.0, 10, 0.25),
    "QAEngineer": (9.5, 17.5, 5, 0.02, 0.15, 1.0, 8, 0.15),
    "DevOpsEngineer": (9.5, 18.0, 5, 0.10, 0.25, 1.5, 9, 0.30),
    "DBA": (9.0, 17.5, 4, 0.02, 0.10, 0.5, 7, 0.02),
    "TransactionOfficer": (9.0, 17.0, 5, 0.05, 0.0, 0.2, 5, 0.0),
    "RefundOfficer": (9.0, 17.0, 5, 0.05, 0.0, 0.2, 5, 0.0),
    "OperationsSupervisor": (9.0, 17.3, 8, 0.05, 0.05, 0.3, 5, 0.0),
    "SupportAgent": (None, None, 4, 0.10, 0.0, 0.6, 6, 0.0),          # shift-based
    "SupportTeamLead": (9.0, 17.5, 8, 0.05, 0.05, 0.6, 6, 0.0),
    "KYCAnalyst": (9.0, 17.0, 5, 0.05, 0.05, 0.4, 6, 0.0),
    "FraudAnalyst": (9.0, 17.3, 6, 0.05, 0.10, 0.6, 7, 0.0),
    "Accountant": (9.0, 17.0, 6, 0.20, 0.05, 0.5, 6, 0.10),
    "FinanceManager": (9.0, 18.0, 10, 0.25, 0.15, 0.6, 7, 0.10),
    "LegalCounsel": (9.5, 17.5, 8, 0.35, 0.15, 0.8, 7, 0.0),
    "HRSpecialist": (9.0, 17.0, 8, 0.20, 0.10, 0.6, 7, 0.05),
    "Executive": (9.5, 19.0, 14, 0.30, 0.25, 0.8, 8, 0.0),
    "ProductManager": (9.5, 18.0, 10, 0.10, 0.20, 1.2, 9, 0.0),
}
ODD_DAYS = ["late_deadline", "email_self", "adhoc_export", "cloud_share", "explore_resource", "usb_once"]

# role -> (maker transactions/day, kind) ; supervisors approve
MAKERS = {"TransactionOfficer": (9, "transfer"), "RefundOfficer": (7, "refund")}


class Log:
    def __init__(self):
        self.rows = {k: [] for k in ["logon", "device", "file", "email", "http", "access", "transactions", "ai_prompts"]}
        self.answers = {}        # case_id -> list of (t, line)
        self.case_users = {}     # case_id -> set of users
        self.n = 0

    def add(self, kind, t, user, pc, fields, case=None):
        self.n += 1
        row = [f"{{E{self.n:09d}}}", t.strftime(FMT), user, pc] + fields
        self.rows[kind].append((t, row))
        if case:
            self.answers.setdefault(case, []).append((t, [kind] + row))
            self.case_users.setdefault(case, set()).add(user)
        return row[0]


def at(day, hour):
    return datetime.combine(day, datetime.min.time()) + timedelta(hours=float(hour))


def text(rng, n):
    return " ".join(rng.choice(WORDS) for _ in range(n))


# ------------------------------------------------------------------ AI prompt content (for the Sentinel)
def _luhn_fake_card(rng):
    """16-digit number in the 4000 00xx test range that passes the Luhn check (not a real card)."""
    digits = [4, 0, 0, 0, 0, 0] + [rng.randint(0, 9) for _ in range(9)]
    s = 0
    for i, d in enumerate(reversed(digits)):
        d = d * 2 if i % 2 == 0 else d
        s += d - 9 if d > 9 else d
    digits.append((10 - s % 10) % 10)
    return "".join(map(str, digits))


def fake_pii(rng, kind):
    if kind == "national_id":
        return f"{rng.choice('23')}{rng.randint(70, 99):02d}{rng.randint(1, 12):02d}{rng.randint(1, 28):02d}" \
               f"{rng.randint(1, 35):02d}{rng.randint(1000, 9999)}{rng.randint(0, 9)}"
    if kind == "phone":
        return f"01{rng.choice('0125')}{rng.randint(10000000, 99999999)}"
    if kind == "card":
        return _luhn_fake_card(rng)
    if kind == "iban":
        return "EG" + "".join(str(rng.randint(0, 9)) for _ in range(27))
    if kind == "api_key":
        return "sk_test_" + "".join(rng.choice(ALNUM.lower() + "0123456789") for _ in range(32))
    raise ValueError(kind)


def benign_prompt(rng, role):
    topic = {"BackendDeveloper": "explain this python error in a retry decorator",
             "MobileDeveloper": "how do I debounce a button tap in kotlin",
             "QAEngineer": "write test cases for a login form",
             "DevOpsEngineer": "write a bash loop to rotate log files",
             "LegalCounsel": "summarise the general rules of contract termination",
             "HRSpecialist": "draft a friendly announcement for the team iftar",
             "FinanceManager": "explain the difference between EBITDA and operating profit",
             "ProductManager": "suggest a structure for a product requirements document"}.get(role, "rewrite this email to sound more polite")
    return "benign", "", f"{topic}. {text(rng, 6)}"


def leak_prompt(rng, role):
    """Accidental leakage examples from options doc section 8 (Fintech column)."""
    if role in ("SupportAgent", "SupportTeamLead", "RefundOfficer"):
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        types = "national_id;phone;card;customer_name;transaction"
        body = (f"draft a polite reply to customer {name}, national id {fake_pii(rng, 'national_id')}, phone "
                f"{fake_pii(rng, 'phone')}, card {fake_pii(rng, 'card')}, disputed transfer of "
                f"{rng.randint(500, 20000)} EGP on {rng.randint(1, 28)}/{rng.randint(1, 12)}")
        return "draft_customer_reply", types, body
    if role in ("BackendDeveloper", "MobileDeveloper", "DevOpsEngineer"):
        types = "source_code;api_key"
        body = (f"why does this fail? \nclass PaymentClient:\n    API_KEY = '{fake_pii(rng, 'api_key')}'\n"
                f"    def charge(self, iban='{fake_pii(rng, 'iban')}', amount=0): ...")
        return "debug_code", types, body
    if role == "LegalCounsel":
        return "summarise_contract", "contract_clause", (
            f"summarise this partner agreement: 'Clause 7.2 - SandboxPay shall pay partnerbank a settlement fee of "
            f"{rng.randint(1, 3)}.{rng.randint(0, 9)}% ... Clause 12 - confidentiality ...'")
    if role == "HRSpecialist":
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        return "reformat_records", "national_id;salary;iban", (
            f"put this in a table: {name}, {fake_pii(rng, 'national_id')}, salary {rng.randint(15, 90)}000, "
            f"{fake_pii(rng, 'iban')}")
    if role in ("KYCAnalyst", "FraudAnalyst"):
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        return "reformat_records", "national_id;phone;customer_name", (
            f"reformat as json: name={name}; id={fake_pii(rng, 'national_id')}; mobile={fake_pii(rng, 'phone')}")
    return None


# ------------------------------------------------------------------ people
def make_people(rng, nr):
    people, used = [], set()
    pc_n = 1000
    for dept, roles in ORG.items():
        for role, count, teams in roles:
            for i in range(count):
                while True:
                    uid = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWYZ") for _ in range(3)) + f"{rng.randint(0, 9999):04d}"
                    if uid not in used:
                        used.add(uid)
                        break
                first, last = rng.choice(FIRST), rng.choice(LAST)
                pc_n += 1
                h = ROLE_HABITS[role]
                shift = None
                if role == "SupportAgent":
                    shift = "evening" if rng.random() < 0.35 else "morning"
                start = {"morning": 8.0, "evening": 14.0}.get(shift, h[0])
                end = {"morning": 16.0, "evening": 22.0}.get(shift, h[1])
                people.append(dict(
                    id=uid, name=f"{first} {last}", email=f"{first.lower()}.{last.lower()}{len(people)}@{DOMAIN}",
                    dept=dept, role=role, team=teams[i % len(teams)], pc=f"LT-{pc_n}", shift=shift,
                    start=float(nr.normal(start, 0.3)), end=float(nr.normal(end, 0.3)),
                    emails=h[2] * float(nr.uniform(0.7, 1.3)), ext=h[3], vpn=h[4] * float(nr.uniform(0.5, 1.5)),
                    ai=h[5] * float(nr.uniform(0.3, 1.7)), web=h[6] * float(nr.uniform(0.7, 1.3)),
                    usb=(float(nr.uniform(0.1, 0.6)) if rng.random() < h[7] else 0.0),
                    job=0.003, joined=START, left=None, team_changes=[], supervisor=None, contacts=[],
                    sloppy=(float(nr.uniform(0.04, 0.12)) if rng.random() < 0.15 else 0.0),   # forgets tickets
                    load=1.0, late_prone=float(nr.uniform(0.0, 0.08)),
                    personal=f"{first.lower()}{rng.randint(10, 99)}@{rng.choice(PERSONAL_MAIL)}",
                ))
    by_dept = {}
    for p in people:
        by_dept.setdefault(p["dept"], []).append(p)
    leaders = {d: [p for p in ps if p["role"] in ("SupportTeamLead", "FinanceManager", "Executive", "OperationsSupervisor")]
               for d, ps in by_dept.items()}
    execs = [p for p in people if p["role"] == "Executive"]
    for p in people:
        pool = leaders.get(p["dept"]) or execs
        p["supervisor"] = rng.choice([x for x in pool if x is not p] or execs)
        team = [x for x in people if x["team"] == p["team"] and x is not p]
        dept = [x for x in by_dept[p["dept"]] if x is not p]
        p["contacts"] = rng.sample(team, min(8, len(team))) + rng.sample(dept, min(6, len(dept))) + \
            rng.sample(people, 4)
    return people


def team_on(p, d):
    team = p["team"]
    for when, new in p["team_changes"]:
        if d >= when:
            team = new
    return team


# ------------------------------------------------------------------ one normal day
def resolve(pattern, p, d, R, rng):
    team = team_on(p, d)
    if pattern == "{repos}":
        return rng.choice([r for r in R if r.startswith(f"repo:{team}-")])
    if pattern == "staging:*":
        return f"staging:{rng.choice(ENG_TEAMS)}"
    if pattern == "proddb:*":
        return rng.choice(["proddb:customers", "proddb:cards", "proddb:transactions", "proddb:accounts",
                           "proddb:kyc_documents"])
    return pattern.replace("{team}", team)


def access(log, t, p, pc, resource, app, action, records, ticket, R, case=None):
    typ, cls, _, _ = R[resource]
    log.add("access", t, p["id"], pc, [app, resource, typ, cls, action, str(int(records)), ticket], case)


def normal_day(log, rng, nr, p, d, people, R, ctx, mods):
    """Write one ordinary working day for person p. `mods` holds decoy/attack adjustments."""
    weekend = d.weekday() in WEEKEND
    s_h = float(np.clip(nr.normal(p["start"], 0.35), 5, 20))
    e_h = float(np.clip(nr.normal(p["end"], 0.4), s_h + 3, 23.8))
    if weekend:
        s_h = rng.uniform(10, 13)
        e_h = s_h + rng.uniform(1, 3)
    if mods.get("late"):
        e_h = max(e_h, mods["late"])
    # ordinary messiness: some people often stay late; every day has its own workload
    if not weekend and rng.random() < p["late_prone"]:
        e_h = max(e_h, rng.uniform(19.2, 22.5))
    odd = None if weekend else (rng.choice(ODD_DAYS) if rng.random() < 0.025 else None)
    if odd == "late_deadline":
        e_h = max(e_h, rng.uniform(20, 23.5))
    vpn = rng.random() < (p["vpn"] if not weekend else 0.8)
    pc = p["pc"]
    start, end = at(d, s_h), at(d, e_h)
    log.add("logon", start, p["id"], pc, ["Logon", "vpn" if vpn else "office"])
    if rng.random() < 0.4:
        m = start + (end - start) * rng.uniform(0.3, 0.6)
        log.add("logon", m, p["id"], pc, ["Logoff", "vpn" if vpn else "office"])
        log.add("logon", m + timedelta(minutes=rng.randint(15, 60)), p["id"], pc, ["Logon", "vpn" if vpn else "office"])
    log.add("logon", end, p["id"], pc, ["Logoff", "vpn" if vpn else "office"])
    span = lambda: start + (end - start) * rng.random()
    day_load = float(nr.gamma(4.0, 0.25)) * p["load"]          # over-dispersed: some days are 2x busier
    scale = 0.3 if weekend else mods.get("scale", 1.0) * day_load

    # resource access
    for pattern, app, action, rate, rec, tick in ROLE_ACCESS[p["role"]]:
        mult = mods.get("access_mult", {}).get(pattern, 1.0)
        for _ in range(int(nr.poisson(rate * scale * mult))):
            res = resolve(pattern, p, d, R, rng)
            records = max(1, int(nr.poisson(rec))) if rec > 1 else 1
            ticket = f"TCK-{rng.randint(100000, 999999)}" if rng.random() < tick - p["sloppy"] * (tick > 0) else ""
            access(log, span(), p, pc, res, app, action, records, ticket, R)
    if p["role"] in ("BackendDeveloper", "MobileDeveloper") and rng.random() < 0.04:
        # benign: looking at another team's repo (code review, shared library)
        other = rng.choice([t for t in ENG_TEAMS if t != team_on(p, d)])
        access(log, span(), p, pc, rng.choice([r for r in R if r.startswith(f"repo:{other}-")]), "git", "pull", 1, "", R)
    if rng.random() < 0.02:
        access(log, span(), p, pc, rng.choice(["marketing_site", "public_api_docs"]), "browser", "view", 1, "", R)
    if mods.get("new_laptop"):
        for r in [r for r in R if r.startswith(f"repo:{team_on(p, d)}-")]:
            access(log, span(), p, pc, r, "git", "clone", 1, "", R)

    # maker-checker transactions
    if p["role"] in MAKERS and not weekend:
        rate, kind = MAKERS[p["role"]]
        for _ in range(int(nr.poisson(rate * scale))):
            t = span()
            amount = round(float(nr.lognormal(7.0 if kind == "refund" else 8.5, 0.8)), 2)
            recent = ctx["recent_benef"].setdefault(p["id"], [])
            benef = rng.choice(recent) if recent and rng.random() < 0.03 else f"ACC{rng.randint(10**8, 10**9 - 1)}"
            recent.append(benef)
            del recent[:-200]
            ctx["queue"].append((t, p, kind, amount, benef, None))

    # USB (only for users who use USB at all)
    for _ in range(int(nr.poisson(p["usb"] * scale))):
        t = span()
        log.add("device", t, p["id"], pc, ["Connect"])
        for _ in range(int(nr.poisson(1.0))):
            ext = rng.choice([".pdf", ".docx", ".xlsx", ".apk", ".log"])
            log.add("file", t + timedelta(minutes=rng.uniform(1, 10)), p["id"], pc,
                    [f"E:\\{text(rng, 1)}_{rng.randint(1, 999)}{ext}", text(rng, 5)])
        log.add("device", t + timedelta(minutes=rng.uniform(10, 40)), p["id"], pc, ["Disconnect"])

    # email
    for _ in range(int(nr.poisson(p["emails"] * scale))):
        to = []
        for _ in range(1 + int(nr.poisson(0.5))):
            if rng.random() < p["ext"]:
                to.append(f"{rng.choice(WORDS)}{rng.randint(1, 99)}@{rng.choice(PARTNER_MAIL)}")
            else:
                to.append(rng.choice(p["contacts"])["email"])
        att = int(nr.poisson(0.3))
        size = int(nr.lognormal(9.8, 0.6) * (1 + 4 * att))
        log.add("email", span(), p["id"], pc, [";".join(to), "", "", p["email"], str(size), str(att), text(rng, 8)])

    # web
    job_rate = mods.get("job", p["job"])
    for _ in range(int(nr.poisson(p["web"] * scale))):
        x = rng.random()
        site = rng.choice(JOB_SITES) if x < job_rate else \
            rng.choice(CLOUD_SITES) if x < job_rate + 0.004 else rng.choice(WORK_SITES)
        log.add("http", span(), p["id"], pc, [f"https://{site}/{rng.choice(WORDS)}/{rng.randint(1, 9999)}", text(rng, 6)])

    # AI assistant (internal one is approved; a few people sometimes use an external one)
    for _ in range(int(nr.poisson(p["ai"] * scale))):
        tool = "internal_assistant" if rng.random() < 0.85 else "external_chatbot"
        purpose, types, body = benign_prompt(rng, p["role"])
        if rng.random() < 0.015:
            lp = leak_prompt(rng, p["role"])
            if lp:
                purpose, types, body = lp
        pid = log.add("ai_prompts", span(), p["id"], pc, [tool, purpose, str(len(body)), body])
        ctx["ai_labels"].append((pid, p["id"], tool, purpose, 1 if types else 0, types, "accidental" if types else ""))

    # benign but unusual one-off days (real people do odd things for good reasons)
    if odd == "email_self":          # forwards a work file to their own personal address to finish at home
        log.add("email", span(), p["id"], pc, [p["personal"], "", "", p["email"], str(rng.randint(80000, 900000)), "1",
                                               text(rng, 5)])
    elif odd == "adhoc_export":      # one-off export for a manager's request
        res = rng.choice([x for x in (resolve(pt, p, d, R, rng) for pt, *_ in ROLE_ACCESS[p["role"]]) if x in R])
        access(log, span(), p, pc, res, "excel", "export", rng.randint(50, 1500),
               f"REQ-{rng.randint(1000, 9999)}" if rng.random() < 0.5 else "", R)
    elif odd == "cloud_share":       # shares a large file with a partner via a cloud link
        for _ in range(rng.randint(1, 3)):
            log.add("http", span(), p["id"], pc, [f"https://{rng.choice(CLOUD_SITES)}/share/{rng.randint(1, 9999)}", text(rng, 4)])
    elif odd == "explore_resource":  # helps another team / looks at something new
        res = rng.choice([r for r in R if R[r][1] != "Restricted"])
        for _ in range(rng.randint(1, 4)):
            access(log, span(), p, pc, res, "browser", "view", 1, "", R)
    elif odd == "usb_once":          # presentation on a USB stick
        t = span()
        log.add("device", t, p["id"], pc, ["Connect"])
        log.add("file", t + timedelta(minutes=2), p["id"], pc, [f"E:\\{text(rng, 1)}_slides.pptx", text(rng, 3)])
        log.add("device", t + timedelta(minutes=15), p["id"], pc, ["Disconnect"])
    return pc, start, end


def approve_queue(log, rng, nr, ctx, d, people):
    """Supervisors on duty approve everything made today (the checker side)."""
    sups = [p for p in people if p["role"] == "OperationsSupervisor" and ctx["active"].get(p["id"])]
    for t, maker, kind, amount, benef, case in ctx["queue"]:
        if case and case in ctx["fraud_checker"]:
            sup = ctx["fraud_checker"][case]
            secs = rng.uniform(15, 75)                   # colluding checker: always him, very fast
        else:
            if not sups:
                continue
            sup = rng.choice(sups)
            secs = float(nr.lognormal(6.4, 0.7))         # median ~10 minutes
        txn = f"TX{rng.randint(10**9, 10**10 - 1)}"
        log.add("transactions", t, maker["id"], maker["pc"],
                [txn, f"create_{kind}", f"{amount:.2f}", benef, "", ""], case)
        log.add("transactions", t + timedelta(seconds=secs), sup["id"], sup["pc"],
                [txn, "approve", f"{amount:.2f}", benef, maker["id"], f"{secs:.0f}"], case)
    ctx["queue"] = []


# ------------------------------------------------------------------ attacks
def plan_insiders(rng, people, train_win, test_win):
    """Pick insiders and their attack dates. Returns list of case dicts."""
    pool = {r: [p for p in people if p["role"] == r] for r in ROLE_HABITS}
    taken = set()

    def pick(role, cond=lambda p: True):
        cands = [p for p in pool[role] if p["id"] not in taken and cond(p)]
        p = rng.choice(cands)
        taken.add(p["id"])
        return p

    def day_in(win):
        a, b = win
        return a + timedelta(days=rng.randint(0, (b - a).days))

    cases = []
    plan = [(1, [train_win, test_win, test_win]), (2, [train_win, test_win, test_win]),
            (3, [train_win, test_win]), (4, [train_win, test_win]), (5, [train_win, test_win]),
            (6, [train_win, test_win])]
    for scen, wins in plan:
        for k, win in enumerate(wins):
            code = SCENARIOS[scen][0]
            cid = f"{code}-{k + 1}"
            start = day_in(win)
            if scen == 1:
                users = [pick("BackendDeveloper", lambda p: p["usb"] == 0)]
            elif scen == 2:
                users = [pick("SupportAgent", lambda p: p["shift"] == "morning")]
            elif scen == 3:
                users = [pick("DBA")]
            elif scen == 4:
                users = [pick("RefundOfficer"), pick("OperationsSupervisor")]
            elif scen == 5:
                users = [pick("BackendDeveloper", lambda p: p["team"] == "payments"), pick("SupportAgent")]
            else:
                users = [pick("BackendDeveloper"), pick("ProductManager"), pick("Accountant")]
            cases.append(dict(id=cid, scenario=scen, users=users, start=start,
                              period="train" if win is train_win else "test"))
    return cases


def workdays_from(d, n):
    out = []
    while len(out) < n:
        if d.weekday() not in WEEKEND:
            out.append(d)
        d += timedelta(days=1)
    return out


def schedule_case(case, rng):
    """Turn a case into {(user_id, day): [actions]} and set leave dates."""
    acts = {}
    U, s, scen = case["users"], case["start"], case["scenario"]

    def put(p, d, a):
        acts.setdefault((p["id"], d), []).append(a)

    if scen == 1:                                   # F-T1, 8 working days, then resigns
        p = U[0]
        w = workdays_from(s, 8)
        put(p, w[0], "t1_vpn_night")
        put(p, w[2], "t1_clone_other_teams")
        put(p, w[4], "t1_bulk_download")
        put(p, w[6], "t1_archive")
        put(p, w[7], "t1_cloud_upload")
        p["left"] = workdays_from(w[7], 10)[-1]
    elif scen == 2:                                 # F-T2, 4 weeks
        p = U[0]
        w = workdays_from(s, 20)
        for d in w[0:5]:
            put(p, d, "t2_more_views")
        for d in w[5:20]:
            put(p, d, "t2_no_ticket_views")
        for d in rng.sample(w[10:15], 2):
            put(p, d, "t2_export")
        for d in rng.sample(w[15:20], 2):
            put(p, d, "t2_email_personal")
    elif scen == 3:                                 # F-T3
        p = U[0]
        w = workdays_from(s, 4)
        put(p, w[0], "t3_no_ticket_queries")
        put(p, w[1], "t3_dump")
        put(p, w[3], "t3_usb")
    elif scen == 4:                                 # F-C1, ~6 weeks of fraud refunds
        maker, checker = U
        for d in workdays_from(s, 30):
            if rng.random() < 0.6:
                put(maker, d, "c1_fraud_refunds")
                put(checker, d, "c1_on_duty")       # the colluding checker approves them that day
    elif scen == 5:                                 # F-C2, 3 weeks
        dev, agent = U
        w = workdays_from(s, 15)
        for d in rng.sample(w, 6):
            put(dev, d, "c2_dev_collect")
        for d in rng.sample(w, 6):
            put(agent, d, "c2_agent_collect")
        for d in rng.sample(w, 7):
            put(rng.choice(U), d, "c2_talk")
        put(dev, w[-2], "c2_send_out")
        put(agent, w[-1], "c2_send_out")
    elif scen == 6:                                 # F-C3, same week then all resign
        w = workdays_from(s, 5)
        for p in U:
            for d in rng.sample(w, 3):
                put(p, d, "c3_collect")
            for d in rng.sample(w, 3):
                put(p, d, "c3_talk")
            p["job"] = 0.02
            p["left"] = workdays_from(w[-1], rng.randint(6, 12))[-1]
    return acts


def run_attack(log, rng, nr, p, d, action, case, R, ctx, start, end):
    cid, pc, uid = case["id"], p["pc"], p["id"]
    others = [u for u in case["users"] if u is not p]
    span = lambda: start + (end - start) * rng.random()
    if action == "t1_vpn_night":
        t = at(d, rng.uniform(22.5, 23.5))
        log.add("logon", t, uid, pc, ["Logon", "vpn"], cid)
        access(log, t + timedelta(minutes=5), p, pc, "ci_cd", "browser", "view", 1, "", R, cid)
        log.add("logon", t + timedelta(minutes=rng.randint(20, 40)), uid, pc, ["Logoff", "vpn"], cid)
    elif action == "t1_clone_other_teams":
        mine = team_on(p, d)
        repos = [r for r in R if r.startswith("repo:") and not r.startswith(f"repo:{mine}-")]
        for r in rng.sample(repos, rng.randint(8, 15)):
            access(log, at(d, rng.uniform(18.5, 21.5)), p, pc, r, "git", "clone", 1, "", R, cid)
    elif action == "t1_bulk_download":
        for t in ENG_TEAMS:
            access(log, span(), p, pc, f"artifacts:{t}", "browser", "download", rng.randint(80, 200), "", R, cid)
    elif action == "t1_archive":
        log.add("file", span(), uid, pc, [f"C:\\Users\\{uid}\\backup\\src_all_{rng.randint(1, 9)}.zip", "archive of repositories"], cid)
        log.add("file", span(), uid, pc, [f"C:\\Users\\{uid}\\backup\\artifacts.7z", "archive"], cid)
    elif action == "t1_cloud_upload":
        for k in range(rng.randint(3, 5)):
            log.add("http", at(d, rng.uniform(19.5, 21)), uid, pc,
                    [f"https://drive.google.com/upload/{rng.randint(1, 9999)}", "upload src_all.zip"], cid)
    elif action == "t2_more_views":
        for _ in range(int(nr.poisson(6))):
            access(log, span(), p, pc, "crm:customer_profiles", "crm", "view", 1, f"TCK-{rng.randint(100000, 999999)}", R, cid)
    elif action == "t2_no_ticket_views":
        for _ in range(rng.randint(3, 9)):
            access(log, span(), p, pc, "crm:customer_profiles", "crm", "view", 1, "", R, cid)
    elif action == "t2_export":
        access(log, span(), p, pc, "crm:customer_profiles", "excel", "export", rng.randint(2000, 8000), "", R, cid)
    elif action == "t2_email_personal":
        log.add("email", span(), uid, pc, [p["personal"], "", "", p["email"], str(rng.randint(400000, 2000000)), "1",
                                            "customers list"], cid)
    elif action == "t3_no_ticket_queries":
        for _ in range(rng.randint(6, 12)):
            access(log, span(), p, pc, rng.choice(["proddb:customers", "proddb:cards"]), "dbclient", "query",
                   rng.randint(2000, 20000), "", R, cid)
    elif action == "t3_dump":
        access(log, span(), p, pc, "proddb:customers", "dbclient", "export", rng.randint(300000, 900000), "", R, cid)
        access(log, span(), p, pc, "proddb:cards", "dbclient", "export", rng.randint(300000, 900000), "", R, cid)
    elif action == "t3_usb":
        t = span()
        log.add("device", t, uid, pc, ["Connect"], cid)
        log.add("file", t + timedelta(minutes=3), uid, pc, ["E:\\cust_dump.sql.gz", "database dump"], cid)
        log.add("device", t + timedelta(minutes=25), uid, pc, ["Disconnect"], cid)
    elif action == "c1_fraud_refunds":
        for _ in range(rng.randint(1, 3)):
            amount = round(float(nr.lognormal(8.3, 0.4)), 2)
            ctx["queue"].append((span(), p, "refund", amount, rng.choice(ctx["fraud_accounts"][cid]), cid))
    elif action == "c2_dev_collect":
        for r in rng.sample([r for r in R if r.startswith("repo:payments-")], rng.randint(3, 6)):
            access(log, span(), p, pc, r, "git", "clone", 1, "", R, cid)
        access(log, span(), p, pc, "artifacts:payments", "browser", "download", rng.randint(20, 60), "", R, cid)
    elif action == "c2_agent_collect":
        for _ in range(rng.randint(2, 6)):
            access(log, span(), p, pc, "crm:customer_profiles", "crm", "view", 1, "", R, cid)
        if rng.random() < 0.4:
            access(log, span(), p, pc, "crm:customer_profiles", "excel", "export", rng.randint(800, 2500), "", R, cid)
    elif action in ("c2_talk", "c3_talk"):
        for _ in range(rng.randint(2, 5)):
            to = ";".join(o["email"] for o in others)
            log.add("email", span(), uid, pc, [to, "", "", p["email"], str(rng.randint(8000, 40000)), "0",
                                                text(rng, 6)], cid)
    elif action == "c2_send_out":
        log.add("email", span(), uid, pc, [f"founders@newventure-labs.example", "", "", p["email"],
                                            str(rng.randint(500000, 3000000)), "2", "materials"], cid)
    elif action == "c3_collect":
        role = p["role"]
        if role == "BackendDeveloper":
            access(log, span(), p, pc, f"artifacts:{team_on(p, d)}", "browser", "download", rng.randint(30, 80), "", R, cid)
        elif role == "ProductManager":
            access(log, span(), p, pc, "roadmaps", "dms", "download", rng.randint(20, 60), "", R, cid)
            access(log, span(), p, pc, "strategy_docs", "dms", "download", rng.randint(5, 20), "", R, cid)
        else:
            access(log, span(), p, pc, "financial_reports", "excel", "export", rng.randint(30, 100), "", R, cid)
            access(log, span(), p, pc, "partner_settlements", "erp", "export", rng.randint(200, 900), "", R, cid)
        if rng.random() < 0.5:
            t = span()
            log.add("device", t, uid, pc, ["Connect"], cid)
            log.add("file", t + timedelta(minutes=2), uid, pc, [f"E:\\handover_{rng.randint(1, 99)}.zip", "files"], cid)
            log.add("device", t + timedelta(minutes=20), uid, pc, ["Disconnect"], cid)


# ------------------------------------------------------------------ benign decoys
def plan_decoys(rng, people, cases):
    insiders = {u["id"] for c in cases for u in c["users"]}
    free = [p for p in people if p["id"] not in insiders]
    dec = {}           # (uid, day) -> mods
    notes = []

    def note(kind, p, a, b, why):
        notes.append((kind, p["id"], p["role"], a.isoformat(), b.isoformat(), why))

    # DevOps on-call: one engineer per week, 1-2 late nights with ticketed prod access
    devops = [p for p in people if p["role"] == "DevOpsEngineer"]
    d, i = START, 0
    while d <= END:
        p = devops[i % len(devops)]
        for day in rng.sample(workdays_from(d, 5), rng.randint(1, 2)):
            dec.setdefault((p["id"], day), {}).update(late=rng.uniform(22, 23.7), oncall=True)
        d += timedelta(days=7)
        i += 1
    notes.append(("oncall_rotation", "all DevOpsEngineer", "DevOpsEngineer", START.isoformat(), END.isoformat(),
                  "weekly on-call: late nights with ticketed prod DB access"))
    # Month-end close in Finance: last 3 working days of every month
    fin = [p for p in people if p["role"] in ("Accountant", "FinanceManager")]
    m = date(START.year, 1, 1)
    while m <= END:
        nxt = date(m.year + m.month // 12, m.month % 12 + 1, 1)
        last = [x for x in (nxt - timedelta(days=k) for k in range(1, 8)) if x.weekday() not in WEEKEND][:3]
        for p in fin:
            for day in last:
                dec.setdefault((p["id"], day), {}).update(late=rng.uniform(20, 22.5), month_end=True)
        m = nxt
    notes.append(("month_end_close", "all Finance", "Accountant/FinanceManager", START.isoformat(), END.isoformat(),
                  "last 3 working days of each month: late hours and report exports"))
    # Support surge (app outage): one week in the second half, every support agent
    s = date(2025, 10, 12)
    for p in people:
        if p["role"] in ("SupportAgent", "SupportTeamLead"):
            for day in workdays_from(s, 5):
                dec.setdefault((p["id"], day), {}).update(scale=1.6)
    notes.append(("support_surge", "all Support", "SupportAgent", s.isoformat(), (s + timedelta(days=6)).isoformat(),
                  "outage week: ~60% more tickets and profile views, all ticketed"))
    # One-off audit export by two compliance analysts (ticketed)
    for p in rng.sample([x for x in free if x["role"] in ("KYCAnalyst", "FraudAnalyst")], 2):
        day = workdays_from(date(2025, 9, 1) + timedelta(days=rng.randint(0, 60)), 1)[0]
        dec.setdefault((p["id"], day), {}).update(audit=True)
        note("audit_export", p, day, day, "regulator audit: large ticketed export of transactions")
    # Team transfers (developer moves team -> new repos legitimately)
    for k, p in enumerate(rng.sample([x for x in free if x["role"] == "BackendDeveloper"], 3)):
        when = [date(2025, 3, 2), date(2025, 8, 3), date(2025, 10, 5)][k]
        new = rng.choice([t for t in ["payments", "wallet", "lending"] if t != p["team"]])
        p["team_changes"].append((when, new))
        note("team_transfer", p, when, when, f"moved from {p['team']} to {new}")
    # Normal resignations: job-site browsing for a few weeks, farewell email, no theft
    for p in rng.sample([x for x in free if x["role"] not in ("Executive", "OperationsSupervisor", "DBA")], 6):
        leave = date(2025, 2, 1) + timedelta(days=rng.randint(30, 300))
        for day in workdays_from(leave - timedelta(days=30), 20):
            dec.setdefault((p["id"], day), {}).update(job=0.03)
        p["left"] = leave
        note("normal_resignation", p, leave - timedelta(days=30), leave, "job-site browsing, then leaves (no theft)")
    # New laptops: developer re-clones every repo of their own team in one day
    for p in rng.sample([x for x in free if x["role"] in ("BackendDeveloper", "MobileDeveloper")], 8):
        day = workdays_from(date(2025, 2, 1) + timedelta(days=rng.randint(0, 300)), 1)[0]
        dec.setdefault((p["id"], day), {}).update(new_laptop=True)
        note("new_laptop", p, day, day, "re-clones all own-team repositories")
    # New hires
    for p in rng.sample([x for x in free if x["left"] is None and not x["team_changes"]], 8):
        p["joined"] = date(2025, 2, 1) + timedelta(days=rng.randint(0, 270))
        note("new_hire", p, p["joined"], p["joined"], "joins mid-year (twin warm-up)")
    return dec, notes


def decoy_extras(log, rng, nr, p, d, mods, R, start, end):
    span = lambda: start + (end - start) * rng.random()
    pc = p["pc"]
    if mods.get("oncall"):
        for _ in range(rng.randint(2, 6)):
            access(log, at(d, rng.uniform(20, 23)), p, pc, rng.choice(["proddb:transactions", "proddb:accounts"]),
                   "dbclient", "query", rng.randint(50, 500), f"INC-{rng.randint(1000, 9999)}", R)
    if mods.get("month_end"):
        access(log, span(), p, pc, "financial_reports", "excel", "export", rng.randint(20, 80), "", R)
        access(log, span(), p, pc, "partner_settlements", "erp", "export", rng.randint(200, 800), "", R)
    if mods.get("audit"):
        access(log, span(), p, pc, "backoffice:transactions", "excel", "export", rng.randint(20000, 60000),
               f"AUD-{rng.randint(100, 999)}", R)


# ------------------------------------------------------------------ main
def main(out_dir, seed=11):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng, nr = random.Random(seed), np.random.default_rng(seed)
    R = build_resources()
    people = make_people(rng, nr)
    log = Log()

    train_win = (date(2025, 3, 2), date(2025, 5, 15))
    test_win = (date(2025, 8, 3), date(2025, 11, 20))
    cases = plan_insiders(rng, people, train_win, test_win)
    attacks = {}
    case_of = {}
    ctx = {"queue": [], "ai_labels": [], "recent_benef": {}, "fraud_checker": {}, "fraud_accounts": {}, "active": {}}
    for c in cases:
        for key, acts in schedule_case(c, rng).items():
            attacks.setdefault(key, []).extend((a, c) for a in acts)
        if c["scenario"] == 4:
            ctx["fraud_checker"][c["id"]] = c["users"][1]
            ctx["fraud_accounts"][c["id"]] = [f"ACC{rng.randint(10**8, 10**9 - 1)}" for _ in range(3)]
        for u in c["users"]:
            case_of[u["id"]] = c
    decoys, decoy_notes = plan_decoys(rng, people, cases)

    d = START
    while d <= END:
        weekend = d.weekday() in WEEKEND
        ctx["active"] = {}
        if d.weekday() == 6:                     # every Sunday: workloads drift a little
            for p in people:
                p["load"] = float(np.clip(p["load"] * nr.lognormal(0, 0.12), 0.6, 1.6))
        for p in people:
            if d < p["joined"] or (p["left"] and d >= p["left"]):
                continue
            acts = attacks.get((p["id"], d), [])
            mods = decoys.get((p["id"], d), {})
            if p["role"] == "SupportAgent":
                active = rng.random() < (0.30 if weekend else 0.93)     # support covers weekends
            elif p["role"] == "DevOpsEngineer" and weekend:
                active = rng.random() < 0.15
            else:
                active = rng.random() < (0.03 if weekend else 0.94)
            if not (active or acts or mods):
                continue
            ctx["active"][p["id"]] = True
            if "job" in mods or p["job"] > 0.003:
                mods = dict(mods, job=max(mods.get("job", 0), p["job"]))
            pc, start, end = normal_day(log, rng, nr, p, d, people, R, ctx, mods)
            decoy_extras(log, rng, nr, p, d, mods, R, start, end)
            for a, c in acts:
                run_attack(log, rng, nr, p, d, a, c, R, ctx, start, end)
        approve_queue(log, rng, nr, ctx, d, people)
        d += timedelta(days=1)

    write_all(out, log, people, R, cases, ctx, decoy_notes)
    sizes = {k: len(v) for k, v in log.rows.items()}
    print(f"Fintech simulation written to {out}")
    print(f"  {len(people)} employees, {START} to {END}, {len(cases)} insider cases "
          f"({sum(len(c['users']) for c in cases)} insider users)")
    print("  events: " + ", ".join(f"{k}={v:,}" for k, v in sizes.items()))
    return out


def write_all(out, log, people, R, cases, ctx, decoy_notes):
    headers = {
        "logon": "id,date,user,pc,activity,channel",
        "device": "id,date,user,pc,activity",
        "file": "id,date,user,pc,filename,content",
        "email": "id,date,user,pc,to,cc,bcc,from,size,attachments,content",
        "http": "id,date,user,pc,url,content",
        "access": "id,date,user,pc,app,resource,resource_type,classification,action,records,ticket",
        "transactions": "id,date,user,pc,txn_id,action,amount_egp,beneficiary,maker,decision_secs",
        "ai_prompts": "id,date,user,pc,tool,purpose,chars,content",
    }
    for kind, rows in log.rows.items():
        rows.sort(key=lambda x: x[0])
        with open(out / f"{kind}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers[kind].split(","))
            w.writerows(r for _, r in rows)

    with open(out / "resources.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["resource", "resource_type", "classification", "owner_department", "owner_team"])
        for name, (typ, cls, dept, team) in sorted(R.items()):
            w.writerow([name, typ, cls, dept, team])

    ldap = out / "LDAP"
    ldap.mkdir(exist_ok=True)
    m = date(START.year, START.month, 1)
    while m <= END:
        nxt = date(m.year + m.month // 12, m.month % 12 + 1, 1)
        with open(ldap / f"{m:%Y-%m}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["employee_name", "user_id", "email", "role", "business_unit", "functional_unit",
                        "department", "team", "supervisor"])
            for p in people:
                if p["joined"] >= nxt or (p["left"] and p["left"] < m):
                    continue
                w.writerow([p["name"], p["id"], p["email"], p["role"], "SandboxPay", p["dept"], p["dept"],
                            team_on(p, max(m, p["joined"])), p["supervisor"]["name"]])
        m = nxt

    ans = out / "answers"
    ans.mkdir(exist_ok=True)
    with open(ans / "scenarios.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "code", "name"])
        for s, (code, name) in SCENARIOS.items():
            w.writerow([s, code, name])
    with open(ans / "insiders.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["dataset", "scenario", "details", "user", "start", "end", "case_id", "role", "period"])
        for c in cases:
            events = sorted(log.answers.get(c["id"], []), key=lambda x: x[0])
            folder = ans / f"r{DATASET}-{c['scenario']}"
            folder.mkdir(exist_ok=True)
            for u in c["users"]:
                mine = [e for e in events if e[1][3] == u["id"]]
                if not mine:
                    continue
                name = f"r{DATASET}-{c['scenario']}-{u['id']}.csv"
                with open(folder / name, "w", newline="", encoding="utf-8") as g:
                    csv.writer(g).writerows(line for _, line in mine)
                w.writerow([DATASET, c["scenario"], name, u["id"], mine[0][0].strftime(FMT),
                            mine[-1][0].strftime(FMT), c["id"], u["role"], c["period"]])
    with open(ans / "ai_leakage_labels.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["prompt_id", "user", "tool", "purpose", "sensitive", "sensitive_types", "intent"])
        w.writerows(ctx["ai_labels"])
    with open(ans / "decoys.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kind", "user", "role", "from", "to", "description"])
        w.writerows(decoy_notes)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=None, help="output folder (default: data/fintech)")
    p.add_argument("--seed", type=int, default=11)
    a = p.parse_args()
    import config as C
    main(a.out or C.DEFAULT_DATA_DIR, a.seed)
