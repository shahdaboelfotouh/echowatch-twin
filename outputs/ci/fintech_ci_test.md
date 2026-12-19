# fintech test, twin_score: paired bootstrap over users (500 resamples, top 1%)

| Run | AP | 95% interval | Insider-day recall | 95% interval |
|---|---|---|---|---|
| fintech_v2lite_rerun | 0.089 | 0.041 - 0.189 | 22.7% | 11.8% - 47.0% |
| fintech_v3 | 0.077 | 0.035 - 0.153 | 19.5% | 11.2% - 37.8% |
| fintech_v4 | 0.076 | 0.032 - 0.151 | 21.9% | 13.2% - 39.7% |

| Comparison | AP difference | 95% interval | later better in | Recall difference | 95% interval |
|---|---|---|---|---|---|
| fintech_v3 vs fintech_v2lite_rerun | -0.012 | -0.040 to +0.005 | 8% | -3.1% | -13.2% to +4.1% |
| fintech_v4 vs fintech_v3 | -0.001 | -0.014 to +0.010 | 41% | +2.3% | +0.0% to +4.9% |
