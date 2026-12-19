# cert test, twin_score: paired bootstrap over users (500 resamples, top 1%)

| Run | AP | 95% interval | Insider-day recall | 95% interval |
|---|---|---|---|---|
| r4.2_v2lite_rerun | 0.020 | 0.011 - 0.038 | 8.0% | 4.2% - 14.4% |
| r4.2_v3 | 0.044 | 0.025 - 0.072 | 14.9% | 9.2% - 23.0% |
| r4.2_v4 | 0.050 | 0.028 - 0.083 | 18.3% | 10.9% - 27.3% |

| Comparison | AP difference | 95% interval | later better in | Recall difference | 95% interval |
|---|---|---|---|---|---|
| r4.2_v3 vs r4.2_v2lite_rerun | +0.023 | +0.006 to +0.045 | 99% | +7.0% | +3.7% to +10.6% |
| r4.2_v4 vs r4.2_v3 | +0.006 | -0.004 to +0.020 | 85% | +3.4% | -0.7% to +7.0% |
