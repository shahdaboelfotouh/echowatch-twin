# ECHOWATCH: privacy and legal compliance

> **Status: checklist, not legal advice.** Employee monitoring is regulated, and the rules
> depend on the country, the sector (a fintech is supervised by its central bank) and the
> employment contracts. Before any pilot on real logs, this document must be reviewed and
> signed off by the company's legal counsel and Data Protection Officer (DPO). The laws
> named below are pointers for that review, not conclusions.

## 1. Which rules are likely to apply

| Rule | Why it matters here |
|---|---|
| **Egypt: Personal Data Protection Law No. 151 of 2020** and its executive regulations | Employee activity logs are personal data. The law covers lawful basis, notice, purpose limitation, security, retention, data-subject rights and cross-border transfers. |
| **Central Bank of Egypt** rules for licensed fintech / payment providers | Information-security, outsourcing and data-residency expectations. They may *require* some monitoring and also restrict where the data can go. |
| **Egyptian Labour Law** and the employment contract / internal regulations | Whether and how employees must be told about monitoring, and the disciplinary process an alert can feed into |
| **GDPR** (only if EU-based staff, or data about people in the EU, is processed) | Art. 6(1)(f) legitimate interest with a balancing test, Art. 35 DPIA (systematic monitoring of employees is a standard trigger), Art. 22 limits on solely automated decisions, Art. 88 employee data |
| ISO/IEC 27001 / 27701 (if the company is certified) | Monitoring has to be documented in the ISMS / PIMS |

## 2. What the system already does in a privacy-friendly way

- **Metadata only.** The twin reads timestamps, counts, PC names, recipient addresses, URLs
  (matched against keyword lists) and resource names. It never reads the **content** of
  emails, web pages, files or AI prompts (`build_features.py`). Content is for a separate
  component (Leakage Sentinel), which needs its own assessment.
- **Day-level counts.** A user-day is reduced to 23 numbers (37 for fintech) before any model
  sees it.
- **Unsupervised, no profiling on protected traits.** Labels are used only for evaluation.
  Peer groups are job roles and departments, never age, gender, religion, nationality or
  health.
- **Explanations.** Every alert says which behaviours were unusual and by how much, so an
  analyst, or the employee, can check it.
- **Synthetic data only so far.** No real person's data has been processed.

## 3. What must be in place before a pilot on real logs

| # | Requirement | Owner | Status |
|---|---|---|---|
| 1 | **DPIA / privacy impact assessment** covering purpose, necessity, proportionality, risks to employees and mitigations | DPO | ☐ |
| 2 | **Lawful basis** written down (e.g. legitimate interest in protecting customer data, or a legal/regulatory duty) with a balancing test | Legal | ☐ |
| 3 | **Employee notice**: what is monitored, why, how long it is kept, who sees it, how to object or ask questions. Updated contract / internal regulations where required. | HR + Legal | ☐ |
| 4 | **Purpose limitation**: alerts are used only for security investigations, never for productivity scoring or performance reviews | Management | ☐ |
| 5 | **Human in the loop**: an alert is a reason to *look*, not a finding. No disciplinary action on a score alone; the employee is heard before any decision. | Security + HR | ☐ |
| 6 | **Pseudonymisation**: analysts see a pseudonym and role until a case is escalated with a documented reason; re-identification is logged | Engineering | ☐ (to build) |
| 7 | **Access control and audit log** on features, twin profiles, alerts and models. Watching the watchers covers the "admin insider" gap in the attack model. | Security | ☐ |
| 8 | **Retention**: e.g. raw logs N days, features/twin 12 months (the baseline needs ~2 months), closed false-positive cases deleted after M days. Numbers set by Legal. | DPO | ☐ |
| 9 | **Data residency / transfers**: where the logs and models are stored and processed (cloud region, vendors) | Legal + IT | ☐ |
| 10 | **Data-subject rights**: process for access and correction requests, and an explanation of how the system works | DPO | ☐ |
| 11 | **Fairness monitoring**: alert rate per role, department and site each month. Look for groups flagged far more than others; if HR allows, also check protected traits in aggregate. | Security + HR | ☐ (`drift_monitor.csv` covers time, not groups) |
| 12 | **Accuracy disclosure**: decision-makers are told the false-alert rate (a confidence interval, not a single number) | Security | ☐ |
| 13 | **Works council / employee representatives** consulted where applicable | HR | ☐ |

## 4. Specific risks and mitigations

| Risk | Mitigation |
|---|---|
| A false alert damages someone's reputation | Pseudonyms until escalation, a need-to-know case team, no action on scores alone, false-positive cases deleted on schedule |
| Twin profiles reveal sensitive patterns (working hours suggesting health, religious practice or caring duties) | Restrict access to profiles. Hour features are used for deviation only, never reported as "typical hours" outside the case team. Consider removing hour features where the DPIA says they are disproportionate. |
| Function creep (using it to measure productivity) | Written purpose limitation (#4), audit of who queries what (#7) |
| Chilling effect / loss of trust | Clear notice, proportionality, published summary of how alerts are handled |
| New joiners and role changers get more alerts (they have no baseline yet) | v2 scores them against peers and restarts the baseline on a role change. Monitor their alert rate separately (#11). |
| The model is retrained on data that includes undetected theft | Retrain only on unflagged days, keep model versions, drift monitor |

## 5. Before publishing results

Results from CERT r4.2 and SandboxPay describe **synthetic** people. They must always be
labelled as such and never presented as real-world performance (see the main README).
