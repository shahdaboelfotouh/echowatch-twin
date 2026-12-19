# ECHOWATCH v2: improvements after the design review, and what they actually did

All datasets here are **synthetic** (CERT r4.2, SandboxPay, the CERT-format sample). These are results of
experiments with the mechanism, not field performance. Alert budget: top 1% of the period's user-days.
Intervals are user-level bootstrap 95% CIs (1000 resamples, `compare.py`).

## 1. Recommendation

| Configuration | Switches | Verdict |
|---|---|---|
| v1 | (none; `three_way_split` for a fair comparison) | Baseline |
| **v2-lite** | `three_way_split, sparse_poisson, volume, rebaseline` (`--improvements lite`) | **Recommended.** Reaches more insiders on r4.2 and fewer false alerts after an announced role change, at a small cost in average precision |
| v2 (all) | v2-lite + `peer_fallback` + `retrain` | **Not recommended yet.** Worse on SandboxPay, and no better than v2-lite on r4.2 |

```bash
python run_pipeline.py --dataset fintech --improvements lite --all-steps --out-dir outputs/fintech_v2lite
```

Every switch is **off by default**, so v1 reproduces exactly.

## 2. Protocol (the order things were done in)

1. All six improvements were built and debugged on the CERT **sample** only. Three fixes were made there (see
   `config.py` and `docs/updates.pdf`, section 3).
2. v1 and v2 were run on **SandboxPay**. Its validation period has **no insiders** (0/0), so nothing could be
   chosen on it, and v2 was clearly worse on test.
3. An ablation on SandboxPay pointed to `peer_fallback` (seen on the train period) and `retrain` (seen
   **only on the test period**, so it is not a clean result). **v2-lite** was defined and written down in
   `outputs/v2_lite_decision.md` **before any CERT r4.2 v2 result was read**.
4. v1, v2 and v2-lite were run on **CERT r4.2** and compared on validation first, then on test.
5. Stress tests (evasion, role change) were run on SandboxPay for all three variants.

## 3. CERT r4.2 (independent check of the v2-lite decision)

Twin = Isolation Forest + autoencoder on the twin's deviations. The combined queue is the one chosen on
validation: `twin + A split` for v1, `twin + A + C split3` for v2 and v2-lite.

| Period | Variant | Twin: insiders | Twin: AP (CI) | Chosen queue: insiders (CI) | Chosen queue: AP (CI) |
|---|---|---|---|---|---|
| val | v1 | 22/37 | 0.069 (0.045-0.110) | 29/37 (0.66-0.92) | 0.229 (0.123-0.340) |
| val | v2 | 22/38 | 0.052 (0.033-0.091) | 32/38 (0.72-0.96) | 0.134 (0.057-0.253) |
| val | v2-lite | 24/37 | 0.075 (0.047-0.119) | 31/37 (0.70-0.95) | 0.156 (0.072-0.282) |
| test | v1 | 13/28 | 0.018 (0.011-0.031) | 21/28 (0.59-0.90) | 0.079 (0.039-0.145) |
| test | v2 | 16/28 | 0.015 (0.009-0.029) | 23/28 (0.67-0.96) | 0.044 (0.023-0.085) |
| test | **v2-lite** | 16/28 | 0.020 (0.011-0.035) | **26/28** (0.82-1.00) | 0.054 (0.029-0.103) |

(Insider counts differ slightly between variants on validation because the warm-up rule removes a few
different user-days.)

Paired differences, chosen queue, **v2-lite − v1**:

| Period | Share of insiders reached | Average precision |
|---|---|---|
| val | +0.051 (−0.093 to +0.200) | **−0.070 (−0.147 to −0.001)** |
| test | **+0.175 (0.000 to +0.350)** | −0.025 (−0.066 to +0.009) |

**Reading:** v2-lite puts at least one day of **more insiders** into the queue (26 vs 21 of 28 on test), but
ranks their days a little **lower** on average (AP). Neither interval clearly excludes zero on both
periods. This is a trade-off, not a free win: more people reached, slightly less precision per alert slot.

**Scenario 1** (the scenario v1 found hardest: after-hours USB + leak site, often first-time behaviour). The
twin alone catches **10/11** on test under v2-lite vs **7/11** under v1, and the median best rank improves from 416
to 357 (k = 1186). On validation, both catch 14/14. This is what Poisson scoring of first-time events was meant
to do. With 11 people it is suggestive, not conclusive.

## 4. SandboxPay

| Variant | Twin: insiders (test) | Twin: AP (CI) | Chosen queue | Chosen: insiders | Chosen: AP (CI) |
|---|---|---|---|---|---|
| v1 | 12/12 | 0.090 (0.041-0.173) | twin + A split | 11/12 | 0.188 (0.082-0.297) |
| v2 | 8/12 | 0.056 (0.022-0.108) | twin + A split* | 8/12 | 0.088 (0.028-0.184) |
| v2-lite | 11/12 | 0.089 (0.042-0.185) | twin + A split* | 11/12 | 0.196 (0.088-0.300) |

\* The validation period has no insiders, so the tie-break rule picks `split`. `split3` would have given
v2 10/12 and v2-lite 11/12.

Paired, test, chosen queue: **v2 − v1** AP −0.095 (−0.172 to −0.020), clearly worse. **v2-lite − v1** AP
+0.009 (−0.020 to +0.043), no difference. SandboxPay is **not** independent evidence for v2-lite, because
v2-lite was partly defined from its test period.

**Ablation** (v2 with one switch off, twin alone):

| Switched off | Train: insiders · AP | Test: insiders · AP |
|---|---|---|
| (none: v2) | 10/10 · 0.047 | 8/12 · 0.056 |
| peer_fallback | 10/10 · **0.077** | 9/12 · 0.057 |
| retrain | 10/10 · 0.047 | **11/12 · 0.076** |
| sparse_poisson | 9/10 · 0.050 | 8/12 · 0.062 |
| rebaseline | 10/10 · 0.047 | 8/12 · 0.056 |
| volume | 10/10 · 0.047 | 8/12 · 0.056 |
| v1 (reference) | 9/10 · 0.082 | 12/12 · 0.090 |

`volume` is not an input to the twin, so it cannot change the twin's numbers. `rebaseline` triggered for too
few users to matter here. **Likely reasons** (not proven):
- `peer_fallback` mixes roles in small groups and blurs the peer signal.
- `retrain` fits later models on recent "unflagged" days. Those can include an insider's milder days, which then
  look normal (a poisoning effect the threat model already names).

## 5. Stress tests (SandboxPay, `stress_tests.py`)

Synthetic behaviour injected into benign users' **test-period** days. The attacker knows the features, the
thresholds and their own baseline (K3 in `THREAT_MODEL.md`). 10 attackers per profile, each profile in its
own run. Exfiltration channels: USB connects, file copies, customer records viewed.

**Attackers caught** (at least one attack day in the 1% queue):

| Profile | v1 twin | v1 twin+A | v2 twin | v2 twin+A+C | v2-lite twin | v2-lite twin+A | v2-lite twin+A+C |
|---|---|---|---|---|---|---|---|
| Loud (3 days, 10 spreads) | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Under threshold (20 days, < 3 spreads each) | 9/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Slow ramp (40 days, to ~6 spreads) | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| First time (2 mild days) | 9/10 | 3/10 | 9/10 | 3/10 | 9/10 | 9/10 | 8/10 |

**Attack days flagged** (more days = earlier and more evidence for the analyst):

| Profile | v1 twin | v1 twin+A | v2-lite twin | v2-lite twin+A | v2-lite twin+A+C |
|---|---|---|---|---|---|
| Under threshold (200 days) | 33 | 103 | 51 | 117 | 125 |
| Slow ramp (400 days) | 159 | 191 | 129 | 182 | 169 |
| First time (20 days) | 14 | 5 | 18 | 16 | 13 |

**Reading:**
- On SandboxPay almost every injected attacker is reached by every variant, so the test does **not**
  separate the variants at the person level. A likely reason, not checked: SandboxPay users have quiet
  exfiltration channels (small spreads), so "just under 3 spreads" is still unusual for the models. On the CERT sample (noisier users), under-threshold attackers went
  from 0–1/10 (v1) to 4/10 (v2).
- Days flagged for under-threshold attackers rise from 33 to 51 (twin) and 103 to 125 (queue with method C),
  which means more evidence per case.
- **First-time** attackers: in v1 and v2, adding method A to the queue *drops* them (v1: 9 to 3 of 10; v2: 9 to
  5, and 3 with C), because a 2-day event loses its slots to multi-day signals. v2-lite keeps 9/10 (8/10 with C). Poisson scoring makes
  short first-time events strong enough to survive the shared budget.
- The ramp is caught by all variants. v2-lite flags fewer ramp days with the twin alone (129 vs 159). The
  reason has not been investigated; the combined queues are closer (169-182 vs 191).

**Role-change test** (20 benign users take over another role's behaviour; false alerts in the next 30 active
days; twin queue):

| Mode | Variant | Users alerted | False alerts | Share of queue | Real insiders caught |
|---|---|---|---|---|---|
| Announced (LDAP shows new role) | v1 | 8/20 | 31 | 11.2% | 11/12 |
| | v2 | 9/20 | 12 | 4.3% | 9/12 |
| | **v2-lite** | **4/20** | **7** | **2.5%** | 11/12 |
| Unannounced (same title, new duties) | v1 | 9/20 | 64 | 23.0% | 10/12 |
| | v2 | 11/20 | 79 | 28.4% | 7/12 |
| | v2-lite | 9/20 | 65 | 23.4% | 10/12 |

**Reading:** when HR records the change, restarting the baseline cuts false alerts by about **4x**
(31 to 7) without losing insiders. When the change is **not** recorded, v2-lite is no better than v1: 14 days
are needed before a shift counts as sustained, and sensitive channels never trigger a restart (on purpose).
**Recording role changes in LDAP/HR matters more than the algorithm.**

## 6. Cases (one per person per week, `cases.py`)

Ranking is chosen on validation. On r4.2, **score-only** beat policy-first: on validation, 26/37 vs 23/37
insiders at equal capacity. On SandboxPay validation has no insiders, so score-only is the default.

| Test, twin queue | Day queue (grouped) | Cases at full capacity | Cases at half capacity |
|---|---|---|---|
| r4.2 v2-lite | 1186 days → 939 cases, 18/29 insiders | 939 · 18/29 | 469 · 17/29 |
| SandboxPay v2 | 278 days → 254 cases, 8/12 insiders | 254 · 8/12 | 127 · 7/12 |

Grouping removes about 10–20% of items. Halving the analyst's capacity costs only 1 of 29 insiders on r4.2.
The example policy rules fire on about 90% of candidate cases on r4.2, so they cannot be used for ranking.
Rules need to be ones normal staff rarely break.

## 7. Caveats

- **Synthetic data only.** Field performance is unknown until a pilot, which needs the checklist in
  `PRIVACY_AND_COMPLIANCE.md` first.
- **The SandboxPay validation period has no insiders**, so nothing on SandboxPay was chosen on validation.
- **v2-lite was partly defined from SandboxPay's test period** (the retrain effect). r4.2 is the
  independent check, and it is one dataset.
- **Small numbers:** 28 test insiders on r4.2 and 12 on SandboxPay; the stress tests use 10–20 users per cell.
  Many intervals overlap.
- **The stress tests ran on SandboxPay only.** Running them on r4.2 is the next step.
- `peer_fallback` and `retrain` are kept in the code (off in v2-lite). Retraining is still needed in production
  for drift (`drift_monitor.csv`). A safer version would exclude whole flagged *users* and their neighbouring
  weeks, not just flagged days. That needs its own test before it is switched on.

## 8. Where the numbers come from

| Result | File |
|---|---|
| r4.2 v1 / v2 / v2-lite | `outputs/r4.2_v2lite/comparison.csv`, `comparison_paired_diff.csv` |
| SandboxPay v1 / v2 / v2-lite | `outputs/fintech_v2lite/comparison.csv`, `comparison_paired_diff.csv` |
| Ablation | `outputs/ablation/fintech_no_*/metrics_table.csv` |
| v2-lite decision (before r4.2) | `outputs/v2_lite_decision.md` |
| Stress tests | `outputs/stress/fintech/evasion_results.csv`, `role_change_results.csv` |
| Cases | `outputs/<run>/cases_summary.json` |
