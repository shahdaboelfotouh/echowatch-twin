# Day-type fix (issues 1 and 2): results, 17 Dec 2026

## What changed in the code

- New switch `daytype` in `config.py` (off by default, so every earlier result stays reproducible).
  Run it with `--improvements lite,daytype`.
- Each person-day gets a day type: workday, day off (weekend or public holiday) or Ramadan workday.
  Days are compared only with days of the same type: first the person's own, then (for days off and
  Ramadan days without enough own history) role peers on the same day type, then the whole company.
  Workdays are scored exactly as before.
- Calendar: `RAMADAN_PERIODS` and `PUBLIC_HOLIDAYS` in `config.py`, or `--ramadan FIRST:LAST` and
  `--holidays d1,d2` on `run_pipeline.py`. Empty for CERT and SandboxPay (neither simulates Ramadan or
  holidays). `FINCO_CALENDAR` holds FinCo's dates for the FinCo adapter.
- Files changed: `config.py`, `baseline.py`, `run_pipeline.py`. Originals: `backup_before_daytype_fix/`.
- Check: with `daytype` off, v2-lite reruns give exactly the saved v2-lite metrics on both datasets.

## Results (test period, top 1% of person-days, twin = IF + AE)

| Run | Weekend alerts (real) | Real alert days | Insiders caught | AP |
|---|---|---|---|---|
| SandboxPay v2-lite | 10 (0) | 29 of 277 | 11/12 | 0.089 |
| SandboxPay v2-lite + daytype | 1 (0) | 33 of 277 | 12/12 | 0.085 |
| CERT r4.2 v2-lite | 214 (2) | 31 of 1,185 | 17/29 | 0.020 |
| CERT r4.2 v2-lite + daytype | 291 (2) | 31 of 1,176 | 17/29 | 0.020 |

Twin + method A (the combined queue): SandboxPay AP 0.196 -> 0.200, 11/12 both. CERT (twin + A + C)
AP 0.056 -> 0.050, insiders 27/29 -> 25/29.

## Ramadan test (simulated)

SandboxPay has no Ramadan, so one was added to a copy of the features: 1 to 30 Sep 2025, workdays
start 1 hour later and end 2.5 hours earlier. Alerts whose reasons are working hours, Sep 1 to Oct 21:

| Run | Hour-based alerts | Real alert days in Ramadan |
|---|---|---|
| No Ramadan (original data) | 32 | 5 |
| Ramadan, v2-lite | 44 | 7 |
| Ramadan, v2-lite + daytype with the Ramadan dates | 36 | 4 |

No spike of alerts appeared after Ramadan ended in either run.

## Why CERT didn't improve: issue 5 (experiment, not in your code)

CERT's weekend alerts are mostly quiet days: no email, so email volume reads as up to 20 spreads
BELOW normal. An experiment that lets only increases in counts and volumes feed the models
(`upward_only`, hours keep both directions) gave on CERT r4.2 v2-lite:

| Run | Weekend alerts | Real alert days | Insiders caught | AP | Alerts with no reason |
|---|---|---|---|---|---|
| v2-lite | 214 | 31 | 17/29 | 0.020 | 87 |
| v2-lite + upward_only | 58 | 58 | 23/29 | 0.044 | 35 |
| v2-lite + daytype + upward_only | 137 | 52 | 21/29 | 0.030 | 42 |

On SandboxPay, daytype + upward_only: 27 real alert days, 12/12, AP 0.081 (slightly worse).

Caution: these were read on the test period. Following the project's own rule, any choice between
variants should be confirmed on the validation period before it is reported.
