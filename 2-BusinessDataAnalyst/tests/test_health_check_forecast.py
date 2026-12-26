import unittest
from datetime import datetime
from pathlib import Path

from data_analyst.dataset import Dataset, Record, load_csv
from data_analyst.health_check import run_health_check
from data_analyst.forecast import backtest, monthly_series, run_forecast

ROOT = Path(__file__).resolve().parent.parent


def rec(month, product="Widget", customer="Acme", qty=10, price=100, revenue=1000, cost=0):
    return Record(date=datetime(2025, month, 5), product=product, customer=customer,
                  quantity=qty, revenue=revenue, unit_price=price, cost=cost)


class HealthCheckTests(unittest.TestCase):
    def test_discount_leakage_computed(self):
        ds = Dataset([rec(1, revenue=700), rec(2, revenue=700)], {})
        report = run_health_check(ds)
        leak = [f for f in report.findings if f.check == "discount_leakage"]
        self.assertEqual(len(leak), 1)
        self.assertAlmostEqual(leak[0].money_impact, 600.0)  # 2 x (1000-700)
        self.assertEqual(leak[0].severity, "high")

    def test_concentration_flagged(self):
        ds = Dataset([rec(1, customer="Big", revenue=900), rec(1, customer="Small", revenue=100)], {})
        checks = [f.check for f in run_health_check(ds).findings]
        self.assertIn("customer_concentration", checks)

    def test_dead_product_flagged(self):
        rows = [rec(1, product="Old"), rec(6, product="New"), rec(12, product="New")]
        checks = [f.check for f in run_health_check(Dataset(rows, {})).findings]
        self.assertIn("dead_product", checks)

    def test_no_price_column_skips_honestly(self):
        ds = Dataset([rec(1, price=0)], {})
        self.assertTrue(any("discount" in s for s in run_health_check(ds).skipped))

    def test_leaky_sample_finds_planted_leaks(self):
        ds = load_csv(ROOT / "data" / "sample_leaky_business.csv")
        checks = {f.check for f in run_health_check(ds).findings}
        self.assertTrue({"discount_leakage", "customer_concentration", "dead_product"} <= checks)


class ForecastTests(unittest.TestCase):
    def test_backtest_scores_perfect_series(self):
        series = [(f"2025-{m:02d}", 1000.0) for m in range(1, 9)]
        result = backtest(series, "naive (last month)")
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.passed)

    def test_forecast_next_month_and_journey(self):
        ds = load_csv(ROOT / "data" / "sample_leaky_business.csv")
        report = run_forecast(ds)
        self.assertEqual(report.next_month, "2026-01")
        self.assertGreater(report.prediction, 0)
        self.assertTrue(report.journey)

    def test_learning_loop_switches_method_when_naive_fails(self):
        # Strong trend: naive always undershoots; trend method should win.
        rows = [rec(m, revenue=1000 * (2 ** (m - 1))) for m in range(1, 13)]
        report = run_forecast(Dataset(rows, {}))
        self.assertGreater(len(report.journey), 1)
        self.assertIn(report.method, {"growth trend"})

    def test_too_little_data_refused(self):
        with self.assertRaises(ValueError):
            run_forecast(Dataset([rec(1), rec(2)], {}))

    def test_monthly_series_sorted(self):
        ds = load_csv(ROOT / "data" / "sample_sales.csv")
        months = [m for m, _ in monthly_series(ds)]
        self.assertEqual(months, sorted(months))


if __name__ == "__main__":
    unittest.main()
