# FinCo test: 95% intervals, paired bootstrap over employees (1000 resamples, 5 alerts a day)

| Detector | PR-AUC | 95% interval | Attack-day recall | 95% interval |
|---|---|---|---|---|
| IF | 0.109 | 0.049 - 0.199 | 23.8% | 12.6% - 35.7% |
| twin_v3 | 0.122 | 0.051 - 0.220 | 21.2% | 11.9% - 31.3% |
| twin_v4 | 0.120 | 0.050 - 0.224 | 20.6% | 11.1% - 31.9% |
| fused_v3 | 0.141 | 0.059 - 0.240 | 23.8% | 14.3% - 32.6% |
| fused_v4 | 0.146 | 0.062 - 0.249 | 25.0% | 15.5% - 33.7% |

| Comparison | PR-AUC difference | 95% interval | first better in | Recall difference | 95% interval | first better in |
|---|---|---|---|---|---|---|
| twin_v3 vs IF | +0.013 | -0.034 to +0.058 | 71% | -2.5% | -10.9% to +5.7% | 25% |
| twin_v4 vs IF | +0.011 | -0.043 to +0.068 | 64% | -3.1% | -12.2% to +5.8% | 21% |
| fused_v3 vs IF | +0.032 | -0.008 to +0.065 | 94% | +0.0% | -6.4% to +5.3% | 44% |
| fused_v4 vs IF | +0.037 | -0.005 to +0.072 | 95% | +1.3% | -6.2% to +7.8% | 61% |
| fused_v4 vs twin_v4 | +0.026 | -0.014 to +0.061 | 89% | +4.4% | -2.7% to +10.8% | 88% |
| twin_v4 vs twin_v3 | -0.002 | -0.020 to +0.021 | 43% | -0.6% | -3.4% to +2.0% | 24% |
| fused_v4 vs fused_v3 | +0.005 | -0.002 to +0.013 | 93% | +1.3% | -1.2% to +3.8% | 78% |
