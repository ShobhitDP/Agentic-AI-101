"""Chapter 5 tests: churn warning + what-if simulator."""

import unittest
from datetime import datetime, timedelta

from data_analyst.dataset import Dataset, Record
from data_analyst.simulator import run_churn_warning, run_what_if


def make_ds(rows):
    return Dataset(records=rows, columns={})


def weekly(customer, start, weeks, amount=100.0):
    return [Record(date=start + timedelta(weeks=i), product="Widget", customer=customer,
                   quantity=1, revenue=amount) for i in range(weeks)]


class ChurnWarningTest(unittest.TestCase):
    def setUp(self):
        start = datetime(2025, 1, 6)
        rows = []
        rows += weekly("Loyal Weekly", start, 20)                 # active to the end
        rows += weekly("Gone Quiet", start, 10)                   # stops ~10 weeks early
        rows += weekly("Slow But Steady", start, 3, amount=900)   # few orders, long gaps
        rows[-3:] = [Record(date=start + timedelta(days=d), product="Widget",
                            customer="Slow But Steady", quantity=1, revenue=900)
                     for d in (0, 60, 120)]
        self.ds = make_ds(rows)

    def test_quiet_customer_flagged_by_own_rhythm(self):
        rep = run_churn_warning(self.ds)
        flagged = {c.customer: c for c in rep.at_risk}
        self.assertIn("Gone Quiet", flagged)
        self.assertGreater(flagged["Gone Quiet"].silence_multiple, 4)
        self.assertNotIn("Loyal Weekly", flagged)

    def test_revenue_at_risk_is_monthly_spend(self):
        rep = run_churn_warning(self.ds)
        self.assertGreater(rep.monthly_revenue_at_risk, 0)
        self.assertAlmostEqual(
            rep.monthly_revenue_at_risk,
            sum(c.monthly_spend for c in rep.at_risk), places=6)

    def test_no_dates_skipped_not_guessed(self):
        ds = make_ds([Record(date=None, product="W", customer="C", quantity=1, revenue=10)])
        rep = run_churn_warning(ds)
        self.assertEqual(rep.customers, [])
        self.assertTrue(rep.skipped)

    def test_one_order_customer_skipped(self):
        ds = make_ds(weekly("Regular", datetime(2025, 1, 6), 10) +
                     [Record(date=datetime(2025, 1, 6), product="W", customer="One Timer",
                             quantity=1, revenue=50)])
        rep = run_churn_warning(ds)
        self.assertTrue(any("One Timer" in s for s in rep.skipped))


class WhatIfTest(unittest.TestCase):
    def setUp(self):
        start = datetime(2025, 1, 6)
        rows = weekly("Big Customer", start, 20, amount=300)
        rows += weekly("Small Customer", start, 20, amount=100)
        self.ds = make_ds(rows)

    def test_price_rise_uses_stated_elasticity(self):
        scenarios = {s.name: s for s in run_what_if(self.ds, price_change_pct=10, elasticity=-0.5)}
        rise = scenarios["Raise prices 10%"]
        # +10% price, -5% volume -> revenue x1.10 x0.95 = x1.045
        self.assertAlmostEqual(rise.monthly_revenue_after,
                               rise.monthly_revenue_before * 1.045, places=6)
        self.assertIn("elasticity", rise.assumption)

    def test_discount_needs_volume_to_pay(self):
        scenarios = {s.name: s for s in run_what_if(self.ds, price_change_pct=10, elasticity=-0.5)}
        discount = scenarios["Discount 10%"]
        self.assertLess(discount.monthly_change, 0)  # +5% volume does not cover -10% price

    def test_lose_biggest_customer(self):
        scenarios = run_what_if(self.ds)
        lose = [s for s in scenarios if s.name.startswith("Lose biggest")][0]
        self.assertIn("Big Customer", lose.name)
        self.assertAlmostEqual(lose.monthly_change,
                               -lose.monthly_revenue_before * 0.75, places=4)

    def test_every_scenario_states_assumption(self):
        for s in run_what_if(self.ds):
            self.assertTrue(s.assumption.strip())


if __name__ == "__main__":
    unittest.main()
