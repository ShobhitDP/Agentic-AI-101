# Chapter 5 sample run

```bash
$ python -m data_analyst --churn
Churn warning as of 2025-06-28: 2 customer(s) going quiet, monthly revenue at risk 8,912.74
  [AT_RISK] Northwind Retail: silent 19d vs own rhythm 8d (2.4x), last order 2025-06-09, monthly spend at risk 5,766.51
  [LIKELY_LOST] SDP Wholesale: silent 37d vs own rhythm 6d (5.7x), last order 2025-05-22, monthly spend at risk 3,146.24

$ python -m data_analyst --what-if
What-if scenarios (monthly revenue, assumptions stated):
  Raise prices 5%: 19,366.49 -> 19,826.45 (+459.95/month)
      assumption: elasticity -0.5: volume moves -2.5% for a +5% price move (assumption, change it and re-run)
  Discount 5%: 19,366.49 -> 18,858.12 (-508.37/month)
      assumption: elasticity -0.5: volume moves +2.5% for a -5% price move (assumption, change it and re-run)
  Lose biggest customer (Northwind Retail): 19,366.49 -> 14,409.52 (-4,956.97/month)
      assumption: Northwind Retail is 25.6% of recorded revenue; assumes no replacement sales
  Win back 2 at-risk customer(s): 19,366.49 -> 28,279.24 (+8,912.74/month)
      assumption: at-risk customers return to their own average monthly spend; assumes the win-back works, cost of winning back not included
  At-risk customers stay gone: 28,279.24 -> 19,366.49 (-8,912.74/month)
      assumption: their average monthly spend is already missing from recent months; shown so the cost of doing nothing is visible
```
