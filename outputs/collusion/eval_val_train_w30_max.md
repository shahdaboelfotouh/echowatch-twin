# Evaluation: collusion_w30_max_val.csv on val (2026-04-01 .. 2026-04-30)

Employee-days: 5,015; visible attack days: 72 (1.44%); rows without a score (counted as 0): 1

## Ranking quality (visible attacks)

| metric | value | random |
|---|---|---|
| PR-AUC | 0.021 | 0.014 |
| ROC-AUC | 0.550 | 0.500 |

## Fixed alert budget: 5 alerts per day (2% of staff)

| metric | value |
|---|---|
| attack days alerted (recall) | 9 of 72 = 12.5% |
| alerts that are attack days (precision) | 6.2% |
| alerts on innocent-oddity days (B1-B10) | 7.5% |
| alerts per analyst-day | 4.9 |

## Attack instances caught (at least one attack day alerted)

| group | instances | caught | median days to detect |
|---|---|---|---|
| all visible | 15 | 5 | 4 |
| ai_leakage | 8 | 0 | - |
| collusion | 4 | 4 | 5 |
| temporal | 3 | 1 | 4 |

| instance | caught | days to detect |
|---|---|---|
| C1-001 | yes | 7 |
| C2-001 | yes | 14 |
| C3-001 | yes | 3 |
| C4-001 | yes | 2 |
| L1-001 | no |  |
| L2-001 | no |  |
| L3-001 | no |  |
| L4-001 | no |  |
| L6-001 | no |  |
| L7-001 | no |  |
| L8-001 | no |  |
| L9-001 | no |  |
| T1-001 | no |  |
| T2-001 | no |  |
| T3-001 | yes | 4 |

-> evaluation/report_collusion_w30_max_val_val.md
