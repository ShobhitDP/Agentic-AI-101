"""Chapter 4: Forecasting that proves itself before it predicts.

A forecast you cannot check is a guess with a chart. So this chapter
backtests first: hide the last months, predict them from the earlier
data (rolling origin), and score each method against reality.
Score = 1 - MAPE, pass standard 0.80 (average error under 20%) —
the same chosen-benchmark idea as Chapter 2, not perfection.
The learning loop tries methods, reads its specific mistakes
("trend overshot by 31% in 2025-05"), and switches method until the
standard is met or methods run out. Only then does it forecast the
next month, with the backtest score attached so the owner knows how
much to trust it.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from .dataset import Dataset

FORECAST_BENCHMARK_VERSION = "Forecast Benchmark v1"
FORECAST_PASS_STANDARD = 0.80


def monthly_series(ds: Dataset) -> list[tuple[str, float]]:
    out: dict[str, float] = defaultdict(float)
    for r in ds.records:
        if r.date:
            out[r.date.strftime("%Y-%m")] += r.revenue
    return sorted(out.items())


def _naive(history: list[float]) -> float:
    return history[-1]


def _moving_average(history: list[float], window: int = 3) -> float:
    return statistics.mean(history[-window:])


def _linear_trend(history: list[float]) -> float:
    n = len(history)
    xs = list(range(n))
    mx, my = statistics.mean(xs), statistics.mean(history)
    denom = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, history)) / denom if denom else 0.0
    return max(0.0, my + slope * (n - mx))


def _growth_trend(history: list[float]) -> float:
    ratios = [b / a for a, b in zip(history, history[1:]) if a > 0]
    if not ratios:
        return history[-1]
    growth = statistics.median(ratios[-6:])
    return history[-1] * min(max(growth, 0.5), 2.0)


def _seasonal_naive(history: list[float]) -> float:
    return history[-12] if len(history) >= 12 else history[-1]


METHODS = {
    "naive (last month)": _naive,
    "moving average (3m)": _moving_average,
    "linear trend": _linear_trend,
    "growth trend": _growth_trend,
    "seasonal naive (same month last year)": _seasonal_naive,
}


@dataclass
class BacktestResult:
    method: str
    mape: float
    score: float
    mistakes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.score >= FORECAST_PASS_STANDARD

    def to_dict(self) -> dict:
        return {"method": self.method, "mape": round(self.mape, 4),
                "score": round(self.score, 4), "passed": self.passed,
                "mistakes": self.mistakes}


def backtest(series: list[tuple[str, float]], method: str, holdout: int = 3) -> BacktestResult:
    """Rolling-origin: predict each of the last `holdout` months from prior data only."""
    values = [v for _, v in series]
    fn = METHODS[method]
    errors, mistakes = [], []
    start = max(2, len(values) - holdout)
    for i in range(start, len(values)):
        predicted = fn(values[:i])
        actual = values[i]
        if actual == 0:
            continue
        err = abs(predicted - actual) / actual
        errors.append(err)
        if err > 0.20:
            direction = "overshot" if predicted > actual else "undershot"
            mistakes.append(
                f"{method} {direction} {series[i][0]} by {err * 100:.0f}% "
                f"(predicted {predicted:,.2f}, actual {actual:,.2f})"
            )
    mape = statistics.mean(errors) if errors else 1.0
    return BacktestResult(method, mape, max(0.0, 1.0 - mape), mistakes)


@dataclass
class ForecastReport:
    next_month: str
    prediction: float
    method: str
    backtest_score: float
    passed: bool
    journey: list[BacktestResult] = field(default_factory=list)
    lessons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "benchmark": FORECAST_BENCHMARK_VERSION,
            "pass_standard": FORECAST_PASS_STANDARD,
            "next_month": self.next_month,
            "prediction": round(self.prediction, 2),
            "method": self.method,
            "backtest_score": round(self.backtest_score, 4),
            "passed": self.passed,
            "journey": [r.to_dict() for r in self.journey],
            "lessons": self.lessons,
        }


def _next_month(label: str) -> str:
    year, month = int(label[:4]), int(label[5:7])
    return f"{year + (month == 12):04d}-{month % 12 + 1:02d}"


def run_forecast(ds: Dataset, holdout: int = 3) -> ForecastReport:
    series = monthly_series(ds)
    if len(series) < 4:
        raise ValueError("forecasting needs at least 4 months of dated sales")
    values = [v for _, v in series]
    # Learning loop: start naive, read mistakes, switch method, stop at standard.
    order = ["naive (last month)", "moving average (3m)", "linear trend", "growth trend",
             "seasonal naive (same month last year)"]
    journey: list[BacktestResult] = []
    lessons: list[str] = []
    best: BacktestResult | None = None
    for method in order:
        if method.startswith("seasonal") and len(values) < 14:
            lessons.append("seasonal naive needs 14+ months; skipped, not guessed")
            continue
        result = backtest(series, method, holdout)
        journey.append(result)
        if best is None or result.score > best.score:
            best = result
        if result.passed:
            lessons.append(f"{method} met the {FORECAST_PASS_STANDARD:.2f} standard; stopping")
            break
        lessons.extend(result.mistakes or [f"{method} below standard; trying another method"])
    assert best is not None
    prediction = METHODS[best.method](values)
    return ForecastReport(
        next_month=_next_month(series[-1][0]),
        prediction=prediction,
        method=best.method,
        backtest_score=best.score,
        passed=best.passed,
        journey=journey,
        lessons=lessons,
    )
