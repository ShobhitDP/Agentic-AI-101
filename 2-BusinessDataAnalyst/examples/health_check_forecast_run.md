# Sample run: Business Health Check + Forecasting

On `data/sample_leaky_business.csv` (a business with planted leaks):

```
$ python -m data_analyst --csv data/sample_leaky_business.csv --health-check
Business Health Check - 3 finding(s), money at stake 176,808.75
  [MEDIUM] Anthony Retail is 45% of revenue - impact 99,252.80
  [HIGH] Discounts gave away 25.3% of list value - impact 75,167.20
  [MEDIUM] Delta Kettle has not sold in 273 days - impact 2,388.75

$ python -m data_analyst --csv data/sample_leaky_business.csv --forecast
Forecast 2026-01: 21,616.00 via naive (last month)
Backtest score 0.974 (standard 0.80) - passed
```

On the original `data/sample_sales.csv`, the health check finds only
1.7% discount leakage (1,965.20) and the forecast for 2025-07 is
23,250.40 with backtest score 0.830.
