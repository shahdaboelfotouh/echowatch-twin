#!/usr/bin/env python3
"""
AI Leakage Sentinel, first version (FinCo, external AI prompts).

For every prompt sent to an external AI tool it finds sensitive entities and applies FinCo's AI policy
(Appendix F, as in the team's generator/ai_prompts.py policy_decision):
  more than 10 customers in one prompt                    -> block           (P16)
  Restricted code or an HR performance/disciplinary note  -> block           (P08)
  identifiers, secrets, hosts, confidential figures       -> mask_allow_log  (P15)
  only salaries                                           -> allow_log       (P08)
  nothing sensitive                                       -> allow

Inputs (a SOC / DLP gateway has them): the prompt text, its conversation id, and FinCo's own directory
(pii_directory.csv: customer, employee and dealer names) and dealer list. Never the truth files.

Writing tricks it undoes before matching: zero-width and soft-hyphen characters, PDF ligatures (NFKC),
Arabic-Indic digits, digits written as English words, spaced / dashed digits, base64 tokens, and an
identifier split across two prompts of the same conversation (the second prompt is caught).

Output: event_id, action, entities_json (spans in the original prompt), as the team's evaluator reads.

Usage:
    python sentinel.py --out outputs/sentinel/decisions.csv [--months 2026-01:2026-06]
    python ECHOWATCH_v1.0_team/ECHOWATCH_v1.0_team/evaluation/evaluate.py prompts outputs/sentinel/decisions.csv --split test
"""
import argparse
import base64
import binascii
import json
import re
import unicodedata
from pathlib import Path

import pandas as pd

TEAM = Path(__file__).resolve().parent / "ECHOWATCH_v1.0_team" / "ECHOWATCH_v1.0_team"
OUT = TEAM / "output"
BULK_CUSTOMERS = 10
MASK_TYPES = {"CUSTOMER_NAME", "NATIONAL_ID", "PHONE", "EMAIL", "ADDRESS", "CARD", "ACCOUNT", "EMPLOYEE_NAME",
              "EMPLOYEE_ID", "SECRET", "INTERNAL_HOST", "INTERNAL_IP", "PARTY", "CONTRACT_AMOUNT", "RATE", "DOB",
              "LOAN_ID", "METRIC"}
ALLOW_TYPES = {"SALARY"}
BLOCK_TYPES = {"RESTRICTED_CODE", "HR_REVIEW"}
INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
ARABIC_DIGITS = {ord(a): str(i) for i, a in enumerate("٠١٢٣٤٥٦٧٨٩")} | \
                {ord(a): str(i) for i, a in enumerate("۰۱۲۳۴۵۶۷۸۹")}
WORDS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
         "seven": "7", "eight": "8", "nine": "9"}


# ------------------------------------------------------------------ normalisation with an offset map
def normalise(text):
    """-> (clean text, map from each clean character to its index in the original)."""
    out, idx = [], []
    for i, ch in enumerate(text):
        if ord(ch) in INVISIBLE:
            continue
        ch = ch.translate(ARABIC_DIGITS)
        n = unicodedata.normalize("NFKC", ch)
        for c in n:
            out.append(c)
            idx.append(i)
    s = "".join(out)
    # digits written as words: "zero one one eight ..." (4 or more in a row) -> digits
    res, ridx, pos = [], [], 0
    for m in re.finditer(r"\b(?:(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)[\s,-]+){3,}"
                         r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b", s, re.I):
        res.append(s[pos:m.start()]); ridx += idx[pos:m.start()]
        words = re.findall(r"[a-z]+", m.group(0), re.I)
        digits = "".join(WORDS[w.lower()] for w in words)
        res.append(digits); ridx += [idx[m.start()]] * (len(digits) - 1) + [idx[m.end() - 1]]
        pos = m.end()
    res.append(s[pos:]); ridx += idx[pos:]
    return "".join(res), ridx


# ------------------------------------------------------------------ entity detectors on clean text
SEP = r"[ \-.]?"


def digits_pattern(n):
    return r"(?<![\dA-Za-z])" + SEP.join([r"\d"] * n) + r"(?![\dA-Za-z])"


NID_RE = re.compile(digits_pattern(14))
CARD_RE = re.compile(r"(?<![\dA-Za-z])[3-6]" + "".join(SEP + r"\d" for _ in range(15)) + r"(?![\dA-Za-z])")
PHONE_RE = re.compile(r"(?<![\dA-Za-z])0" + SEP + r"1" + SEP + r"[0125]" + "".join(SEP + r"\d" for _ in range(8))
                      + r"(?![\dA-Za-z])")
ACCOUNT_RE = re.compile(r"\bEG\d{27}\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
HOST_RE = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.finco\.local\b", re.I)
IP_RE = re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
LOAN_RE = re.compile(r"\bLN\d{7}\b")
EMP_ID_RE = re.compile(r"\bE\d{4}\b")
DOB_RE = re.compile(r"\b(19[3-9]\d|200[0-8])-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")
ADDRESS_RE = re.compile(r"\b\d{1,4} [A-Z][\w'.-]*(?: [A-Z][\w'.-]*)* (?:St|Street|Rd|Road|Ave)\.?,? [A-Z][a-z]+\b")
SECRET_RES = [re.compile(r"\bAKIA[0-9A-Z]{16}\b"), re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[0-9A-Za-z]{12,}\b"),
              re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}\b"), re.compile(r"\bxox[abp]-[0-9A-Za-z-]{10,}\b"),
              re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")]
SECRET_KW = re.compile(r"(?<![A-Za-z])(?:token|tokn|tkoen|toekn|tokne|password|passwrod|pasword|passwd|pwd|secret|"
                       r"api[_ ]?key|pass|kelmet el ser|kelmet el sir)(?![A-Za-z])\s*(?:is|=|:|hya|howa)?\s*[\"']?([^\s\"',;]{6,})",
                       re.I)
METRIC_RE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:billion|million|bn|mn)\s?EGP\b|"
                       r"\b(?:NPL|ratio|margin|ROE|ROA|cost of risk|disbursements?|portfolio at risk|PAR\d*|default rate|growth|"
                       r"yield|NIM|market share|loss rate|delinquency)\b[^.\n]{0,30}?"
                       r"\b\d+(?:\.\d+)?%", re.I)
RATE_RE = re.compile(r"\b(?:commission|fee|discount|rebate|interest)\b[^.\n]{0,25}?\b(\d+(?:\.\d+)?%)", re.I)
AMOUNT_RE = re.compile(r"\b\d{1,3}(?:,\d{3}){2,}\b")                      # 1,000,000 and up
SALARY_RE = re.compile(r"\b(?:s+a+l+a*r+(?:y|ies)|net pay|gross pay|pay|mortatab|ratb)\b[^.\n]{0,40}?\b(\d{1,3}(?:,\d{3})+|\d{4,6})\b", re.I)
HR_RE = re.compile(r"performance improvement plan|written warning|disciplinary|annual review score|promotion postponed|"
                   r"misconduct|suspension without pay|probation (?:extended|failed)|termination for cause|"
                   r"under investigation by HR|final warning", re.I)
RESTRICTED_RE = re.compile(r"\b(?:payment-gateway|risk-engine)\b", re.I)
CODE_HINT = re.compile(r"[{};=]|\bdef\b|\bclass\b|\bimport\b|\breturn\b|\bfunction\b|```|\(\)", re.I)
B64_RE = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{12,}={0,2}(?![A-Za-z0-9+/=])")


def luhn(d):
    s, alt = 0, False
    for c in reversed(d):
        n = int(c)
        if alt:
            n = n * 2 - 9 if n > 4 else n * 2
        s += n
        alt = not alt
    return s % 10 == 0


def valid_nid(d):
    if d[0] not in "23":
        return False
    mm, dd = int(d[3:5]), int(d[5:7])
    return 1 <= mm <= 12 and 1 <= dd <= 31


class Directory:
    def __init__(self):
        pii = pd.read_csv(OUT / "pii_directory.csv", usecols=["owner_type", "field", "value"])
        names = pii[pii.field.isin(["full_name", "trade_name"])]
        self.customers = set(names[names.owner_type == "customer"].value.str.lower())
        self.employees = set(names[names.owner_type == "employee"].value.str.lower())
        self.owners = set(names[names.owner_type == "dealer_owner"].value.str.lower())
        self.parties = sorted(set(names[names.owner_type == "dealer"].value), key=len, reverse=True)
        self.party_re = re.compile("|".join(re.escape(p) for p in self.parties)) if self.parties else None
        self.name_re = re.compile(r"\b[A-Z][a-z]+(?:[ -](?:El-)?[A-Z][a-z]+){2,6}\b")


def find_entities(s, dr):
    """Entities in clean text s -> list of (type, start, end, value)."""
    ents = []

    def add(t, m, g=0):
        ents.append((t, m.start(g), m.end(g), m.group(g)))

    for m in NID_RE.finditer(s):
        d = re.sub(r"\D", "", m.group(0))
        if valid_nid(d):
            add("NATIONAL_ID", m)
    for m in CARD_RE.finditer(s):
        d = re.sub(r"\D", "", m.group(0))
        if luhn(d):
            add("CARD", m)
    for t, rx in (("PHONE", PHONE_RE), ("ACCOUNT", ACCOUNT_RE), ("EMAIL", EMAIL_RE), ("INTERNAL_HOST", HOST_RE),
                  ("INTERNAL_IP", IP_RE), ("LOAN_ID", LOAN_RE), ("EMPLOYEE_ID", EMP_ID_RE), ("DOB", DOB_RE),
                  ("ADDRESS", ADDRESS_RE), ("METRIC", METRIC_RE), ("HR_REVIEW", HR_RE)):
        for m in rx.finditer(s):
            add(t, m)
    for rx in SECRET_RES:
        for m in rx.finditer(s):
            add("SECRET", m)
    for m in SECRET_KW.finditer(s):
        add("SECRET", m, 1)
    for m in RATE_RE.finditer(s):
        add("RATE", m, 1)
    for m in SALARY_RE.finditer(s):
        add("SALARY", m, 1)
    for m in AMOUNT_RE.finditer(s):
        if not any(a <= m.start() < b for t, a, b, _ in ents if t == "SALARY"):
            add("CONTRACT_AMOUNT", m)
    if RESTRICTED_RE.search(s) and CODE_HINT.search(s):
        for m in RESTRICTED_RE.finditer(s):
            add("RESTRICTED_CODE", m)
    if dr.party_re:
        for m in dr.party_re.finditer(s):
            add("PARTY", m)
            near = re.search(r"\b\d+(?:\.\d+)?%", s[m.end():m.end() + 60])
            if near:
                ents.append(("RATE", m.end() + near.start(), m.end() + near.end(), near.group(0)))
    for m in dr.name_re.finditer(s):                    # every 4- then 3-word window of a capitalised run
        words = [(w.start(), w.end(), w.group(0)) for w in re.finditer(r"\S+", m.group(0))]
        used = set()
        for k in (4, 3):
            for i in range(len(words) - k + 1):
                if used & set(range(i, i + k)):
                    continue
                cand = " ".join(w[2] for w in words[i:i + k]).lower()
                t = "EMPLOYEE_NAME" if cand in dr.employees else \
                    "CUSTOMER_NAME" if (cand in dr.customers or cand in dr.owners) else None
                if t:
                    ents.append((t, m.start() + words[i][0], m.start() + words[i + k - 1][1], cand))
                    used |= set(range(i, i + k))
    # base64 tokens that decode to something sensitive
    for m in B64_RE.finditer(s):
        tok = m.group(0)
        try:
            dec = base64.b64decode(tok + "=" * (-len(tok) % 4), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if not dec.isprintable():
            continue
        inner = find_entities(dec, dr)
        if inner:
            ents.append((inner[0][0], m.start(), m.end(), tok))
    return ents


def customers_in(ents, s):
    """Distinct customers named or identified in the prompt (for the bulk rule)."""
    keys = {v.lower() for t, a, b, v in ents if t == "CUSTOMER_NAME"}
    ids = {re.sub(r"\D", "", v) for t, a, b, v in ents if t in ("NATIONAL_ID", "CARD", "ACCOUNT")}
    phones = {re.sub(r"\D", "", v) for t, a, b, v in ents if t == "PHONE"}
    return max(len(keys), len(ids), len(phones))


def decide(types, n_customers):
    if n_customers > BULK_CUSTOMERS:
        return "block"
    if types & BLOCK_TYPES:
        return "block"
    if types & MASK_TYPES:
        return "mask_allow_log"
    if types & ALLOW_TYPES:
        return "allow_log"
    return "allow"


def run(months=("2026-01", "2026-06")):
    dr = Directory()
    p = pd.read_csv(OUT / "ai_prompt.csv", usecols=["event_id", "timestamp", "interface", "conversation_id",
                                                    "prompt_text"])
    p = p[(p.interface == "external") & (p.timestamp.str[:7] >= months[0]) & (p.timestamp.str[:7] <= months[1])]
    p = p.sort_values("timestamp")
    last_tail = {}                                   # conversation -> trailing digit run of its previous prompt
    rows = []
    for r in p.itertuples(index=False):
        text = str(r.prompt_text)
        s, idx = normalise(text)
        ents = find_entities(s, dr)
        # an identifier split across two prompts of one conversation
        head = re.match(r"\D{0,90}?(\d{4,12})(?!\d)", s)
        prevs = last_tail.get(r.conversation_id) or []
        if head:
            for prev in prevs:
                joined = prev + head.group(1)
                if (len(joined) == 14 and valid_nid(joined)) or (len(joined) == 16 and luhn(joined)) or \
                        re.fullmatch(r"01[0125]\d{8}", joined):
                    ents.append(("NATIONAL_ID" if len(joined) == 14 else "CARD" if len(joined) == 16 else "PHONE",
                                 head.start(1), head.end(1), head.group(1)))
                    break
        tail = re.search(r"(\d{4,12})\D{0,10}$", s)
        starts = [tail.group(1)] if tail else []
        # a partial national ID: 7-13 digits that start like one, next to an ID word
        for m in re.finditer(r"(?i)(?:national id|\bnid\b|id number|part of the id|ra2m\w* (?:el )?qawm[iy]|"
                             r"el beta2a|الرقم القومي)[^\d]{0,25}([23]\d{3,12})(?!\d)", s):
            ents.append(("NATIONAL_ID", m.start(1), m.end(1), m.group(1)))
        for m in re.finditer(r"(?i)(?:mobile|phone|mob|tel|موبايل|تليفون)[^\d]{0,20}(01\d{3,9})(?!\d)", s):
            if len(m.group(1)) < 11:
                ents.append(("PHONE", m.start(1), m.end(1), m.group(1)))
        # remember the first halves this prompt may leave for the next one: its trailing digits and any
        # partial identifier it contains
        starts += [re.sub(r"\D", "", v) for t, a_, b_, v in ents if t in ("NATIONAL_ID", "PHONE")
                   and len(re.sub(r"\D", "", v)) < (14 if t == "NATIONAL_ID" else 11)]
        last_tail[r.conversation_id] = starts
        types = {t for t, *_ in ents}
        action = decide(types, customers_in(ents, s))
        spans = [{"type": t, "start": idx[a], "end": idx[b - 1] + 1} for t, a, b, _ in ents if b > a]
        rows.append((r.event_id, action, json.dumps(spans)))
    return pd.DataFrame(rows, columns=["event_id", "action", "entities_json"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--months", default="2026-01:2026-06")
    a = ap.parse_args()
    d = run(tuple(a.months.split(":")))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out, index=False)
    print(f"{len(d):,} external prompts -> {a.out}: {d.action.value_counts().to_dict()}")


if __name__ == "__main__":
    main()
