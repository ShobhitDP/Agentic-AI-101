"""Chapter 5: What-if simulator + customer churn warning.

Chapter 4 forecasts what will probably happen if nothing changes.
This chapter asks the owner's real questions:

  "What if I raise prices 5%? Give 10% discount? Lose my biggest
   customer? Which customers are quietly going away?"

Two tools, one idea — every answer is computed from the CSV and
labelled with its assumption, never presented as a promise:

1. Churn warning. Each repeat customer has a normal buying rhythm
   (median gap between orders). If they have been silent much longer
   than their own rhythm, they are flagged — with the revenue at
   risk (their average monthly spend) and the evidence. A customer
   who buys every week and vanished for a month is a warning; a
   customer who buys twice a year is not. Rhythm is personal, so
   the benchmark is the customer's own history, not a fixed
   "inactive for 30 days" rule.

2. What-if scenarios. Price change, discount, losing a customer,
   winning back at-risk customers. Volume response to price uses a
   stated elasticity assumption (default -0.5: a 10% price rise
   costs 5% of volume) because the CSV alone cannot prove how
   customers will react — the assumption is printed on every
   result so the owner can change it and re-run. Honest ranges,
   not false precision.

Skipped, never guessed: no dates -> no churn; one order -> no
rhythm; no cost column -> profit impact reported as revenue only.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from .dataset import Dataset

SIMULATOR_VERSION = "Simulator v1"
DEFAULT_ELASTICITY = -0.5  # 10% price up -> 5% volume down; stated, changeable
AT_RISK_MULTIPLE = 2.0     # silent > 2x own rhythm = at risk
LOST_MULTIPLE = 4.0        # silent > 4x own rhythm = likely lost


@dataclass
class CustomerRisk:
    customer: str
    orders: int
    total_revenue: float
    monthly_spend: float
    rhythm_days: float
    silent_days: int
    silence_multiple: float
    status: str  # active | at_risk | likely_lost
    last_order: str

    def to_dict(self) -> dict:
        return {
            "customer": self.customer,
            "orders": self.orders,
            "total_revenue": round(self.total_revenue, 2),
            "monthly_spend_at_risk": round(self.monthly_spend, 2),
            "rhythm_days": round(self.rhythm_days, 1),
            "silent_days": self.silent_days,
            "silence_multiple": round(self.silence_multiple, 2),
            "status": self.status,
            "last_order": self.last_order,
        }


@dataclass
class ChurnReport:
    as_of: str
    customers: list[CustomerRisk] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def at_risk(self) -> list[CustomerRisk]:
        return [c for c in self.customers if c.status != "active"]

    @property
    def monthly_revenue_at_risk(self) -> float:
        return sum(c.monthly_spend for c in self.at_risk)

    def to_dict(self) -> dict:
        return {
            "benchmark": SIMULATOR_VERSION,
            "as_of": self.as_of,
            "monthly_revenue_at_risk": round(self.monthly_revenue_at_risk, 2),
            "at_risk": [c.to_dict() for c in self.at_risk],
            "active_count": len(self.customers) - len(self.at_risk),
            "skipped": self.skipped,
        }


def run_churn_warning(ds: Dataset, as_of: datetime | None = None) -> ChurnReport:
    dated = [r for r in ds.records if r.date]
    if not dated:
        return ChurnReport(as_of="", skipped=["churn warning needs dated sales; skipped, not guessed"])
    as_of = as_of or max(r.date for r in dated)
    by_customer: dict[str, list] = defaultdict(list)
    for r in dated:
        by_customer[r.customer].append(r)

    customers: list[CustomerRisk] = []
    skipped: list[str] = []
    for name, records in sorted(by_customer.items()):
        records.sort(key=lambda r: r.date)
        if len(records) < 3:
            skipped.append(f"{name}: only {len(records)} order(s), no rhythm yet; skipped")
            continue
        gaps = [(b.date - a.date).days for a, b in zip(records, records[1:]) if (b.date - a.date).days > 0]
        if not gaps:
            skipped.append(f"{name}: all orders same day, no rhythm; skipped")
            continue
        rhythm = statistics.median(gaps)
        silent = (as_of - records[-1].date).days
        multiple = silent / rhythm if rhythm else 0.0
        span_months = max(1.0, (records[-1].date - records[0].date).days / 30.44)
        total = sum(r.revenue for r in records)
        status = "likely_lost" if multiple > LOST_MULTIPLE else "at_risk" if multiple > AT_RISK_MULTIPLE else "active"
        customers.append(CustomerRisk(
            customer=name, orders=len(records), total_revenue=total,
            monthly_spend=total / span_months, rhythm_days=rhythm,
            silent_days=silent, silence_multiple=multiple, status=status,
            last_order=records[-1].date.strftime("%Y-%m-%d"),
        ))
    customers.sort(key=lambda c: -c.monthly_spend)
    return ChurnReport(as_of=as_of.strftime("%Y-%m-%d"), customers=customers, skipped=skipped)


@dataclass
class Scenario:
    name: str
    assumption: str
    monthly_revenue_before: float
    monthly_revenue_after: float

    @property
    def monthly_change(self) -> float:
        return self.monthly_revenue_after - self.monthly_revenue_before

    def to_dict(self) -> dict:
        return {
            "scenario": self.name,
            "assumption": self.assumption,
            "monthly_revenue_before": round(self.monthly_revenue_before, 2),
            "monthly_revenue_after": round(self.monthly_revenue_after, 2),
            "monthly_change": round(self.monthly_change, 2),
        }


def _monthly_revenue(ds: Dataset) -> float:
    dated = [r for r in ds.records if r.date]
    if not dated:
        return sum(r.revenue for r in ds.records)
    months = {(r.date.year, r.date.month) for r in dated}
    return sum(r.revenue for r in dated) / max(1, len(months))


def run_what_if(ds: Dataset, price_change_pct: float = 5.0,
                elasticity: float = DEFAULT_ELASTICITY) -> list[Scenario]:
    """Price, discount, lose-biggest and win-back scenarios.

    Every result carries its assumption in plain words. Elasticity is
    an assumption the owner sets, not a fact the CSV can prove.
    """
    base = _monthly_revenue(ds)
    scenarios: list[Scenario] = []

    for label, pct in ((f"Raise prices {price_change_pct:g}%", price_change_pct),
                       (f"Discount {price_change_pct:g}%", -price_change_pct)):
        volume_factor = 1 + elasticity * pct / 100
        after = base * (1 + pct / 100) * max(0.0, volume_factor)
        scenarios.append(Scenario(
            name=label,
            assumption=f"elasticity {elasticity:g}: volume moves {elasticity * pct:+.1f}% "
                       f"for a {pct:+g}% price move (assumption, change it and re-run)",
            monthly_revenue_before=base, monthly_revenue_after=after,
        ))

    by_customer: dict[str, float] = defaultdict(float)
    for r in ds.records:
        by_customer[r.customer] += r.revenue
    if by_customer:
        biggest, biggest_total = max(by_customer.items(), key=lambda kv: kv[1])
        total = sum(by_customer.values()) or 1.0
        scenarios.append(Scenario(
            name=f"Lose biggest customer ({biggest})",
            assumption=f"{biggest} is {biggest_total / total * 100:.1f}% of recorded revenue; "
                       "assumes no replacement sales",
            monthly_revenue_before=base,
            monthly_revenue_after=base * (1 - biggest_total / total),
        ))

    churn = run_churn_warning(ds)
    if churn.at_risk:
        scenarios.append(Scenario(
            name=f"Win back {len(churn.at_risk)} at-risk customer(s)",
            assumption="at-risk customers return to their own average monthly spend; "
                       "assumes the win-back works, cost of winning back not included",
            monthly_revenue_before=base,
            monthly_revenue_after=base + churn.monthly_revenue_at_risk,
        ))
        scenarios.append(Scenario(
            name="At-risk customers stay gone",
            assumption="their average monthly spend is already missing from recent months; "
                       "shown so the cost of doing nothing is visible",
            monthly_revenue_before=base + churn.monthly_revenue_at_risk,
            monthly_revenue_after=base,
        ))
    return scenarios
