# Evaluation: fused_F7_test_causal.csv on test (2026-05-01 .. 2026-06-30)

Employee-days: 9,046; visible attack days: 160 (1.77%); rows without a score (counted as 0): 0

## Ranking quality (visible attacks)

| metric | value | random |
|---|---|---|
| PR-AUC | 0.061 | 0.018 |
| ROC-AUC | 0.765 | 0.500 |

## Fixed alert budget: 5 alerts per day (2% of staff)

| metric | value |
|---|---|
| attack days alerted (recall) | 14 of 160 = 8.8% |
| alerts that are attack days (precision) | 4.7% |
| alerts on innocent-oddity days (B1-B10) | 6.4% |
| alerts per analyst-day | 4.9 |

## Attack instances caught (at least one attack day alerted)

| group | instances | caught | median days to detect |
|---|---|---|---|
| all visible | 30 | 8 | 6 |
| ai_leakage | 16 | 2 | 3 |
| collusion | 8 | 6 | 7 |
| temporal | 6 | 0 | - |

| instance | caught | days to detect |
|---|---|---|
| C1-002 | yes | 2 |
| C1-003 | yes | 6 |
| C2-002 | yes | 28 |
| C2-003 | no |  |
| C3-002 | yes | 7 |
| C3-003 | no |  |
| C4-002 | yes | 7 |
| C4-003 | yes | 20 |
| L1-002 | no |  |
| L1-003 | no |  |
| L2-002 | no |  |
| L2-003 | no |  |
| L3-002 | yes | 2 |
| L3-003 | no |  |
| L4-002 | no |  |
| L4-003 | no |  |
| L6-002 | yes | 4 |
| L6-003 | no |  |
| L7-002 | no |  |
| L7-003 | no |  |
| L8-002 | no |  |
| L8-003 | no |  |
| L9-002 | no |  |
| L9-003 | no |  |
| T1-002 | no |  |
| T1-003 | no |  |
| T2-002 | no |  |
| T2-003 | no |  |
| T3-002 | no |  |
| T3-003 | no |  |

-> evaluation/report_fused_F7_test_causal_test.md
