# FinCo test: 95% intervals, paired bootstrap over employees (1000 resamples, 5 alerts a day)

| Detector | PR-AUC | 95% interval | Attack-day recall | 95% interval |
|---|---|---|---|---|
| IF | 0.109 | 0.049 - 0.199 | 23.8% | 12.6% - 35.7% |
| twin_v4 | 0.120 | 0.050 - 0.224 | 20.6% | 11.1% - 31.9% |
| fused2_v4 | 0.146 | 0.062 - 0.249 | 25.0% | 15.5% - 33.7% |
| fused4_v4 | 0.240 | 0.089 - 0.392 | 29.4% | 17.1% - 41.3% |

| Comparison | PR-AUC difference | 95% interval | first better in | Recall difference | 95% interval | first better in |
|---|---|---|---|---|---|---|
| fused4_v4 vs IF | +0.131 | +0.010 to +0.232 | 98% | +5.6% | -6.0% to +14.4% | 86% |
| fused4_v4 vs fused2_v4 | +0.094 | -0.011 to +0.185 | 96% | +4.4% | -0.9% to +9.5% | 94% |
| fused4_v4 vs twin_v4 | +0.120 | +0.010 to +0.213 | 99% | +8.8% | +0.7% to +16.5% | 98% |
