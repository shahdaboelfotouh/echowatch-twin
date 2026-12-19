# ECHOWATCH: attack model

This document states what the Digital Twin assumes about the insider it is trying to catch:
what they know, what they can do, and which attacks are **out of scope**. Without it, a result
such as "10 of 12 insiders caught" has no meaning, because it doesn't say against whom.

The measured behaviour of each mechanism against these attackers is in
`outputs/stress/<dataset>/evasion_results.csv` (built by `stress_tests.py`). The numbers are
summarised in [`V2_IMPROVEMENTS.md`](V2_IMPROVEMENTS.md).

---

## 1. Who the attacker is

An employee or contractor with **legitimate credentials and legitimate access** who misuses
them: data theft before leaving, sabotage, fraud (fintech: maker-checker abuse), or espionage.
They are not an outside attacker who stole a password (that is the job of other ECHOWATCH
components and the SOC).

## 2. What the attacker knows (knowledge levels)

We assume the system design is **public** (Kerckhoffs's principle). The documentation and code
are in a repository, and staff are told that monitoring exists (see the privacy document). The
evaluation therefore covers the strongest level, K3.

| Level | Knows | Realistic for |
|---|---|---|
| K0 | Nothing about monitoring | Most real insiders, and all of the CERT r4.2 / SandboxPay scenarios |
| K1 | That activity is monitored | Everyone, after the required employee notice |
| K2 | The feature list (what is counted) | Anyone who read the documentation |
| **K3** | The feature list, the 3-spread "unusual" and 8-spread "guard" thresholds, and roughly **their own** median and spread | An insider in IT/security, or anyone with the code. **This is the attacker in the stress tests.** |

K3 does **not** include the fitted models, other users' baselines or the live alert queue.
Those stay with the security team, and access to them is logged (see the privacy document).

## 3. What the attacker can do (in scope)

| Capability | Example | What ECHOWATCH does about it | Measured in |
|---|---|---|---|
| Use their **own account** on their own or a shared PC | Copy files to USB, upload to a personal cloud, email to self, bulk-export customer records, clone repos | Self and peer deviations (twin), first-time / rare-event scoring (Poisson), temporal methods A and C | real insiders; `loud`, `first_time` profiles |
| **Pace** the theft to stay under the 3-spread line every day | 20 working days, each just below 3 spreads | **Method C (volume):** the total over 20 days vs the user's rate **before** that window. Each day is mild but the sum is not. | `under_threshold` profile |
| **Ramp up slowly** so the 40-day baseline absorbs the theft | 40 days rising from 0.25 to ~6 spreads | Method C's anchor ends 20 days before today, so the ramp cannot raise its own expectation. Method A counts many mildly unusual days. | `ramp` profile |
| Act on **weekends / after hours** | Exfiltrate on Friday or Saturday (SandboxPay) | Separate weekend baselines (own, then peers). After-hours counts are features. | real insiders |
| Use channels they **normally use** for work | A support agent viewing customer records, a developer cloning repos | Volume vs their own anchored rate, peer comparison, resource-level "first time touching this" features (fintech) | `under_threshold`, `ramp` |
| **Poison** the baseline with a slow build-up | See ramp | Poisoning guard (days > 8 spreads stay out of the baseline). Rebaselining is **refused** whenever a sensitive feature is involved. | `ramp` |

## 4. Out of scope: known blind spots

These are **not** handled, and the results must not be read as if they were.

| Attack | Why it is out of scope today | What would be needed |
|---|---|---|
| **Logging in as a colleague** (shared or stolen password, unlocked PC) | The activity is attributed to the colleague. It is only visible if *their* behaviour deviates. `other_pc_logons` sees the PC, not the person. | Device-to-person binding (badge + logon), impossible-travel checks, alerts on concurrent sessions |
| **Collusion** (theft split between several people, each under every threshold) | The twin scores one person at a time. The fintech F-C3 "group resignation" scenario is only partly caught. | Team- and graph-level aggregation: shared recipients, the same files, synchronised timing |
| **Channels that are not logged** | Phone camera, printing (not in the data), personal devices, encrypted content, verbal disclosure | Print and DLP logs, mobile device management; some will always be invisible |
| An attacker **slower than the volume anchor** (months) | The anchor is the 60 days before the 20-day window, so a theft spread over many months at a tiny daily rate is absorbed | A long-term anchor (e.g. a frozen baseline from hiring or from last year) and periodic review of rising baselines |
| **K4: knows the live models / other users' baselines** | Could find the exact blind spot of the current models | Keep models and the queue access-controlled; retraining also moves the target |
| **Admins who can alter logs or the pipeline** | Log integrity is assumed | Write-once log storage, separation of duties, monitoring of the monitoring team |
| An insider **already malicious during the training period** | Their behaviour is learned as "normal" for them | Peer comparison partly covers this; so does a training period that is reviewed and checked against known incidents |

## 5. Residual risk: how slow is "undetectable"?

The volume detector flags a channel when the 20-day total exceeds the expected total by
several standard deviations. For a user whose usual daily count on a channel has standard
deviation *σ*, an extra *e* events every working day gives a z of about
`e · √20 / σ`. To stay below z = 3, the attacker must keep `e < 0.67 σ` per day. That caps
theft for a typical sparse channel (σ ≈ 0.5) at about one extra event every three days,
**and** it must not ramp faster than the 60-day anchor moves. This is a real ceiling, not
zero. Combined with first-time scoring, it raises the effort and time an insider needs. It
does not make theft impossible.

## 6. Review

This model is reviewed whenever a feature, threshold or log source changes, and after every
real incident (was the attacker inside these assumptions?).
