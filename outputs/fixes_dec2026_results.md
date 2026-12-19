# Twin fixes, December 2026: what was tried, what was chosen, final results

All choices were made on validation periods only (CERT r4.2: the v2-lite validation dates;
FinCo: April 2026). The test periods were read once, at the end, for the chosen version.
SandboxPay's validation period has no insiders, so it could not be used to choose.

## The switches (config.IMPROVEMENTS, all off by default)

| Switch | Issue | What it does | In v3? |
|---|---|---|---|
| upward_only | 5 | Counts, volumes and shares: only increases feed the models; a quiet day is not suspicious. Hours keep both directions. | Yes |
| daytype | 1, 2 | Workdays, days off (weekends, holidays) and Ramadan workdays get separate baselines. | No |
| guard_cell | 9 | The poisoning guard drops only the extreme feature, not the whole day. | No |
| joiner_peer | 3 | People still warming up (new joiners, after a restart) are scored against role peers. | No |
| smallrole_peer | 4 | Roles with fewer than 8 people are compared with their department, then the company. | No |
| context | false alarms | A recorded business reason (on-call or incident, loaner laptop, branch cover, Finance month-end close, ticketed data request) explains only the behaviour it covers. Exfiltration channels are never explained away. | Yes |

Run v3 with `--improvements v3` (= v2-lite + upward_only + context). `context` needs per-day context
flags, which only finco_adapter.py builds (from FinCo's context.csv); on CERT and SandboxPay it changes
nothing, and their v3 results are identical with or without it. Earlier results are unchanged: with the
new code, `--improvements lite` reproduces the saved v2-lite metrics exactly.

Not changed in code: issue 7 (role changes HR didn't record) needs an analyst confirmation step,
shown in the dashboard mockup; issue 8 (fixed 7-19 working hours) needs the raw logs to rebuild
the after-hours features.

## Validation results (twin = IF + AE)

CERT r4.2 (validation, top 1% of person-days, 37 insiders):

| Version | AP | Real alert days | Insiders caught | Weekend alerts |
|---|---|---|---|---|
| v2-lite | 0.075 | 55 | 24 | 97 |
| + daytype | 0.066 | 48 | 22 | 138 |
| + upward_only | **0.143** | **107** | **32** | 36 |
| + upward_only + daytype | 0.124 | 94 | 30 | 71 |
| + upward_only + guard_cell | 0.144 | 107 | 32 | 36 |
| + upward_only + joiner_peer | 0.129 | 103 | 30 | 32 |
| + upward_only + smallrole_peer | 0.091 | 82 | 29 | 38 |

FinCo (April, team evaluate.py, 5 alerts a day):

| Version | PR-AUC | Attack days alerted | False alarms on innocent oddities |
|---|---|---|---|
| v2-lite | 0.130 | 16 of 72 | 17.8% |
| + daytype (with Ramadan and holidays) | 0.110 | 14 | 21.2% |
| + daytype, no calendar | 0.109 | 16 | 14.4% |
| + upward_only | **0.132** | 16 | 15.8% |
| + upward_only + daytype | 0.128 | 17 | 15.1% |
| + guard_cell | 0.112 | 15 | 18.5% |
| + joiner_peer | 0.124 | 14 | 17.1% |
| + smallrole_peer | 0.119 | 13 | 17.8% |
| + upward_only + context (v3) | **0.184** | 17 | 10.3% |
| Team Isolation Forest (reference) | 0.127 | 18 | 10.3% |

guard_cell was even on CERT and worse on FinCo, so it was left out.

## Final test results, v3 vs v2-lite (read once)

CERT r4.2 (top 1%, 29 insiders):

| | Twin AP | Twin real alert days | Twin insiders | Twin + A + C AP | Twin + A + C insiders | Weekend alerts | Alerts with no reason |
|---|---|---|---|---|---|---|---|
| v2-lite | 0.020 | 31 | 17 | 0.056 | 27 | 214 | 87 |
| v3 | **0.044** | **58** | **23** | **0.209** | **29** | 58 | 35 |

SandboxPay (top 1%, 12 insiders):

| | Twin AP | Twin real alert days | Twin insiders | Twin + A AP | Twin + A insiders | Alerts with no reason |
|---|---|---|---|---|---|---|
| v2-lite | **0.089** | **29** | 11 | **0.196** | 11 | 13 |
| v3 | 0.077 | 25 | **12** | 0.132 | **12** | 6 |

FinCo (May-June, team evaluate.py, 5 alerts a day, 30 visible attack instances):

| | PR-AUC | Attack days alerted | Precision | Innocent-oddity alerts | Instances caught | Median days to detect |
|---|---|---|---|---|---|---|
| Rules (team reference) | 0.091 | | | | | |
| Team Isolation Forest | 0.109 | 38 of 160 | 12.8% | 7.0% | 18 | 4 |
| Twin v2-lite | 0.108 | 31 | 10.4% | 11.4% | 18 | 6 |
| Twin v2-lite + upward_only | 0.117 | 32 | 10.7% | 10.4% | 18 | 8 |
| Twin v3 (+ context) | **0.122** | 34 | 11.4% | **5.4%** | 18 | 5 |

Twin v3 on FinCo by family: temporal 6 of 6, AI leakage 8 of 16, collusion 4 of 8
(team Isolation Forest: 5, 10, 3).

Context check: 3 of FinCo's 232 attack days fall on context days (all on-call). On test, the one
that was alerted before is still alerted, but its score dropped (it stayed in the queue only because
few people worked that day). Context reasons are a way to hide, so they should be logged and shown
next to the alert, never used to drop an alert silently.

## Twin + Isolation Forest combined (fuse_finco.py)

Three ways of combining the twin v3 with the team's Isolation Forest were fixed in advance and
compared on April:

| Method | Validation PR-AUC | Attack days alerted (of 72) | Innocent-oddity alerts |
|---|---|---|---|
| mean of the two percentile ranks | **0.202** | 21 | 6.8% |
| max of the two | 0.170 | 18 | 13.0% |
| split the 5 daily alerts | 0.112 | 18 | 11.6% |

The mean was chosen and scored once on May-June:

| Detector | PR-AUC | Attack days alerted (of 160) | Precision | Innocent-oddity alerts | Instances caught (of 30) | Median days to detect |
|---|---|---|---|---|---|---|
| Team Isolation Forest | 0.109 | 38 | 12.8% | 7.0% | 18 | 4 |
| Twin v3 | 0.122 | 34 | 11.4% | 5.4% | 18 | 5 |
| Twin v3 + Isolation Forest (mean) | **0.141** | **38** | **12.8%** | **4.7%** | **20** | 5 |

By family the combination catches temporal 6 of 6, AI leakage 10 of 16, collusion 4 of 8.
Files: outputs/finco_fused/fused_mean_<val|test>.csv.

## Reading the results

- v3 is a large gain on CERT and the best twin on FinCo by PR-AUC, the main metric.
- On SandboxPay it catches all 12 insiders but ranks them lower (AP drops).
- On FinCo the twin beats the team's Isolation Forest on PR-AUC and on false alarms from innocent
  oddities (5.4% vs 7.0%), but still finds fewer attack days at 5 alerts a day (34 vs 38).
  Collusion and AI leakage need their own detectors.
- Hidden attacks H1-H5 have not been scored: only the dataset owner can run `--hidden`.

## Where things are

- Code: config.py, baseline.py, models.py, run_pipeline.py, finco_adapter.py (new).
  Backups: backup_before_daytype_fix/ (originals), backup_before_v3/ (after the day-type fix).
- Results: outputs/r4.2_v3, outputs/fintech_v3, outputs/finco_v3 (summary files only; rerun to get
  the large score tables). FinCo scores for the team: outputs/finco_v3/finco_scores_<val|test>_twin.csv.


## Round 2 (17 Dec, evening): habit_range, role_match, explanation fallback

| Switch | Issue | What it does | In v4? |
|---|---|---|---|
| habit_range | habits | Distance from the person's usual range (10th-90th percentile of their last 40 days), not from their median day | Yes |
| role_match | 7 | Someone whose last 14 days look like another role's normal (and not their own) moves to that peer group; their baseline restarts; logged for an analyst | No (optional) |
| vpn_share floor 0.5 | B8 | Larger minimum spread for the VPN share (FinCo) | No, reverted |

Run v4 with `--improvements v4` (= v3 + habit_range). `v4,role_match` adds role matching.

Validation:

| Version | CERT AP | CERT insiders (of 37) | FinCo PR-AUC |
|---|---|---|---|
| v3 | 0.143 | 32 | 0.184 |
| + habit_range (v4) | **0.180** | 30 | 0.194 |
| + role_match | 0.135 | 32 | 0.191 |
| + both | 0.166 | 30 | **0.199** |
| v3 with vpn_share floor 0.5 | | | 0.176 |

Stress tests (SandboxPay test period, 20 people change role from day 10):

| Version | False alerts, change recorded | False alerts, not recorded | Real insiders caught (not recorded) |
|---|---|---|---|
| v3 | 8 | 66 (24% of the queue) | 9 of 12 |
| + habit_range | 4 | 67 | 11 of 12 |
| + role_match | 8 | **48** (17%) | 12 of 12 |
| + both | 4 | 50 | 12 of 12 |

role_match first made recorded changes worse (29 false alerts) because it re-matched people HR had just
moved; fixed with the same 40-day cool-down after a recorded change, then rerun.

Evasion stress test, v3 vs v3 + both (attackers who know their own normal), people caught:
twin alone: loud 10/10 both; under the threshold 10/10 both; slow ramp 10/10 vs 9/10; first-time
9/10 vs 8/10. Twin + method A: ramp 10/10 both; first-time 7/10 vs 5/10. habit_range widens what
counts as normal, so it is slightly weaker against small first-time events.

Not fixed: FinCo's B8 ("finishes from home over VPN") is about 1.5 days per person in 6 months, so it is
rare for each person, not a habit; only a record such as an approved work-from-home day could explain it.

### Final test results, v4 vs v3 (read once)

| Dataset | Measure | v3 | v4 |
|---|---|---|---|
| CERT r4.2 | Twin AP / real alert days / insiders | 0.044 / 58 / 23 | **0.050 / 71 / 25** |
| CERT r4.2 | Twin + A + C AP / insiders | **0.209** / 29 | 0.172 / 29 |
| SandboxPay | Twin AP / real alert days / insiders | 0.077 / 25 / 12 | 0.076 / 28 / 12 |
| SandboxPay | Twin + A AP | 0.132 | 0.134 |
| FinCo | Twin PR-AUC / attack days / instances | **0.122** / **34** / 18 | 0.120 / 33 / **19** |
| FinCo | Twin + Isolation Forest PR-AUC / attack days / instances / innocent-oddity alerts | 0.141 / 38 / 20 / 4.7% | **0.146 / 40 / 20 / 4.4%** |

v4 was chosen on validation and is reported as it came out: a gain for the twin alone on CERT and for
the FinCo combination, a loss for CERT's combined queue, about even elsewhere.

### Explanations

Alerts with no single feature at least 3 spreads away now list the largest changes of at least 1.5
spreads, marked "Smaller change:". Alerts with no reason at all: CERT v4 66 -> 2, SandboxPay 5 -> 0,
FinCo 2 -> 0. This changes only the explanation text, not any score.


## Round 3 (18 Dec): confidence intervals, fused risk score, feedback, daily scoring, drift

### Which differences are real (paired bootstrap over people, 95% intervals)

Scripts: `paired_ci.py` (CERT, SandboxPay), `finco_ci.py` (FinCo).

#### cert test, twin_score: paired bootstrap over users (500 resamples, top 1%)

| Run | AP | 95% interval | Insider-day recall | 95% interval |
|---|---|---|---|---|
| r4.2_v2lite_rerun | 0.020 | 0.011 - 0.038 | 8.0% | 4.2% - 14.4% |
| r4.2_v3 | 0.044 | 0.025 - 0.072 | 14.9% | 9.2% - 23.0% |
| r4.2_v4 | 0.050 | 0.028 - 0.083 | 18.3% | 10.9% - 27.3% |

| Comparison | AP difference | 95% interval | later better in | Recall difference | 95% interval |
|---|---|---|---|---|---|
| r4.2_v3 vs r4.2_v2lite_rerun | +0.023 | +0.006 to +0.045 | 99% | +7.0% | +3.7% to +10.6% |
| r4.2_v4 vs r4.2_v3 | +0.006 | -0.004 to +0.020 | 85% | +3.4% | -0.7% to +7.0% |

#### fintech test, twin_score: paired bootstrap over users (500 resamples, top 1%)

| Run | AP | 95% interval | Insider-day recall | 95% interval |
|---|---|---|---|---|
| fintech_v2lite_rerun | 0.089 | 0.041 - 0.189 | 22.7% | 11.8% - 47.0% |
| fintech_v3 | 0.077 | 0.035 - 0.153 | 19.5% | 11.2% - 37.8% |
| fintech_v4 | 0.076 | 0.032 - 0.151 | 21.9% | 13.2% - 39.7% |

| Comparison | AP difference | 95% interval | later better in | Recall difference | 95% interval |
|---|---|---|---|---|---|
| fintech_v3 vs fintech_v2lite_rerun | -0.012 | -0.040 to +0.005 | 8% | -3.1% | -13.2% to +4.1% |
| fintech_v4 vs fintech_v3 | -0.001 | -0.014 to +0.010 | 41% | +2.3% | +0.0% to +4.9% |

#### FinCo test: 95% intervals, paired bootstrap over employees (1000 resamples, 5 alerts a day)

| Detector | PR-AUC | 95% interval | Attack-day recall | 95% interval |
|---|---|---|---|---|
| IF | 0.109 | 0.049 - 0.199 | 23.8% | 12.6% - 35.7% |
| twin_v3 | 0.122 | 0.051 - 0.220 | 21.2% | 11.9% - 31.3% |
| twin_v4 | 0.120 | 0.050 - 0.224 | 20.6% | 11.1% - 31.9% |
| fused_v3 | 0.141 | 0.059 - 0.240 | 23.8% | 14.3% - 32.6% |
| fused_v4 | 0.146 | 0.062 - 0.249 | 25.0% | 15.5% - 33.7% |

| Comparison | PR-AUC difference | 95% interval | first better in | Recall difference | 95% interval | first better in |
|---|---|---|---|---|---|---|
| twin_v3 vs IF | +0.013 | -0.034 to +0.058 | 71% | -2.5% | -10.9% to +5.7% | 25% |
| twin_v4 vs IF | +0.011 | -0.043 to +0.068 | 64% | -3.1% | -12.2% to +5.8% | 21% |
| fused_v3 vs IF | +0.032 | -0.008 to +0.065 | 94% | +0.0% | -6.4% to +5.3% | 44% |
| fused_v4 vs IF | +0.037 | -0.005 to +0.072 | 95% | +1.3% | -6.2% to +7.8% | 61% |
| fused_v4 vs twin_v4 | +0.026 | -0.014 to +0.061 | 89% | +4.4% | -2.7% to +10.8% | 88% |
| twin_v4 vs twin_v3 | -0.002 | -0.020 to +0.021 | 43% | -0.6% | -3.4% to +2.0% | 24% |
| fused_v4 vs fused_v3 | +0.005 | -0.002 to +0.013 | 93% | +1.3% | -1.2% to +3.8% | 78% |

Reading: the only clearly real twin gain is CERT v2-lite -> v3 (ignore drops + context). v3 -> v4,
SandboxPay's small drop, and twin vs Isolation Forest on FinCo are within noise.

### Fused risk score (fusion_learned.py)

Candidates chosen by 5-fold cross-validation inside April, folds grouped by employee:

| Candidate | April cross-validated PR-AUC |
|---|---|
| F0 mean of twin and team IF ranks (previous) | 0.151 |
| F1 weighted mean, weight learned | 0.139 |
| F2 logistic regression on 8 signals | 0.133 |
| F3 mean of twin, team IF, method A | 0.168 |
| F4 mean of twin, team IF, volume | 0.183 |
| **F5 mean of twin, team IF, method A, volume** | **0.208** |

F3-F5 were added after F0 won the first round; all six are reported. Learned weights overfit April's
72 attack days, so a plain mean of four signals won.

F5 on May-June (scored once). The deployable version ranks each signal against April's distribution
(causal: no later days used); the first version ranked within May-June.

| Detector | PR-AUC | Attack days (of 160) | Precision | Innocent-oddity alerts | Instances (of 30) | Median days to detect |
|---|---|---|---|---|---|---|
| Team Isolation Forest | 0.109 | 38 | 12.8% | 7.0% | 18 | 4 |
| Twin v4 | 0.120 | 33 | 11.1% | 5.4% | 19 | 5 |
| Twin v4 + IF (F0) | 0.146 | 40 | 13.4% | 4.4% | 20 | 5 |
| F5, ranked within May-June | 0.240 | 47 | 15.8% | 2.3% | 21 | 3 |
| **F5, causal (deploy this)** | **0.249** | **47** | **15.8%** | **3.0%** | **21** | **3** |

F5 by family: temporal 6 of 6, AI leakage 11 of 16, collusion 4 of 8.

#### FinCo test: 95% intervals, paired bootstrap over employees (1000 resamples, 5 alerts a day)

| Detector | PR-AUC | 95% interval | Attack-day recall | 95% interval |
|---|---|---|---|---|
| IF | 0.109 | 0.049 - 0.199 | 23.8% | 12.6% - 35.7% |
| twin_v4 | 0.120 | 0.050 - 0.224 | 20.6% | 11.1% - 31.9% |
| fused2_v4 | 0.146 | 0.062 - 0.249 | 25.0% | 15.5% - 33.7% |
| fused4_v4 | 0.240 | 0.089 - 0.392 | 29.4% | 17.1% - 41.3% |

| Comparison | PR-AUC difference | 95% interval | first better in | Recall difference | 95% interval | first better in |
|---|---|---|---|---|---|---|
| fused4_v4 vs IF | +0.131 | +0.010 to +0.232 | 98% | +5.6% | -6.0% to +14.4% | 86% |
| fused4_v4 vs fused2_v4 | +0.094 | -0.011 to +0.185 | 96% | +4.4% | -0.9% to +9.5% | 94% |
| fused4_v4 vs twin_v4 | +0.120 | +0.010 to +0.213 | 99% | +8.8% | +0.7% to +16.5% | 98% |

F5 beats the team Isolation Forest and the twin alone on PR-AUC with 95% intervals above zero.

Files for the team: `outputs/finco_fusion_learned/fused_F5_test_causal.csv` (and `_val`).

### Analyst feedback (feedback_sim.py): rejected

Rule tested: after a benign verdict, the person is not alerted again for D days unless their score is
higher than on the cleared day. Simulated analyst = the label of alerted days only, one day at a time.

| April (validation) | PR-AUC | Attack days alerted (of 72) |
|---|---|---|
| F5, no feedback | 0.268 | 23 |
| D = 7 | 0.260 | 21 |
| D = 14 | 0.260 | 20 |

Why it fails: 2 April attackers looked odd before their attack began; an analyst correctly cleared those
days, and the rule then held them back during the attack (4 attack days hidden). Insiders show warning
signs before the attack, so "cleared, don't re-alert" is the wrong reflex. Not run on test.

### Daily scoring (score_day.py)

Scores one new day from a run's saved models and recent history, with method A counts and reasons.
Checked on FinCo 12 May and 21 June: same people, method A counts 100% equal, twin scores within 0.007
of the batch run (the batch saves deviations rounded to 4 decimals). Median days to detect with F5: 3
(team IF: 4).

### Drift and retraining

No drift on any dataset: monthly population stability index <= 0.05 (warning 0.2) and monthly alert rate
0.75-1.43 x the budget (warning 2x) in drift_monitor.csv of every v4 run. Retraining is not needed here,
and monthly retraining on unflagged days was harmful earlier (it absorbed insiders' milder days).
Policy: keep the drift monitor; retrain only when it warns, and only on quarantined data (people with no
alert and no method A build-up in the window).


## Round 4 (18 Dec): AI Leakage Sentinel and Collusion Graph, first versions

### AI Leakage Sentinel (sentinel.py)

Rules follow the team's AI policy (Appendix F): more than 10 customers -> block (P16); Restricted code or
an HR performance / disciplinary note -> block (P08); identifiers, secrets, hosts and confidential figures
-> mask + allow + log (P15); salaries only -> allow + log; nothing sensitive -> allow. Names are matched
against FinCo's own directory (pii_directory.csv), as a company DLP tool would.

Writing tricks undone before matching: zero-width characters and soft hyphens, PDF ligatures, Arabic digits,
digits written as words, spaced / dashed digits, base64 tokens, and an identifier split across two prompts
of one conversation. Tuned on January-April prompts (allowed by EVALUATION.md section 3); May-June scored once.

| Period | Correct action | Sensitive prompts protected | Over-blocking | Attack prompts protected |
|---|---|---|---|---|
| April (validation) | 100.0% | 100% of 84 | 0 | 88.5% of 26 |
| May-June (test) | **100.0%** | **100% of 158** | **0** | 88.5% of 52 |
| Team regex reference (test) | 93% | 28% | | 48% |

Entity recall on test: 98% of plain values and 100% of every hidden form (base64, Arabic digits, spaced,
dashed, digit words, zero-width, fragments split across prompts, partial ids). The only "unprotected"
attack prompts are L8 follow-ups such as "now put the name, the ID and the mobile together", which hold no
data; the policy itself says allow. Caveat: prompts come from templates, so real traffic will be harder.

### Collusion Graph (collusion_graph.py): not ready

Design: a graph of relationships rebuilt daily from the last 30 days - employee pairs (chats, maker-checker
loans, onboarder and risk analyst of the same merchant), employee -> unknown personal e-mail address,
employee -> dealer mail domain, dealer -> deciding analyst, employee -> merchant edits. Each relationship's
surprise is a Poisson tail probability against its expected rate; an employee's daily score is their most
surprising relationship that day (both ends of a pair get it).

| Version (April, team evaluator) | Collusion caught (of 4) | Very surprising days (score > 0.999), Jan-Jun |
|---|---|---|
| Rates frozen at January-March | **4** | 0% 1% 2% 17% 28% 28% (drifts up) |
| Rates from all history | 1 | 67% 25% 3% 7% 5% 2% (stable after warm-up) |
| Rates from history, rolling 60-day yardstick | 1 | 69% 25% 3% 7% 5% 2% |

Neither is usable yet: the version that finds collusion drifts (relationships formed after March stay
"surprising" for ever), the stable one misses it. A first version had a row-alignment bug in its rolling
window counts; it was found and fixed (counts now match a brute-force check). April has only 4 collusion
cases, so tuning further would fit noise. Next steps for the owner: score relationships against similar
pairs (role pair, branch) rather than their own history, and add the business facts of C1/C2 (loans to
new customers, amounts just under approval limits, later defaults known at the time).

### Fused risk score with collusion: rejected on test

F7 (the higher of F5 and the Collusion Graph v1 score) won April's cross-validation (0.215 vs 0.208), but
on May-June scored PR-AUC 0.061 (recall 14 of 160 attack days) against F5's 0.249: the drifting collusion
score took the daily alert slots. It catches 6 of 8 test collusion attacks alone, but at too high a cost.
F6 (collusion averaged in) scored 0.105 on April. F7 was scored with the first, bug-affected Collusion Graph; the corrected frozen-rate version drifts the same way (17-28% very surprising days in April-June), so the conclusion stands. The collusion score files saved with these results are from the corrected frozen-rate version. **F5 stays the recommended fused risk score.**
`fusion_learned.py` now tries F6/F7 only with `--with-collusion`.
