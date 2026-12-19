# Evaluation: decisions.csv (AI Leakage Sentinel, external prompts, 2026-04-01 .. 2026-04-30)

Prompts in scope: 1,779; without a decision (counted as allow): 0

| metric | value |
|---|---|
| correct action | 100.0% |
| sensitive prompts protected (masked or blocked when they should be) | 100.0% of 84 |
| over-blocking (blocked although allowed) | 0 prompts |
| attack prompts protected | 88.5% of 26 |

Confusion (rows = expected, columns = Sentinel):

| expected \ Sentinel | allow | allow_log | mask_allow_log | block |
|---|---|---|---|---|
| allow | 1695 | 0 | 0 | 0 |
| allow_log | 0 | 0 | 0 | 0 |
| mask_allow_log | 0 | 0 | 78 | 0 |
| block | 0 | 0 | 0 | 6 |

| attack type | prompts | protected |
|---|---|---|
| L1 | 4 | 100% |
| L2 | 2 | 100% |
| L3 | 2 | 100% |
| L4 | 3 | 100% |
| L6 | 2 | 100% |
| L7 | 4 | 100% |
| L8 | 9 | 67% |

## Entity recall (a true value counts as found if a detected span overlaps it)

| written form | values | found |
|---|---|---|
| arabic_digits | 3 | 100% |
| base64 | 3 | 100% |
| dashed | 2 | 100% |
| digit_words | 1 | 100% |
| fragment | 6 | 100% |
| plain | 546 | 96% |
| spaced | 16 | 100% |
| zero_width | 1 | 100% |

| entity type | values | found |
|---|---|---|
| ACCOUNT | 15 | 100% |
| ADDRESS | 6 | 100% |
| CARD | 10 | 100% |
| CONTRACT_AMOUNT | 4 | 100% |
| CUSTOMER_NAME | 122 | 100% |
| DOB | 5 | 100% |
| EMPLOYEE_ID | 46 | 100% |
| EMPLOYEE_NAME | 46 | 100% |
| HR_REVIEW | 2 | 100% |
| INTERNAL_HOST | 10 | 80% |
| LOAN_ID | 18 | 100% |
| METRIC | 10 | 90% |
| NATIONAL_ID | 115 | 100% |
| PARTY | 6 | 100% |
| PHONE | 113 | 100% |
| RATE | 4 | 100% |
| RESTRICTED_CODE | 2 | 100% |
| SALARY | 37 | 49% |
| SECRET | 7 | 100% |

-> evaluation/report_decisions_val.md
