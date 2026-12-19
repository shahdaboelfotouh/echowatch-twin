# ECHOWATCH · Digital Twin on a simulated fintech company

This project tests the ECHOWATCH **Digital Twin** (proposal §4.1) and its temporal add-on (§4.2) on a **simulated fintech company**, the setting the team chose in *"Organization Options: Fintech vs Cybersecurity Company"*.

It is a copy of `echowatch_twin` (the CERT r4.2 project) with fintech data and fintech features added. **The CERT r4.2 results stay in `echowatch_twin` and are not affected by anything here.**

**In one sentence:** for every employee of a simulated payments company, the twin learns what a normal day looks like for *them* and for people in their role, including which systems and data they normally touch. It then scores each day by how far it drifts from that and explains why.

> **Analogy:** a refund officer who processes 7 refunds a day for random customers is normal. The same officer sending refunds to the same 3 accounts, always approved by the same supervisor within a minute, is not, even though every single click was "allowed".

---

## 1. Run it

```bash
pip install -r requirements.txt
python run_pipeline.py                      # simulates the company (~1 min) and runs the twin (~1.5 min)
python temporal.py --out-dir outputs/fintech
python combine.py --out-dir outputs/fintech
python scenario_report.py --out-dir outputs/fintech
```

- Results go to `outputs/fintech/`. Open `outputs/fintech/report.html` in a browser for the charts.
- The simulated data (about 350 MB) is written to `data/fintech/`. It is rebuilt automatically and is not committed to git.
- The simulator is deterministic: the same seed (`--seed 11`, the default) always gives the same company and the same results. To rebuild it, run `python run_pipeline.py --regenerate-sample`.

---

## 2. The simulated company: SandboxPay

`simulate_fintech.py` builds the company from the Fintech column of the options document.

| | |
|---|---|
| **Business** | Digital payments, wallets and lending, Cairo |
| **People** | 300 employees in 10 departments (options doc §2) |
| **Time** | 5 Jan – 31 Dec 2025. Egyptian work week: Sunday–Thursday, with Friday and Saturday as the weekend |
| **Domain** | `sandboxpay.example`. `.example` is a reserved domain, so it can never belong to a real company |

### Departments and roles

| Department | Roles (count) | Normal activity |
|---|---|---|
| Engineering | Backend developer (50), Mobile developer (22), QA (18), in the payments, wallet, lending and mobile teams | Own-team repos, staging, CI/CD |
| DevOps | DevOps engineer (10), DBA (4) | Cloud console, production DB (with change tickets), on-call |
| Operations | Transaction officer (22), Refund officer (18) | Back-office; **makers** of transfers and refunds |
| Approvals | Operations supervisor (10) | **Checkers**: approve transfers and refunds |
| Support | Support agent (62, morning and evening shifts), Team lead (8) | CRM tickets and customer profiles |
| Compliance | KYC analyst (14), Fraud analyst (10) | KYC documents, transaction monitoring |
| Finance | Accountant (12), Finance manager (4) | Ledger, settlements, reports; month-end close |
| Legal | Legal counsel (6) | Partner contracts, regulatory filings |
| HR | HR specialist (8) | Employee records, payroll |
| Management | Executive (6), Product manager (16) | Strategy, roadmaps |

Every resource has a classification from the options doc §3 (Public, Internal, Confidential or Restricted) and an owning team. The full catalogue is in `data/fintech/resources.csv`.

### What gets logged

| File | Contents |
|---|---|
| `logon.csv`, `device.csv`, `file.csv`, `email.csv`, `http.csv` | Same columns as CERT r4.2, so the existing pipeline reads them unchanged. `logon.csv` adds `channel` (office or VPN). |
| `access.csv` | Every access to a resource: app, resource, classification, action (view, query, clone, download, export ...), number of records, and ticket ID if any |
| `transactions.csv` | Maker-checker: who created each refund or transfer, who approved it, and how many seconds the approval took |
| `ai_prompts.csv` | Prompts sent to the internal or an external AI assistant, with the text. This is ready for the AI Leakage Sentinel (§4.4). |
| `LDAP/YYYY-MM.csv` | Monthly staff list: role, department, team, supervisor |
| `answers/` | Answer key, used **only for evaluation** (see below) |

### Insider scenarios (options doc §6 and §7)

Each scenario has one case in the training half of the year and one or two in the test half. The training cases are needed because `combine.py` chooses its method on training insiders only.

| # | Code | Scenario | Who | What happens |
|---|---|---|---|---|
| 1 | F-T1 | Pre-resignation code theft | Backend developer | Day 1 late-night VPN login → day 3 clones 8–15 other teams' repos in the evening → day 5 bulk download of build artifacts → day 7 creates archives → day 8 uploads to Google Drive → resigns 2 weeks later |
| 2 | F-T2 | Slow customer-data harvesting | Support agent | Week 1 slightly more profile views (with tickets) → weeks 2–4 a few profile views a day **without** tickets → week 3 exports 2,000–8,000 customers to Excel → week 4 emails a large file to a personal address |
| 3 | F-T3 | Database exfiltration | DBA | Day 1 queries customer and card tables without a change ticket → day 2 dumps both tables → day 4 copies the dump to USB |
| 4 | F-C1 | Maker-checker fraud | Refund officer + supervisor | For about 6 weeks, 1–3 extra refunds a day to 3 controlled accounts, always approved by the same supervisor within 15–75 seconds |
| 5 | F-C2 | Code + data combination | Payments developer + support agent | Over 3 weeks the developer clones payments repos and the agent harvests customer profiles; they email each other more; both finally send large files to the same outside "new venture" address |
| 6 | F-C3 | Group resignation | Developer + product manager + accountant | In the same week each collects files from their own area (some onto USB) and they email each other more; all three resign 1–2 weeks later |

- **Answer key:** `answers/insiders.csv` lists 22 insider users in 14 cases. The `case_id` column shows who worked together.
- **AI leakage ground truth:** `answers/ai_leakage_labels.csv` marks which prompts contain sensitive data and of what type. The examples come from the options doc §8: customer national ID, phone and card number; contract clauses; API keys in source code; payroll; KYC records.
- **Fake identifiers:** all national IDs, phone numbers, IBANs and card numbers are fake. Card numbers use the `4000 00` test range.

### Benign events that look suspicious (decoys)

These are listed in `answers/decoys.csv`. They are there so false alarms can be studied honestly.

- **DevOps on-call:** one engineer each week works 1–2 late nights with production DB queries (ticketed).
- **Month-end close:** Finance works late and exports reports on the last 3 working days of every month.
- **Support surge:** one outage week in October where every support agent handles about 60% more tickets.
- **One-off audit export:** two compliance analysts make a large, ticketed export for a regulator.
- **Team transfers:** 3 developers change team, so they legitimately start using new repos.
- **New laptops:** 8 developers re-clone all their team's repos in one day.
- **Normal resignations:** 6 people browse job sites for a few weeks and leave, without stealing anything.
- **New hires:** 8 people join mid-year.
- **Ordinary messiness:**
  - Workloads vary from day to day and drift over the year.
  - Some people often stay late.
  - About 15% of people sometimes forget ticket numbers.
  - About 2.5% of working days contain one odd-but-innocent action: staying late for a deadline, emailing a file to their own personal address, an ad-hoc export, a cloud share link, looking at another team's system, or using a USB stick for slides.

---

## 3. What the twin measures

All 23 CERT features are kept. Fintech adds 14 more, chosen to answer *"is it normal for this person to touch this?"* (options doc §5, Fintech column).

| Profile feature (options doc §5) | Twin features |
|---|---|
| Normal working hours | first and last activity hour, after-hours logons, emails and web |
| Frequently accessed resources | `resources_touched`, `new_resources` (first time this person ever touched it), `out_of_team_access` (owned by another team or department, from LDAP + `resources.csv`) |
| Typical file and data activity | `restricted_access`, `customer_records_viewed`, `no_ticket_restricted`, `log_records_exported`, `repo_clones`, USB and file copies |
| Normal application usage | `ai_prompts`, plus the apps in `access.csv` |
| Communication patterns | emails, recipients, external recipients, attachments |
| Common devices and locations | `vpn_logons`, PCs used, logons on someone else's PC |
| Role and organisational context | peer deviation against the same LDAP role; team from the monthly LDAP |
| Maker-checker (Fintech-specific) | `txns_created`, `repeat_beneficiary_txns`, `approvals_given`, `fast_approvals` (under 2 minutes) |

The twin, the models, the temporal detectors and the split-budget combination are **unchanged** from `echowatch_twin`. They use the same settings in `config.py` as the CERT r4.2 run, none of them tuned on this data. The only fintech-specific settings are:
- the feature list above;
- `FAST_APPROVAL_SECS = 120` and `REPEAT_BENEFICIARY_DAYS = 30`;
- four fintech rules added to the rule-based baseline: Restricted access without a ticket, and exports, clones or fast approvals above the 99th percentile.

---

## 4. Results

**Data:**
- 300 users, 73,001 user-days.
- **Train** up to 11 Jul 2025: 33,775 user-days, 10 insiders.
- **Test:** 34,726 user-days, of which 128 are malicious, from 12 insiders.

**Budget:** an analyst reviews the top 1% of test days, which is 348 alerts.

### Headline: test period, 12 insiders

| Method | ROC-AUC | Avg precision | Recall @1% | Insiders caught |
|---|---|---|---|---|
| **ECHOWATCH twin (IF + AE)** | 0.853 | 0.060 | 0.188 | **10 / 12** |
| Twin + autoencoder only | 0.848 | 0.085 | **0.312** | **11 / 12** |
| Twin + Isolation Forest only | 0.839 | 0.033 | 0.133 | 10 / 12 |
| Temporal A: unusual-day count | 0.810 | 0.096 | 0.305 | 7 / 12 |
| **Twin + A, split budget** (chosen on train) | **0.880** | **0.117** | 0.273 | **10 / 12** |
| Baseline: global Isolation Forest (no twin) | 0.800 | 0.024 | 0.148 | 10 / 12 |
| Baseline: rule-based | 0.730 | 0.013 | 0.062 | 5 / 12 |

- **Split budget over 50 tie-break seeds:** 10 / 12 insiders for every seed; recall 0.273–0.320, median 0.297.
- **How the combination was chosen** (`combo_choice.json`): on train only, split budget caught 9 / 10 with recall 0.289 and user dedup caught 9 / 10 with recall 0.103, so split budget was chosen by the rule fixed in advance.

### By scenario: insiders caught at the 1% budget

| Method | F-T1 code theft | F-T2 data harvesting | F-T3 DB exfiltration | F-C1 maker-checker | F-C2 code + data | F-C3 group resignation | All |
|---|---|---|---|---|---|---|---|
| **Twin (IF + AE)** | 2/2 | 2/2 | 1/1 | 1/2 | 1/2 | **3/3** | 10/12 |
| Temporal A | 2/2 | 2/2 | 0/1 | 1/2 | 1/2 | 1/3 | 7/12 |
| **Twin + A, split budget** | 2/2 | 2/2 | 1/1 | **2/2** | 1/2 | 2/3 | 10/12 |
| Global IF (no twin) | 2/2 | 1/2 | 1/1 | 2/2 | 2/2 | 2/3 | 10/12 |
| Rule-based | 0/2 | 2/2 | 1/1 | 1/2 | 1/2 | 0/3 | 5/12 |

Average precision by scenario:

| Method | F-T1 | F-T2 | F-T3 | F-C1 | F-C2 | F-C3 | All |
|---|---|---|---|---|---|---|---|
| **Twin (IF + AE)** | **0.215** | 0.017 | 0.013 | 0.007 | 0.006 | **0.020** | 0.060 |
| Temporal A | 0.004 | **0.180** | 0.000 | **0.022** | 0.003 | 0.003 | 0.096 |
| **Twin + A, split budget** | 0.176 | 0.137 | 0.007 | 0.015 | 0.005 | 0.013 | **0.117** |
| Global IF (no twin) | 0.011 | 0.002 | 0.007 | 0.010 | 0.004 | 0.010 | 0.024 |
| Rule-based | 0.001 | 0.004 | 0.002 | 0.009 | 0.001 | 0.000 | 0.013 |

### What this shows

1. **The twin's per-person view is what makes the ranking useful.**
   - Global Isolation Forest also touches 10 / 12 insiders at least once.
   - But the twin ranks malicious days much higher: average precision is 0.060 against 0.024 (2.5×), and 0.117 with the temporal combination (about 5×).
   - Fixed rules catch only 5 / 12.
2. **The same pattern as CERT r4.2 appears again:**
   - The twin is strongest on loud, short attacks: F-T1 code theft (AP 0.215) and F-T3 database dump.
   - Temporal method A is strongest on the slow one: F-T2 harvesting (AP 0.180 against 0.017).
   - The split budget keeps both strengths.
3. **Collusion is the weak spot, as the proposal expects.** The two test insiders the twin misses are both colluders:
   - **F-C1 checker:** each fraud approval adds only a few fast approvals to a supervisor's normal 30+ approvals a day.
   - **F-C2 developer:** clones of his own team's repos are normal for him.

   Each one looks only slightly odd alone. The signal is in the *pair*: the same maker → same checker → same beneficiaries, or two people suddenly emailing each other and the same outside address. This is exactly what the **Collusion Graph (§4.3)** is for, and a strong argument for it in the thesis.
4. **False alarms are mostly the decoys.** About 93% of the 348 twin alerts are benign days. The main sources are:
   - large exports (month-end and audit);
   - after-hours work (on-call and late workers);
   - DevOps on-call nights touching customer tables.

   This is the case the proposal's response engine handles with **Allow + Alert**: unusual but authorised.

### Honest limits (for the report and the defence)

- **It's simulated data.** The attacks follow the options doc closely, so they are probably easier to spot than real ones. Report these numbers next to the CERT r4.2 results, never instead of them, as the proposal requires (§10: synthetic data "clearly separated from real-world observations").
- **Very few insiders.** With 12 test insiders, one insider is 8 percentage points. Treat per-scenario results as indicative only.
- **The simulator was adjusted once after a first run, before these results.**
  - In the first version, normal behaviour was too regular: everyone did exactly the same amount every day, nobody ever cloned a repo, nobody forgot a ticket, and no customer was ever refunded twice. As a result, every insider landed in the top 1% (12 / 12), which is not believable.
  - Realistic messiness was added to **normal** behaviour (section 2, decoys). The F-T2 and F-C2 harvesting was made slightly quieter (fewer untracked profile views a day), to match "slow" in the options doc.
  - **No detector setting was changed.** The table above is the first run after that adjustment.

---

## 5. Files

```
simulate_fintech.py       the simulated fintech company (SandboxPay) + answer key
config.py                 all settings (fintech features, Egyptian weekend, scenario list)
cert_io.py                CSV reading helpers
build_features.py         step 1 - logs -> user-day features (incl. access, transactions, AI use)
labels.py                 step 2 - answer key -> evaluation labels
baseline.py               step 3 - the Digital Twin
models.py                 step 4 - Isolation Forest, autoencoder, baselines
explain.py                step 5a - explained alerts (JSON)
evaluate.py               step 5b - metrics + report.html
temporal.py               temporal detectors on the twin's daily scores
combine.py                twin + method A, chosen on the train period
scenario_report.py        per-scenario metrics, missed insiders
validate.py               train-period-only experiments
run_pipeline.py           runs steps 0-5
```

## 6. Next steps

- **Collusion Graph (§4.3):** build a graph of maker → checker → beneficiary and person → person email links from `transactions.csv` and `email.csv`. Test it on F-C1, F-C2 and F-C3, which the twin finds hardest.
- **AI Leakage Sentinel (§4.4):** `ai_prompts.csv` + `answers/ai_leakage_labels.csv` are ready (789 sensitive prompts among about 65,000).
- **Red Agent (§6):** make the F-scenarios quieter step by step (fewer records a day, spread over more weeks) and measure how detection drops.
- **Risk Fusion / Response (§5):** combine `alerts.jsonl` with policy checks. For example, Restricted export without a ticket → Block + Alert; a highly unusual but ticketed export → Allow + Alert.
