# ECHOWATCH · Digital Twin (behavioural profiling)

This is the AI part of the **Digital Twin – Employee Behavioral Profile** component (proposal §4.1). It also covers the baselines and detection metrics from §11 Phase 2–3 and §12.

**In one sentence:** for every employee, the twin learns what a normal day looks like for *them* (and for people in their role). It then scores each new day by how far it drifts from that, and explains why.

> Analogy: your bank knows you usually spend ~200 EGP at a café near home, so a 20,000 EGP purchase abroad at 3 AM stands out. The twin does the same with logons, USB, files, email and web activity.

---

## 1. Install

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Run on the built-in sample (about 30 seconds)

```bash
python run_pipeline.py
```

This generates a small synthetic company in the **exact CERT r4.2 file format**: 120 users, Jan–Oct 2010, 7 planted insiders across all three r4.2 scenarios, plus benign decoys. It then runs every step. When it finishes, open `outputs/sample_r42/report.html`.

## 3. Run on the real CERT r4.2

1. Download **CERT Insider Threat Test Dataset r4.2** from CMU's KiltHub repository and extract it.
2. Arrange it like this (the `answers` folder is a separate download on the same page):

   ```
   data/r4.2/
     logon.csv  device.csv  file.csv  email.csv  http.csv
     LDAP/2009-12.csv ...
     answers/insiders.csv
     answers/r4.2-1/  answers/r4.2-2/  answers/r4.2-3/
   ```

3. Run the pipeline:

   ```bash
   python run_pipeline.py --data-dir data/r4.2
   ```

   Results go to `outputs/r4.2/`.

**Runtime:** `http.csv` in r4.2 is very large (~14 GB). It is read in chunks, so memory stays modest. On a 14-core, 32 GB laptop the whole pipeline took about 11 minutes (features ~4 min, twin ~4 min, models ~3 min). Every later step reads the saved `features.csv.gz`, so you only pay the feature cost once.

4. For the temporal detectors, the per-scenario breakdown and the list of missed insiders:

   ```bash
   python temporal.py --out-dir outputs/r4.2          # optional: saves temporal_scores.csv.gz
   python combine.py --out-dir outputs/r4.2           # picks twin + A combination on TRAIN only
   python scenario_report.py --out-dir outputs/r4.2   # runs everything (incl. the chosen combination) on test
   ```

   These scripts only read the pipeline outputs. They never change the twin's results.

---

## 4. What each step does

| Step | Script | What it does | Output |
|---|---|---|---|
| 0 | `generate_sample_data.py` | Synthetic CERT-format test data | `data/sample_r42/` |
| 1 | `build_features.py` | Raw logs → one row per **user × active day**, 23 features | `features.csv.gz` |
| 2 | `labels.py` | Answer key → malicious user-days (**evaluation only**) | `labels.csv` |
| 3 | `baseline.py` | **The twin**: per-user and per-role baselines + deviations | `twin.csv.gz`, `twin_profiles.json` |
| 4 | `models.py` | Isolation Forest + Autoencoder on deviations; rule-based and "no-twin" baselines | `scores.csv.gz`, `models/` |
| 5a | `explain.py` | Top alerts with plain-language reasons (JSON) | `alerts.jsonl` |
| 5b | `evaluate.py` | Metrics vs baselines + HTML report | `metrics.json`, `report.html` |
| extra | `temporal.py` | Temporal detectors on the twin's daily scores: rolling mean, unusual-day count, CUSUM, twin + temporal | `temporal_scores.csv.gz` |
| extra | `combine.py` | Chooses between two twin + A combinations using train-period insiders only | `combo_choice.json` |
| extra | `validate.py` | Train-period-only experiments (never scores the test period) | `outputs/validation/` |
| extra | `scenario_report.py` | Per-scenario metrics for every method (incl. the chosen combination), missed insiders, split-budget tie-break range | `scenario_metrics.csv`, `missed_insiders.csv`, `insider_split.csv`, `split_tie_break_range.csv` |

You can run any step on its own, e.g. `python baseline.py --out-dir outputs/r4.2`.

### The features (step 1)

| Group | Features |
|---|---|
| Time | first activity hour, last activity hour, after-hours logons |
| Devices | logons, distinct PCs, logons on someone else's PC |
| USB / files | USB connects, after-hours USB, file copies, `.exe` copies, archive copies |
| Email | sent, total recipients, external emails, external recipients, attachments, volume, after-hours emails |
| Web | visits, job sites, cloud/leak sites, hacking-tool sites, after-hours visits |

Keyword lists, working hours and every other setting are in `config.py`.

### How the twin works (step 3)

For each user and each day, the twin looks **only at the past**: the user's last 40 active days, never the future. From that history it computes:

- **Baseline** = the user's median for each feature.
- **Spread** = the user's interquartile range, with a minimum floor. Without the floor, a user who has never used USB would get an infinite deviation from a single connect.
- **Self deviation** = (today − baseline) / spread.
- **Peer deviation** = the same calculation, but against everyone in the same LDAP role.

**Poisoning guard:** days that are extremely far from normal (more than 8 spreads) are kept *out* of the baseline. This means a slow insider can't gradually "teach" the twin that exfiltration is normal. It's a good link to your Red/Blue loop (§6).

### Models (step 4)

- The **time split** is never random: the first half of the dates is used for training and the second half for testing.
- **Twin + Isolation Forest** asks how easy today is to isolate from normal days.
- **Twin + Autoencoder** uses a small neural network (32-8-32) that learns to rebuild normal days. Days it rebuilds badly are unusual.
- **`twin_score`** averages both models and expresses the result as a percentile against training days. For example, 0.995 means more unusual than 99.5% of normal days.
- **Baselines** (proposal §2, objective 10):
  - a rule-based method with fixed red-flag thresholds
  - a **global Isolation Forest on raw features with no twin**, which isolates what the per-user twin itself adds

### Alert JSON (step 5a): the contract for Risk Fusion and the Investigator Agent

```json
{"alert_id": "TWIN-FAA8019-20100909", "user": "FAA8019", "date": "2010-09-09",
 "role": "ElectricalEngineer", "twin_score": 1.0, "risk_level": "HIGH",
 "model_scores": {"isolation_forest_pct": 0.9999, "autoencoder_pct": 1.0},
 "reasons": [{"feature": "file_copies", "value": 7, "baseline": 0,
              "self_deviation": 7.0, "peer_deviation": 7.0,
              "text": "Files copied to removable media: 7 today vs a usual 0 for this user ..."}],
 "context": {"is_weekend": false, "baseline_window_days": 40, "guarded_day": false}}
```

---

## 5. Results on CERT r4.2

Default settings in `config.py`, no tuning. Run on 31 Oct 2026.

**Data:** 1,000 users, 330,452 user-days, 2 Jan 2010 to 17 May 2011. 70 insiders (30 + 30 + 10), 966 malicious user-days.
**Split:** training up to 16 Sep 2010. The test period has 150,774 user-days, of which 558 are malicious.
**Alert budget:** top 1% = 1,508 user-days.
**Insiders in the test period:** 48 (S1: 22, S2: 21, S3: 5). The other 22 did everything before the split, so they only appear in the (unlabelled) training data.

### Headline table: test period, 48 insiders

- **Budget:** 1% = 1,508 alerts.
- **How split budget was evaluated:** it was chosen on the train-period insiders only (`combine.py`, `combo_choice.json`), then run on the test period once.
- **Leak check:** method A uses only past and current days and train-only thresholds; the leak check is described further down.
- **Cell format:** ROC-AUC · average precision · recall @1% · insiders caught.

| Method | All (48) | S1 (22) | S2 (21) | S3 (5) |
|---|---|---|---|---|
| Twin (IF + AE) | 0.890 · 0.032 · 0.100 · **28** | 0.969 · 0.078 · 0.704 · **18** | 0.879 · 0.015 · 0.020 · 5 | 0.995 · 0.087 · 0.800 · **5** |
| A: unusual-day count | 0.931 · **0.174** · **0.471** · 19 | 0.929 · 0.004 · 0.074 · 2 | 0.937 · **0.186** · **0.524** · **17** | 0.607 · 0.000 · 0.000 · 0 |
| **Split budget (twin + A)** | **0.948** · 0.128 · 0.428 · **37** | **0.973** · 0.046 · 0.500 · 16 | **0.944** · 0.103 · 0.413 · 16 | 0.991 · 0.045 · 0.800 · **5** |
| Global IF (no twin) | 0.768 · 0.016 · 0.048 · 18 | 0.942 · 0.039 · 0.333 · 12 | 0.745 · 0.006 · 0.002 · 1 | 0.995 · **0.112** · 0.800 · **5** |
| Rule-based | 0.506 · 0.004 · 0.023 · 8 | 0.859 · 0.003 · 0.167 · 6 | 0.461 · 0.003 · 0.004 · 1 | 0.835 · 0.001 · 0.200 · 1 |

For split budget, ROC-AUC and average precision use its merged ranking. Recall and insiders caught use its actual 1% alert queue. Every method, including the IF-only, AE-only, CUSUM and rolling-mean variants, is in the full table below.

**Tie-break check (split budget, 50 seeds):** 37–38 insiders (median 37), recall 0.427–0.444 (median 0.434). The table shows seed 42. Details are in section 6, "Final test result".

### How the labels are built

- A user-day is malicious if the insider's answer file lists any event on that day.
- **Scenario 3 rule:** the scenario-3 answer files also contain 50 events logged under the **supervisor's** user ID, because the insider logs in as the supervisor with stolen credentials. Those events label the **insider's** day, not the supervisor's. On r4.2 every one of them falls on a day the insider is already labelled malicious, so the rule changes no labels.
- A supervisor day that the twin flags counts as a false positive.

### Results by scenario

Recall @1% always uses the same global queue of 1,508 alerts. Each scenario row uses all benign test days plus that scenario's malicious days.

| Scenario | Method | ROC-AUC | Avg precision | Recall @1% | Insiders caught |
|---|---|---|---|---|---|
| **All** | **ECHOWATCH twin (IF + AE)** | 0.890 | 0.032 | 0.100 | **28 / 48** |
| | Twin + Isolation Forest only | 0.856 | 0.016 | 0.073 | 25 / 48 |
| | Twin + Autoencoder only | 0.889 | 0.029 | 0.102 | **28 / 48** |
| | Temporal baseline (14-day rolling twin) | 0.856 | 0.016 | 0.011 | 3 / 48 |
| | Temporal A: unusual-day count (14 days) | 0.931 | **0.174** | **0.471** | 19 / 48 |
| | Temporal B: CUSUM (k = 0.5) | 0.951 | 0.067 | 0.233 | 15 / 48 |
| | Twin + temporal: max(twin, CUSUM pct) | **0.956** | 0.070 | 0.249 | 24 / 48 |
| | Rule-based baseline | 0.506 | 0.004 | 0.023 | 8 / 48 |
| | Global Isolation Forest (no twin) | 0.768 | 0.016 | 0.048 | 18 / 48 |
| | **Twin + A: split budget (chosen on train)** | 0.948 | 0.128 | 0.428 | **37 / 48** |
| **S1** | **ECHOWATCH twin (IF + AE)** | **0.969** | **0.078** | **0.704** | **18 / 22** |
| | Twin + Isolation Forest only | 0.961 | 0.022 | 0.500 | 15 / 22 |
| | Twin + Autoencoder only | 0.963 | 0.035 | 0.667 | **18 / 22** |
| | Temporal baseline (14-day rolling twin) | 0.634 | 0.001 | 0.000 | 0 / 22 |
| | Temporal A: unusual-day count (14 days) | 0.929 | 0.004 | 0.074 | 2 / 22 |
| | Temporal B: CUSUM (k = 0.5) | 0.951 | 0.004 | 0.019 | 1 / 22 |
| | Twin + temporal: max(twin, CUSUM pct) | 0.968 | 0.007 | 0.130 | 7 / 22 |
| | Rule-based baseline | 0.859 | 0.003 | 0.167 | 6 / 22 |
| | Global Isolation Forest (no twin) | 0.942 | 0.039 | 0.333 | 12 / 22 |
| | Twin + A: split budget (chosen on train) | **0.973** | 0.046 | 0.500 | 16 / 22 |
| **S2** | **ECHOWATCH twin (IF + AE)** | 0.879 | 0.015 | 0.020 | 5 / 21 |
| | Twin + Isolation Forest only | 0.842 | 0.010 | 0.012 | 5 / 21 |
| | Twin + Autoencoder only | 0.879 | 0.017 | 0.024 | 5 / 21 |
| | Temporal baseline (14-day rolling twin) | 0.878 | 0.014 | 0.000 | 0 / 21 |
| | Temporal A: unusual-day count (14 days) | 0.937 | **0.186** | **0.524** | **17 / 21** |
| | Temporal B: CUSUM (k = 0.5) | **0.960** | 0.066 | 0.261 | 14 / 21 |
| | Twin + temporal: max(twin, CUSUM pct) | 0.954 | 0.063 | 0.259 | 14 / 21 |
| | Rule-based baseline | 0.461 | 0.003 | 0.004 | 1 / 21 |
| | Global Isolation Forest (no twin) | 0.745 | 0.006 | 0.002 | 1 / 21 |
| | Twin + A: split budget (chosen on train) | 0.944 | 0.103 | 0.413 | 16 / 21 |
| **S3** | **ECHOWATCH twin (IF + AE)** | 0.995 | 0.087 | 0.800 | **5 / 5** |
| | Twin + Isolation Forest only | 0.989 | 0.013 | 0.800 | **5 / 5** |
| | Twin + Autoencoder only | **0.996** | 0.065 | **0.900** | **5 / 5** |
| | Temporal baseline (14-day rolling twin) | 0.967 | 0.086 | 0.600 | 3 / 5 |
| | Temporal A: unusual-day count (14 days) | 0.607 | 0.000 | 0.000 | 0 / 5 |
| | Temporal B: CUSUM (k = 0.5) | 0.517 | 0.000 | 0.000 | 0 / 5 |
| | Twin + temporal: max(twin, CUSUM pct) | 0.976 | 0.002 | 0.400 | 3 / 5 |
| | Rule-based baseline | 0.835 | 0.001 | 0.200 | 1 / 5 |
| | Global Isolation Forest (no twin) | 0.995 | **0.112** | 0.800 | **5 / 5** |
| | Twin + A: split budget (chosen on train) | 0.991 | 0.045 | 0.800 | **5 / 5** |

For the split-budget row, ROC-AUC and average precision are computed on its merged ranking. Recall and insiders caught come from its actual 1% alert queue.

### What this shows on r4.2

1. **The twin is what makes the difference.** The same Isolation Forest roughly doubles its average precision once it works on per-user deviations: 0.016 → 0.032 combined, and it catches 10 more insiders (18 → 28). Fixed rules barely beat chance (ROC-AUC 0.51).
2. **The autoencoder alone no longer beats the combined model.** It did on the synthetic sample. On r4.2 the two are essentially tied: both catch 28 / 48, the combined model has slightly higher average precision (0.032 vs 0.029), and the autoencoder finds one more malicious day (recall 0.102 vs 0.100). The combined score is kept.
3. **Loud attacks are caught; slow ones mostly aren't.**
   - S1 (after-hours USB + leak site) and S3 (admin keylogger) involve things the user never normally does, so the twin catches 18 / 22 and 5 / 5.
   - S2 (job hunting plus slow USB theft over about 2 months) gets only 5 / 21. These insiders were already regular USB users before the theft started (usual USB count about 2 connects a day). Each theft day is only about 2 spreads above their normal, so their malicious days sit around twin score 0.90 for about 30 days in a row and never reach the top 1%.
   - The poisoning guard is not what fails: it fires on only 1.6% of S2 malicious days.
4. **Precision is low.** About 3.7% of the 1,508 alerts are malicious days. Malicious days are under 0.4% of test days.

### Temporal detectors (`temporal.py`)

These methods give the twin a memory, so a thief who is only "a bit odd" every day for weeks can still add up to an alert. They only read the twin's daily `twin_score` and never change it.

**Fair-testing rules:**
- Every setting was fixed in `config.py` before any test result was seen, and each method was run once.
- Per-user statistics (90th percentile, mean, SD) come from **train-period days only**.
- Every score is causal: it uses only today and the user's earlier active days.

**The methods:**

- **Rolling-mean baseline (negative result).** The mean twin score over the last 14 active days.
  - All 1,508 alerts went to 19 chronically erratic benign users. 33 benign users average a twin score above 0.9.
  - It rewards "always unusual", not "became unusual".
- **A: unusual-day count.** How many of the user's last 14 active days scored above *that user's own* train-period 90th percentile.
  - Every user is "unusual" about 10% of the time by construction, so erratic users no longer dominate.
- **B: CUSUM.** `z = (twin_score − user's train mean) / user's train SD` (SD floor 0.05), then `S = max(0, S_prev + z − 0.5)`.
  - Days slightly above normal keep adding up; normal days drain the total back towards 0.
- **Twin + temporal.** `max(twin_score, CUSUM percentile)`. The CUSUM percentile is taken against all train-period CUSUM values.

**Results:**

1. **S2 improved a lot.**
   - Method A catches **17 / 21** S2 insiders, against 5 / 21 for the twin, and S2 average precision rises from 0.015 to 0.186.
   - CUSUM catches 14 / 21.
   - Overall, A puts 47% of all malicious test days in the queue, against 10% for the twin. About 17% of its alerts are malicious days, against 3.7% for the twin.
2. **The temporal methods alone miss the loud attacks.** S1 and S3 attacks last 1–2 days, which is not enough to build up a count or a CUSUM: A catches 2 / 22 and 0 / 5, CUSUM 1 / 22 and 0 / 5. The two kinds of detector are complementary.
3. **The max() combination doesn't work as designed.**
   - Test-period CUSUM values run higher than train-period ones: 5,820 test days have a CUSUM percentile ≥ 0.99, about 4× what train-period calibration predicts.
   - So 97% of the combination's alerts come from CUSUM, and the twin's loud-day alerts are pushed out of the queue (S1 drops from 18 / 22 to 7 / 22).
   - Overall it catches 24 / 48, fewer than the twin alone (28 / 48).
4. **Tie caveat for A.** A's score is a whole number from 0 to 14. The queue cutoff (count = 7) falls inside a tie of 670 days, of which 465 fit, so a seeded random tie-break decides.
   - Across 50 tie-break seeds, A catches 16–17 / 21 S2 insiders and 19–22 / 48 overall, with recall 0.46–0.49.
   - The table shows seed 42, the same seed used everywhere else.

### Combining the twin with method A (`combine.py`)

**The problem:** the twin catches loud one-day attacks (S1, S3) and method A catches slow thieves (S2). A plain `max()` lets method A fill the queue, because it flags the same users for many days in a row.

**The two candidates** (both keep the 1% budget; fixed in `config.py` before any run):

1. **Split budget.** Half the queue comes from the twin's ranking and half from method A's. The two rankings are merged by alternating (best twin day, best A day, 2nd twin day ...), skipping duplicates, until the 1% is full.
2. **User dedup.** Rank by `max(twin_score, A percentile vs train)`. A user who already has an alert on any of their previous 14 active days does not take a new slot. The queue is filled down the ranking until the 1% is full.

**How one was chosen, without touching the test set:**
- **Validation set:** the train period (164,678 user-days, 1,647 alerts at 1%) and its 31 insiders.
- **Rule, fixed in advance:** most insiders caught, then highest recall, then the simpler method.
- **Caveat:** the twin's models and method A's thresholds were also fitted on train days, so these validation numbers are optimistic. They are used only to compare the two candidates, which share the same advantage.

| Validation (train period) | Insiders caught | S1 | S2 | S3 | Recall |
|---|---|---|---|---|---|
| **Split budget** | **26 / 31** | 10 / 11 | 11 / 15 | 5 / 5 | 0.348 |
| User dedup | 17 / 31 | 3 / 11 | 14 / 15 | 0 / 5 | 0.059 |

**Split budget was chosen.**
- **Why user dedup failed** (measured on train only):
  - The suppression itself blocks the attack. Each missed S1 or S3 insider had their attack day ranked high (as high as 120th; the queue reached rank 6,137).
  - But a milder unusual day of the same user, earlier in the previous 14 days, had already taken that user's slot, so the actual attack day was suppressed.
  - All 13 missed S1 and S3 train insiders failed this way. Spreading the queue over more users (686 alerted users) is what costs the one-off insiders.
- **Why split budget works:** it reserves half the queue for each detector and does no suppression, so a loud attack day keeps its place on the twin's list.

**Result on test (run once):**
- **37 / 48 insiders caught**, against 28 for the twin and 19 for method A alone.
  - S1: 16 / 22 (twin alone 18).
  - S2: 16 / 21 (twin alone 5).
  - S3: 5 / 5.
- The cost is 2 S1 insiders that the twin alone would have caught (FMG0527, MAR0955).
  - Their best days are 1,304th and 1,385th on the twin's list: inside the twin's full 1,508 queue, but below the 755 twin slots under the split.
- Recall of malicious days rises from 0.100 to 0.428, and average precision from 0.032 to 0.128.

**No leak in method A** (checked in code and by test):
- **Code:**
  - **Train-only threshold:** `temporal.py:47-52`. The 90th percentile is computed from `train = scores[scores["split"] == "train"]` only. Line 50 (`p90_rows`) can drop twin-guarded train days; this is off by default and was tested in validation as change 1. The `split` column is set by date, not by labels. `temporal.py:80-81` then compares every day, test days included, against that fixed threshold.
  - **Fallback:** `temporal.py:56`. Users with fewer than 20 usable train days use the fixed company-wide value 0.90.
  - **Time order:** `temporal.py:73`. Each user's days are sorted in time order.
  - **Past and current days only:** `temporal.py:82-84`. The count is a per-user trailing `rolling(14, min_periods=1).sum()`, so it covers today and the 13 previous active days. It is not centred, so it never looks forward.
- **Test:** deleting all rows after a cut-off date, or replacing every later twin score with random numbers, leaves every method-A score up to that date unchanged. This was checked at the split date and at 2011-01-15. Each user's 90th percentile is also identical when every test row is deleted.

### Missed insiders (twin, top 1%)

20 test insiders are missed; details are in `outputs/r4.2/missed_insiders.csv`.

- **S1, 4 missed** (GHL0460, LQC0479, RAB0589, DCH0843). Each had only 1–2 malicious test days: one after-hours logon, one USB connect and 1–3 wikileaks visits. A single leak-site visit is only 1–3 spreads from normal. LQC0479 is caught by the Isolation Forest alone.
- **S2, 16 missed.** The slow-theft pattern described above. CEJ0109 and HXL0968 are caught by the Isolation Forest alone; CCL0068 and VSS0154 by the autoencoder alone. Temporal method A catches 12 of these 16. Of the 4 it misses, three (EGD0132, PSF0133, XHW0498) have only 2–3 malicious days left in the test period, because their theft mostly happened before the split. Their train-period 90th percentile therefore already includes theft days.

## 6. Validation log (train-period insiders only)

Every proposed improvement is judged **only** on the train period: 164,678 user-days up to 16 Sep 2010, 408 malicious days, 31 insiders, 1% budget = 1,647 alerts.

- **No test numbers:** the test period is not scored for any of these experiments. Section 5 stays the reported result until a change is adopted and the test run is explicitly approved.
- **Script:** `validate.py`. `build` runs the pipeline into `outputs/validation/...` and stops before `explain`/`evaluate`. `report` reads only train rows.
- **Caveat:** these numbers are in-sample, because the twin's models and method A's thresholds are fitted on train days. They are only used to compare variants, which all share that bias.

### Log

| # | Date | Change | Setting (fixed before running) | Validation result | Decision |
|---|---|---|---|---|---|
| 0 | 2026-11-01 | Reference: split budget (twin + A), as in section 5 | — | 26 / 31 (seed 42); 26–28, median 27 over 50 tie-break seeds | Reference |
| 1 | 2026-11-01 | Method A's per-user 90th percentile leaves out twin-guarded train days (same rule as the twin's baseline guard) | `P90_EXCLUDE_GUARDED = True` | 26 / 31; 26–27, median 26 over 50 seeds. Method A alone drops from 22 to 18 / 31 | **Rejected** |
| 2 | 2026-11-01 | "First-time" twin features: `first_usb_day`, `new_pc_logons`, `new_leak_domains` (user's own past only) | `FIRST_TIME_FEATURES = True`, floor 0.25 | 27 / 31; exactly 27 for all 50 seeds. Twin alone drops from 22 to 19 / 31. Recall median over 50 seeds 0.316 vs 0.346 for the current setup | **Rejected** (extra insider within tie-break range; recall consistently lower) |
| 1+2 | 2026-11-01 | Both together | both of the above | 27 / 31; 27 for all 50 seeds. Method A alone drops to 16 / 31 | **Rejected** |
| 2b | 2026-11-01 | Change 2 without `new_pc_logons` (only `first_usb_day`, `new_leak_domains`). Decision rule fixed before running: adopt only if the split-budget median over 50 seeds is above 27 | `validate.py build --only first_usb_day new_leak_domains`, floor 0.25 | 27 / 31; 26–27, median 27 over 50 seeds. Twin alone is back to 22 / 31, but method A alone drops to 19 / 31 and recall drops from 0.348 to 0.257 | **Rejected** (median not above 27) |

### Final decision (2026-11-01)

**Change 1, change 2 (with change 2b) and 1+2 are all rejected.** The final configuration keeps both options off in `config.py`:

```python
P90_EXCLUDE_GUARDED = False
FIRST_TIME_FEATURES = False
```

**Reason:** change 2's extra insider (27 vs 26 at seed 42) is within the current setup's tie-break range (26–28, median 27). Its recall is consistently lower:

| Split budget, validation (train period) | Insiders over 50 tie-breaks | Recall over 50 tie-breaks |
|---|---|---|
| Current (kept) | 26–28, median 27 | 0.326–0.360, **median 0.346** |
| + change 2 (rejected) | 27–27, median 27 | 0.309–0.326, **median 0.316** |

- **Change 1** never beats the current setup (median 26) and weakens method A.
- **Change 2b** fixes the twin but weakens method A, with a median of 27 and recall 0.257.

Section 5 therefore stays the reported result. The test period was not scored for any of these experiments.

### Final test result: current configuration (2026-11-01)

- **What was run:** the final configuration (both options off; twin + method A, split budget) on the test period once, after the decision above and on explicit approval.
- **Test set:** 150,774 user-days, 558 malicious, 48 insiders, 1% budget = 1,508 alerts.
- **Format:** the same as validation, so the two can be compared.
- **Seed 42:** reproduces section 5 exactly.
- **Range:** the 50-tie-break range is new and saved in `outputs/r4.2/split_tie_break_range.csv`.

| Split budget, current config | All | S1 | S2 | S3 | Recall |
|---|---|---|---|---|---|
| **Test**, seed 42 | **37 / 48** | 16 / 22 | 16 / 21 | 5 / 5 | 0.428 |
| **Test**, over 50 tie-breaks | 37–38, median 37 | 16–16, median 16 | 16–17, median 16 | 5–5, median 5 | 0.427–0.444, median 0.434 |
| Validation (train period), seed 42 | 26 / 31 | 10 / 11 | 11 / 15 | 5 / 5 | 0.348 |
| Validation (train period), over 50 tie-breaks | 26–28, median 27 | — | — | — | 0.326–0.360, median 0.346 |

**What it means:**
- The result is stable: different tie-breaks change it by at most one insider (S2) and under 2 points of recall.
- Test recall (median 0.434) is higher than validation recall (median 0.346). So the in-sample validation numbers did not overstate how well the method works.
- The share of insiders caught is similar: 77% on test (37 / 48) against 87% on validation (27 / 31, median).

### Validation table: insiders caught at the 1% budget

| Variant | Method | All | S1 | S2 | S3 | Recall |
|---|---|---|---|---|---|---|
| **Current** | **Split budget** | **26 / 31** | 10 / 11 | 11 / 15 | 5 / 5 | 0.348 |
| | Twin alone | 22 / 31 | 11 / 11 | 6 / 15 | 5 / 5 | 0.108 |
| | A alone | 22 / 31 | 5 / 11 | 13 / 15 | 4 / 5 | 0.351 |
| **+ change 1** | **Split budget** | **26 / 31** | 10 / 11 | 11 / 15 | 5 / 5 | 0.336 |
| | Twin alone | 22 / 31 | 11 / 11 | 6 / 15 | 5 / 5 | 0.108 |
| | A alone | 18 / 31 | 4 / 11 | 11 / 15 | 3 / 5 | 0.333 |
| **+ change 2** | **Split budget** | **27 / 31** | 11 / 11 | 11 / 15 | 5 / 5 | 0.314 |
| | Twin alone | 19 / 31 | 11 / 11 | 3 / 15 | 5 / 5 | 0.101 |
| | A alone | 20 / 31 | 7 / 11 | 10 / 15 | 3 / 5 | 0.319 |
| **+ both** | **Split budget** | **27 / 31** | 11 / 11 | 11 / 15 | 5 / 5 | 0.302 |
| | Twin alone | 19 / 31 | 11 / 11 | 3 / 15 | 5 / 5 | 0.101 |
| | A alone | 16 / 31 | 5 / 11 | 10 / 15 | 1 / 5 | 0.297 |
| **+ change 2b** | **Split budget** | **27 / 31** | 11 / 11 | 11 / 15 | 5 / 5 | 0.257 |
| | Twin alone | 22 / 31 | 11 / 11 | 6 / 15 | 5 / 5 | 0.105 |
| | A alone | 19 / 31 | 5 / 11 | 11 / 15 | 3 / 5 | 0.257 |

All rows use tie-break seed 42; the 50-seed ranges are in the log above.

### Why the changes didn't help

- **Change 1:**
  - Leaving out the twin's most extreme train days lowers each user's 90th percentile (median from 0.745 to 0.736).
  - So more ordinary days count as "unusual" (10.3% → 11.9% of train days), and method A's count gets noisier.
  - The idea was to protect the threshold from poisoning. But on r4.2 the guard rarely fires on insider days (1.6% of S2 malicious days), so there was little poisoning to remove.
- **Change 2:**
  - The new features do carry signal. `first_usb_day` is set on 1.7% of malicious train days against 0.13% of benign ones, and `new_leak_domains` on 2.9% against 0.9%.
  - But each insider has at most one "first" day, while most malicious days are later, repeated S2 theft days.
  - `new_pc_logons` is common on benign days too (4.6%), so it adds noise.
  - The 6 extra deviation columns (3 self + 3 peer) dilute the twin's other signals: S2 caught by the twin alone falls from 6 to 3.
  - The split budget's +1 (S1 goes to 11 / 11) is within tie-break noise: over 50 seeds, change 2 wins 15, ties 26 and loses 9 against the current setup.

- **Change 2b:**
  - Dropping `new_pc_logons` removes the damage to the twin: the twin alone is back to 22 / 31 and S2 back to 6. That confirms `new_pc_logons` was the noisy feature.
  - But method A gets worse (22 → 19 / 31, recall 0.351 → 0.257). With the new columns, the twin scores the S2 theft days slightly lower (median 0.930 → 0.909), so fewer of them rise above the user's own 90th percentile (42% → 38% of S2 train theft days). Method A counts exactly those days.
  - The split budget's median stays at 27, the same as the current setup.

**Status:** see "Final decision" above. All options stay off and section 5 is the reported result.

## 7. Results on the synthetic sample

These numbers are a pipeline check only.

Test period: 11,336 user-days, 110 malicious, alert budget = top 1% (114 user-days).

| Method | ROC-AUC | Avg precision | Recall @1% | Insiders caught |
|---|---|---|---|---|
| **ECHOWATCH twin (IF + AE)** | 0.961 | 0.394 | 0.400 | 7 / 7 |
| Twin + Isolation Forest only | 0.950 | 0.296 | 0.364 | 7 / 7 |
| Twin + Autoencoder only | 0.950 | 0.476 | 0.536 | 7 / 7 |
| Rule-based baseline | 0.901 | 0.157 | 0.309 | 5 / 7 |
| Global Isolation Forest (no twin) | 0.933 | 0.162 | 0.300 | 7 / 7 |

What this shows on the sample:

1. Per-user normalisation (the twin) roughly **doubles to triples average precision** compared with the same algorithm without a twin.
2. The autoencoder alone beat the averaged ensemble on the sample. This did **not** hold on r4.2 (see section 5).
3. On the sample the hardest cases were the IT-admin insiders (scenario 3). On r4.2 the hardest cases are the slow scenario-2 insiders instead.

## 8. Next steps

- **Tuning:** try `TRAIN_FRACTION`, `BASELINE_WINDOW` and the keyword lists in `config.py`. Document each change. To avoid tuning on the test data, hold out part of the training period for these choices.
- **Temporal component:** twin + method A with a split alert budget catches 37 / 48 test insiders (section 5). Possible next steps:
  - Check how sensitive the result is to the 50/50 split. Choose the share on the train period, not the test period.
  - Try a sequence model (e.g. an LSTM) on the daily deviation vectors in place of the simple count.
- **Risk Fusion:** consume `alerts.jsonl` directly and combine it with policy violations (§5).
- **Optional:** swap the scikit-learn autoencoder for a PyTorch one if you need more control. The interface (`fit_autoencoder` / `ae_errors` in `models.py`) stays the same.

## Files

```
config.py                 all settings
cert_io.py                CERT CSV reading helpers (header/no-header, chunks)
generate_sample_data.py   synthetic CERT-format data with planted insiders
build_features.py         step 1
labels.py                 step 2
baseline.py               step 3 - the Digital Twin
models.py                 step 4
explain.py                step 5a
evaluate.py               step 5b
temporal.py               temporal detectors on the twin's daily scores
combine.py                twin + method A combinations, chosen on the train period
validate.py               train-period-only experiments + validation table (section 6)
scenario_report.py        per-scenario metrics for every method, missed insiders
run_pipeline.py           runs everything
```
