# Evaluation: finco_scores_test_twin.csv on test (2026-05-01 .. 2026-06-30)

Employee-days: 9,046; visible attack days: 160 (1.77%); rows without a score (counted as 0): 71

## Ranking quality (visible attacks)

| metric | value | random |
|---|---|---|
| PR-AUC | 0.120 | 0.018 |
| ROC-AUC | 0.687 | 0.500 |

## Fixed alert budget: 5 alerts per day (2% of staff)

| metric | value |
|---|---|
| attack days alerted (recall) | 33 of 160 = 20.6% |
| alerts that are attack days (precision) | 11.1% |
| alerts on innocent-oddity days (B1-B10) | 5.4% |
| alerts per analyst-day | 4.9 |

## Attack instances caught (at least one attack day alerted)

| group | instances | caught | median days to detect |
|---|---|---|---|
| all visible | 30 | 19 | 5 |
| ai_leakage | 16 | 9 | 2 |
| collusion | 8 | 4 | 12 |
| temporal | 6 | 6 | 12 |

| instance | caught | days to detect |
|---|---|---|
| C1-002 | no |  |
| C1-003 | yes | 19 |
| C2-002 | yes | 28 |
| C2-003 | no |  |
| C3-002 | no |  |
| C3-003 | no |  |
| C4-002 | yes | 3 |
| C4-003 | yes | 5 |
| L1-002 | yes | 13 |
| L1-003 | no |  |
| L2-002 | no |  |
| L2-003 | no |  |
| L3-002 | yes | 2 |
| L3-003 | no |  |
| L4-002 | no |  |
| L4-003 | no |  |
| L6-002 | yes | 0 |
| L6-003 | yes | 0 |
| L7-002 | yes | 0 |
| L7-003 | yes | 4 |
| L8-002 | yes | 6 |
| L8-003 | yes | 0 |
| L9-002 | yes | 5 |
| L9-003 | no |  |
| T1-002 | yes | 22 |
| T1-003 | yes | 24 |
| T2-002 | yes | 0 |
| T2-003 | yes | 0 |
| T3-002 | yes | 13 |
| T3-003 | yes | 10 |

-> evaluation/report_finco_scores_test_twin_test.md
