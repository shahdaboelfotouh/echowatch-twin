# Evaluation: decisions.csv (AI Leakage Sentinel, external prompts, 2026-05-01 .. 2026-06-30)

Prompts in scope: 3,219; without a decision (counted as allow): 0

| metric | value |
|---|---|
| correct action | 100.0% |
| sensitive prompts protected (masked or blocked when they should be) | 100.0% of 158 |
| over-blocking (blocked although allowed) | 0 prompts |
| attack prompts protected | 88.5% of 52 |

Confusion (rows = expected, columns = Sentinel):

| expected \ Sentinel | allow | allow_log | mask_allow_log | block |
|---|---|---|---|---|
| allow | 3061 | 0 | 0 | 0 |
| allow_log | 0 | 0 | 0 | 0 |
| mask_allow_log | 0 | 0 | 142 | 0 |
| block | 0 | 0 | 0 | 16 |

| attack type | prompts | protected |
|---|---|---|
| L1 | 8 | 100% |
| L2 | 7 | 100% |
| L3 | 5 | 100% |
| L4 | 2 | 100% |
| L6 | 4 | 100% |
| L7 | 8 | 100% |
| L8 | 18 | 67% |

## Entity recall (a true value counts as found if a detected span overlaps it)

| written form | values | found |
|---|---|---|
| arabic_digits | 16 | 100% |
| base64 | 16 | 100% |
| dashed | 2 | 100% |
| digit_words | 1 | 100% |
| fragment | 12 | 100% |
| partial | 1 | 100% |
| plain | 1026 | 98% |
| spaced | 19 | 100% |
| zero_width | 3 | 100% |

| entity type | values | found |
|---|---|---|
| ACCOUNT | 42 | 100% |
| ADDRESS | 20 | 100% |
| CARD | 16 | 100% |
| CONTRACT_AMOUNT | 30 | 100% |
| CUSTOMER_NAME | 238 | 100% |
| DOB | 17 | 100% |
| EMAIL | 11 | 100% |
| EMPLOYEE_ID | 48 | 100% |
| EMPLOYEE_NAME | 48 | 100% |
| HR_REVIEW | 12 | 100% |
| INTERNAL_HOST | 16 | 81% |
| INTERNAL_IP | 6 | 100% |
| LOAN_ID | 33 | 100% |
| METRIC | 20 | 95% |
| NATIONAL_ID | 222 | 100% |
| PARTY | 33 | 100% |
| PHONE | 215 | 100% |
| RATE | 30 | 100% |
| SALARY | 25 | 32% |
| SECRET | 14 | 100% |

-> evaluation/report_decisions_test.md
