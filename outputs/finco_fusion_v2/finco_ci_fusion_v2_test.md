# FinCo test: 95% intervals, paired bootstrap over employees (1000 resamples, 5 alerts a day)

| Detector | PR-AUC | 95% interval | Attack-day recall | 95% interval |
|---|---|---|---|---|
| IF | 0.109 | 0.049 - 0.199 | 23.8% | 12.6% - 35.7% |
| F5 | 0.249 | 0.101 - 0.395 | 29.4% | 17.9% - 40.3% |
| F7 | 0.061 | 0.029 - 0.100 | 8.8% | 2.9% - 16.4% |

| Comparison | PR-AUC difference | 95% interval | first better in | Recall difference | 95% interval | first better in |
|---|---|---|---|---|---|---|
| F7 vs IF | -0.049 | -0.124 to +0.001 | 3% | -15.0% | -28.9% to +0.9% | 3% |
| F7 vs F5 | -0.189 | -0.314 to -0.062 | 0% | -20.6% | -34.7% to -4.3% | 1% |
