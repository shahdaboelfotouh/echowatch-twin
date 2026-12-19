# Evaluation: fused_split_val.csv on val (2026-04-01 .. 2026-04-30)

Employee-days: 5,015; visible attack days: 72 (1.44%); rows without a score (counted as 0): 0

## Ranking quality (visible attacks)

| metric | value | random |
|---|---|---|
| PR-AUC | 0.112 | 0.014 |
| ROC-AUC | 0.761 | 0.500 |

## Fixed alert budget: 5 alerts per day (2% of staff)

| metric | value |
|---|---|
| attack days alerted (recall) | 18 of 72 = 25.0% |
| alerts that are attack days (precision) | 12.3% |
| alerts on innocent-oddity days (B1-B10) | 11.6% |
| alerts per analyst-day | 4.9 |

## Attack instances caught (at least one attack day alerted)

| group | instances | caught | median days to detect |
|---|---|---|---|
| all visible | 15 | 7 | 3 |
| ai_leakage | 8 | 3 | 3 |
| collusion | 4 | 1 | 5 |
| temporal | 3 | 3 | 1 |

| instance | caught | days to detect |
|---|---|---|
| C1-001 | no |  |
| C2-001 | no |  |
| C3-001 | no |  |
| C4-001 | yes | 5 |
| L1-001 | yes | 3 |
| L2-001 | no |  |
| L3-001 | no |  |
| L4-001 | no |  |
| L6-001 | yes | 0 |
| L7-001 | yes | 10 |
| L8-001 | no |  |
| L9-001 | no |  |
| T1-001 | yes | 0 |
| T2-001 | yes | 11 |
| T3-001 | yes | 1 |

-> evaluation/report_fused_split_val_val.md
