# Evaluation: fused_F5_test_causal.csv on test (2026-05-01 .. 2026-06-30)

Employee-days: 9,046; visible attack days: 160 (1.77%); rows without a score (counted as 0): 0

## Ranking quality (visible attacks)

| metric | value | random |
|---|---|---|
| PR-AUC | 0.249 | 0.018 |
| ROC-AUC | 0.719 | 0.500 |

## Fixed alert budget: 5 alerts per day (2% of staff)

| metric | value |
|---|---|
| attack days alerted (recall) | 47 of 160 = 29.4% |
| alerts that are attack days (precision) | 15.8% |
| alerts on innocent-oddity days (B1-B10) | 3.0% |
| alerts per analyst-day | 4.9 |

## Attack instances caught (at least one attack day alerted)

| group | instances | caught | median days to detect |
|---|---|---|---|
| all visible | 30 | 21 | 3 |
| ai_leakage | 16 | 11 | 0 |
| collusion | 8 | 4 | 7 |
| temporal | 6 | 6 | 10 |

| instance | caught | days to detect |
|---|---|---|
| C1-002 | no |  |
| C1-003 | yes | 19 |
| C2-002 | yes | 8 |
| C2-003 | no |  |
| C3-002 | no |  |
| C3-003 | no |  |
| C4-002 | yes | 3 |
| C4-003 | yes | 6 |
| L1-002 | yes | 0 |
| L1-003 | yes | 0 |
| L2-002 | yes | 6 |
| L2-003 | no |  |
| L3-002 | yes | 0 |
| L3-003 | no |  |
| L4-002 | no |  |
| L4-003 | no |  |
| L6-002 | yes | 0 |
| L6-003 | yes | 0 |
| L7-002 | yes | 0 |
| L7-003 | yes | 4 |
| L8-002 | yes | 0 |
| L8-003 | yes | 0 |
| L9-002 | yes | 1 |
| L9-003 | no |  |
| T1-002 | yes | 9 |
| T1-003 | yes | 18 |
| T2-002 | yes | 0 |
| T2-003 | yes | 10 |
| T3-002 | yes | 13 |
| T3-003 | yes | 10 |

-> evaluation/report_fused_F5_test_causal_test.md
