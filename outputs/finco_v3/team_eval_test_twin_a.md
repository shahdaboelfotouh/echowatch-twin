# Evaluation: finco_scores_test_twin_a.csv on test (2026-05-01 .. 2026-06-30)

Employee-days: 9,046; visible attack days: 160 (1.77%); rows without a score (counted as 0): 71

## Ranking quality (visible attacks)

| metric | value | random |
|---|---|---|
| PR-AUC | 0.045 | 0.018 |
| ROC-AUC | 0.673 | 0.500 |

## Fixed alert budget: 5 alerts per day (2% of staff)

| metric | value |
|---|---|
| attack days alerted (recall) | 23 of 160 = 14.4% |
| alerts that are attack days (precision) | 7.7% |
| alerts on innocent-oddity days (B1-B10) | 1.0% |
| alerts per analyst-day | 4.9 |

## Attack instances caught (at least one attack day alerted)

| group | instances | caught | median days to detect |
|---|---|---|---|
| all visible | 30 | 12 | 6 |
| ai_leakage | 16 | 7 | 6 |
| collusion | 8 | 3 | 12 |
| temporal | 6 | 2 | 9 |

| instance | caught | days to detect |
|---|---|---|
| C1-002 | no |  |
| C1-003 | no |  |
| C2-002 | yes | 29 |
| C2-003 | no |  |
| C3-002 | no |  |
| C3-003 | no |  |
| C4-002 | yes | 0 |
| C4-003 | yes | 12 |
| L1-002 | no |  |
| L1-003 | yes | 10 |
| L2-002 | yes | 6 |
| L2-003 | no |  |
| L3-002 | yes | 2 |
| L3-003 | no |  |
| L4-002 | no |  |
| L4-003 | no |  |
| L6-002 | no |  |
| L6-003 | no |  |
| L7-002 | no |  |
| L7-003 | yes | 12 |
| L8-002 | yes | 0 |
| L8-003 | yes | 7 |
| L9-002 | yes | 1 |
| L9-003 | no |  |
| T1-002 | no |  |
| T1-003 | no |  |
| T2-002 | yes | 0 |
| T2-003 | yes | 18 |
| T3-002 | no |  |
| T3-003 | no |  |

-> evaluation/report_finco_scores_test_twin_a_test.md
