"""CLI: ask questions, run the benchmark, watch the agent learn.

    python -m data_analyst                      # demo on sample data
    python -m data_analyst --csv my_sales.csv --question "Top product?"
    python -m data_analyst --csv my_sales.csv --benchmark
    python -m data_analyst --learn              # score journey
    python -m data_analyst --json               # machine-readable (CI)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import analyst, benchmark, forecast, health_check, learning, simulator
from .dataset import load_csv

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample_sales.csv"
DEMO_QUESTIONS = [
    "What is the total revenue?",
    "Which product has the highest revenue?",
    "Who is the best customer by revenue?",
    "How much did revenue grow in the latest month?",
    "What is the returns rate?",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="data_analyst", description="Business data analyst agent")
    parser.add_argument("--csv", default=str(SAMPLE), help="sales CSV to analyse (default: bundled sample)")
    parser.add_argument("--question", help="ask one question about the CSV")
    parser.add_argument("--benchmark", action="store_true", help="run Benchmark v1")
    parser.add_argument("--health-check", action="store_true", help="Business Health Check: scan for money leaks")
    parser.add_argument("--forecast", action="store_true", help="backtested next-month forecast")
    parser.add_argument("--churn", action="store_true", help="customer churn warning: who is going quiet")
    parser.add_argument("--what-if", action="store_true", help="what-if scenarios: price, discount, lose/win customers")
    parser.add_argument("--price-change", type=float, default=5.0, help="price change %% for --what-if (default 5)")
    parser.add_argument("--elasticity", type=float, default=simulator.DEFAULT_ELASTICITY, help="volume response assumption for --what-if")
    parser.add_argument("--learn", action="store_true", help="run the learning loop and show the score journey")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args(argv)

    ds = load_csv(args.csv)
    if not ds.records:
        print(f"No records found in {args.csv}", file=sys.stderr)
        return 2

    if args.question:
        answer = analyst.answer_question(ds, args.question)
        print(json.dumps({"question": args.question, "answer": answer.text}, indent=2) if args.json else answer.text)
        return 0

    if args.health_check:
        rep = health_check.run_health_check(ds)
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            print(f"Business Health Check - {len(rep.findings)} finding(s), money at stake {rep.total_money_at_stake:,.2f}")
            for f in rep.findings:
                print(f"  [{f.severity.upper()}] {f.title} - impact {f.money_impact:,.2f}")
                print(f"      evidence: {f.evidence}")
                print(f"      fix: {f.recommendation}")
            for skipped in rep.skipped:
                print(f"  [SKIPPED] {skipped}")
        return 0

    if args.forecast:
        try:
            rep = forecast.run_forecast(ds)
        except ValueError as exc:
            print(str(exc), file=sys.stderr); return 2
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            print(f"Forecast {rep.next_month}: {rep.prediction:,.2f} via {rep.method}")
            print(f"Backtest score {rep.backtest_score:.3f} (standard {forecast.FORECAST_PASS_STANDARD:.2f}) - {'passed' if rep.passed else 'below standard, trust with care'}")
            for r in rep.journey:
                print(f"  tried {r.method}: score {r.score:.3f} (MAPE {r.mape * 100:.1f}%)")
            for lesson in rep.lessons:
                print(f"  lesson: {lesson}")
        return 0 if rep.passed else 1

    if args.churn:
        rep = simulator.run_churn_warning(ds)
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            print(f"Churn warning as of {rep.as_of}: {len(rep.at_risk)} customer(s) going quiet, "
                  f"monthly revenue at risk {rep.monthly_revenue_at_risk:,.2f}")
            for c in rep.at_risk:
                print(f"  [{c.status.upper()}] {c.customer}: silent {c.silent_days}d vs own rhythm "
                      f"{c.rhythm_days:.0f}d ({c.silence_multiple:.1f}x), last order {c.last_order}, "
                      f"monthly spend at risk {c.monthly_spend:,.2f}")
            for skipped in rep.skipped:
                print(f"  [SKIPPED] {skipped}")
        return 0

    if args.what_if:
        scenarios = simulator.run_what_if(ds, price_change_pct=args.price_change, elasticity=args.elasticity)
        if args.json:
            print(json.dumps([s.to_dict() for s in scenarios], indent=2))
        else:
            print("What-if scenarios (monthly revenue, assumptions stated):")
            for s in scenarios:
                print(f"  {s.name}: {s.monthly_revenue_before:,.2f} -> {s.monthly_revenue_after:,.2f} "
                      f"({s.monthly_change:+,.2f}/month)")
                print(f"      assumption: {s.assumption}")
        return 0

    report = benchmark.run_benchmark(ds, "analyst-agent", lambda q: analyst.answer_question(ds, q))
    journey = learning.run_learning_loop(ds) if (args.learn or not args.benchmark) else []

    if args.json:
        print(json.dumps({"benchmark": report.to_dict(), "learning_journey": [r.to_dict() for r in journey]}, indent=2))
        return 0 if report.passed else 1

    print(f"Business data analyst agent - {args.csv} ({len(ds.records)} records)\n")
    for question in DEMO_QUESTIONS:
        print(f"Q: {question}\nA: {analyst.answer_question(ds, question).text}\n")

    print(f"Benchmark {report.version} (pass standard {benchmark.PASS_STANDARD:.2f}, not perfection):")
    for result in report.results:
        mark = "PASS" if result.passed else "FAIL"
        print(f"  [{mark}] {result.id}: {result.score:.2f}")
    print(f"  Mean score: {report.mean_score:.2f} - {'passed' if report.passed else 'below standard'}\n")

    if journey:
        print("Learning loop (flawed agent improves from its mistakes):")
        for r in journey:
            print(f"  Round {r.round}: {r.mean_score:.3f} {'- standard met, stopping' if r.passed else '- below standard'}")
            for lesson in r.lessons_learned:
                print(f"    Lesson learned: {lesson}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
