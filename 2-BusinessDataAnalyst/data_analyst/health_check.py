"""Chapter 3: Business Health Check — find the money leaks, unprompted.

The analyst agent answers questions. The health check flips it: it scans the
sales CSV on its own and diagnoses problems the owner did not know to
ask about. Every finding carries computed evidence and a money impact
derived from the data — never invented. When a check cannot run (no
unit price, no dates), it says so instead of guessing.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from .dataset import Dataset


@dataclass
class Finding:
    check: str
    title: str
    severity: str  # high | medium | low
    money_impact: float
    evidence: dict
    recommendation: str

    def to_dict(self) -> dict:
        return {
            "check": self.check, "title": self.title, "severity": self.severity,
            "money_impact": round(self.money_impact, 2),
            "evidence": self.evidence, "recommendation": self.recommendation,
        }


@dataclass
class HealthCheckReport:
    findings: list[Finding] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def total_money_at_stake(self) -> float:
        return sum(f.money_impact for f in self.findings)

    def to_dict(self) -> dict:
        return {
            "findings": [f.to_dict() for f in self.findings],
            "skipped_checks": self.skipped,
            "total_money_at_stake": round(self.total_money_at_stake, 2),
        }


def _monthly(ds: Dataset) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for r in ds.records:
        if r.date:
            out[r.date.strftime("%Y-%m")] += r.revenue
    return dict(sorted(out.items()))


def check_discount_leakage(ds: Dataset, report: HealthCheckReport) -> None:
    priced = [r for r in ds.records if r.unit_price > 0]
    if not priced:
        report.skipped.append("discount leakage: no unit/list price column")
        return
    list_total = sum(r.quantity * r.unit_price for r in priced)
    given_away = sum(max(0.0, r.quantity * r.unit_price - r.revenue) for r in priced)
    if list_total <= 0 or given_away / list_total < 0.01:
        return
    by_customer: dict[str, float] = defaultdict(float)
    for r in priced:
        by_customer[r.customer] += max(0.0, r.quantity * r.unit_price - r.revenue)
    top = max(by_customer.items(), key=lambda kv: kv[1])
    pct = given_away / list_total * 100
    report.findings.append(Finding(
        "discount_leakage",
        f"Discounts gave away {pct:.1f}% of list value",
        "high" if pct >= 5 else "medium" if pct >= 2 else "low",
        given_away,
        {"list_value": round(list_total, 2), "discount_given": round(given_away, 2),
         "discount_pct": round(pct, 2), "biggest_recipient": top[0],
         "biggest_recipient_discount": round(top[1], 2)},
        "Set a discount ceiling and approval rule; review the biggest recipient first.",
    ))


def check_customer_concentration(ds: Dataset, report: HealthCheckReport) -> None:
    by_customer: dict[str, float] = defaultdict(float)
    for r in ds.records:
        by_customer[r.customer] += r.revenue
    total = sum(by_customer.values())
    if total <= 0 or len(by_customer) < 2:
        return
    top_name, top_rev = max(by_customer.items(), key=lambda kv: kv[1])
    share = top_rev / total
    if share < 0.35:
        return
    report.findings.append(Finding(
        "customer_concentration",
        f"{top_name} is {share * 100:.0f}% of revenue",
        "high" if share >= 0.5 else "medium",
        top_rev,
        {"customer": top_name, "customer_revenue": round(top_rev, 2),
         "share_pct": round(share * 100, 1), "total_revenue": round(total, 2),
         "customers": len(by_customer)},
        "Losing this one customer loses that share of revenue; grow the next two customers deliberately.",
    ))


def check_dead_products(ds: Dataset, report: HealthCheckReport, stale_days: int = 60) -> None:
    dated = [r for r in ds.records if r.date]
    if not dated:
        report.skipped.append("dead products: no dates")
        return
    latest = max(r.date for r in dated)
    last_sale: dict[str, object] = {}
    revenue: dict[str, float] = defaultdict(float)
    for r in dated:
        revenue[r.product] += r.revenue
        if r.product not in last_sale or r.date > last_sale[r.product]:
            last_sale[r.product] = r.date
    months = max(1, len(_monthly(ds)))
    for product, last in sorted(last_sale.items()):
        idle = (latest - last).days
        if idle >= stale_days:
            monthly_rate = revenue[product] / months
            report.findings.append(Finding(
                "dead_product",
                f"{product} has not sold in {idle} days",
                "medium",
                monthly_rate * (idle / 30.0),
                {"product": product, "last_sale": last.strftime("%Y-%m-%d"),
                 "idle_days": idle, "historical_revenue": round(revenue[product], 2)},
                "Clear stock, bundle it, or drop it — shelf/capital is tied up earning nothing.",
            ))


def check_margin_erosion(ds: Dataset, report: HealthCheckReport) -> None:
    dated = sorted((r for r in ds.records if r.date and r.quantity > 0), key=lambda r: r.date)
    if len(dated) < 8:
        report.skipped.append("margin erosion: too few dated records")
        return
    half = len(dated) // 2
    first, second = dated[:half], dated[half:]

    def margin(rows) -> float | None:
        rev = sum(r.revenue for r in rows)
        if any(r.cost > 0 for r in rows) and rev > 0:
            return (rev - sum(r.quantity * r.cost for r in rows)) / rev
        return None

    m1, m2 = margin(first), margin(second)
    if m1 is not None and m2 is not None:
        basis, v1, v2 = "gross margin", m1, m2
    else:  # fall back to effective price per unit
        def eff(rows):
            q = sum(r.quantity for r in rows)
            return sum(r.revenue for r in rows) / q if q else 0.0
        v1, v2 = eff(first), eff(second)
        basis = "effective price per unit"
        if v1 <= 0:
            return
        v1n, v2n = 1.0, v2 / v1
        drop = v1n - v2n
        if drop < 0.05:
            return
        impact = (v1 - v2) * sum(r.quantity for r in second)
        report.findings.append(Finding(
            "margin_erosion", f"{basis.capitalize()} fell {drop * 100:.1f}%",
            "high" if drop >= 0.15 else "medium", impact,
            {"basis": basis, "first_half": round(v1, 2), "second_half": round(v2, 2),
             "drop_pct": round(drop * 100, 1)},
            "Prices/discounts are drifting down; check recent deals before renewing them.",
        ))
        return
    drop = m1 - m2
    if drop < 0.03:
        return
    impact = drop * sum(r.revenue for r in second)
    report.findings.append(Finding(
        "margin_erosion", f"Gross margin fell {drop * 100:.1f} points",
        "high" if drop >= 0.10 else "medium", impact,
        {"basis": basis, "first_half_margin_pct": round(m1 * 100, 1),
         "second_half_margin_pct": round(m2 * 100, 1)},
        "Costs or discounting are eating margin; find which products moved.",
    ))


def check_seasonal_dips(ds: Dataset, report: HealthCheckReport) -> None:
    monthly = _monthly(ds)
    if len(monthly) < 4:
        report.skipped.append("seasonal dips: fewer than 4 months of data")
        return
    median = statistics.median(monthly.values())
    for month, rev in monthly.items():
        if median > 0 and rev < 0.75 * median:
            report.findings.append(Finding(
                "seasonal_dip", f"{month} revenue dipped {(1 - rev / median) * 100:.0f}% below median month",
                "medium", median - rev,
                {"month": month, "revenue": round(rev, 2), "median_month": round(median, 2)},
                "Plan stock/cash for this dip next cycle instead of being surprised by it.",
            ))


def run_health_check(ds: Dataset) -> HealthCheckReport:
    report = HealthCheckReport()
    check_discount_leakage(ds, report)
    check_customer_concentration(ds, report)
    check_dead_products(ds, report)
    check_margin_erosion(ds, report)
    check_seasonal_dips(ds, report)
    report.findings.sort(key=lambda f: -f.money_impact)
    return report
