"""Chapter 2: a business data analyst agent that learns from mistakes."""

from .analyst import answer_question
from .benchmark import BENCHMARK_VERSION, PASS_STANDARD, run_benchmark
from .dataset import load_csv
from .health_check import run_health_check
from .forecast import run_forecast
from .simulator import run_churn_warning, run_what_if
from .learning import run_learning_loop

__all__ = [
    "answer_question",
    "load_csv",
    "run_benchmark",
    "run_learning_loop",
    "run_health_check",
    "run_forecast",
    "run_churn_warning",
    "run_what_if",
    "BENCHMARK_VERSION",
    "PASS_STANDARD",
]
