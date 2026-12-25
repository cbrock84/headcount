#!/usr/bin/env python3
"""Contribution, payback and lifetime value for one unit, from numbers you supply.

Everything is per unit per month. Lifetime value is summed month by month over a stated horizon
and never extended beyond it: a lifetime longer than your data is an assumption, and this makes you
type it.

    python3 unit_economics.py --price 79 --variable-cost 20 --cac 1150 --monthly-churn 0.026

Reads no files and makes no network calls. `--self-test` checks the arithmetic.
"""
import argparse
import json
import math
import sys


def compute(price, variable_cost, cac, monthly_churn, horizon_months):
    if price <= 0 or cac < 0 or variable_cost < 0:
        raise ValueError("price must be positive; costs cannot be negative")
    if not 0 <= monthly_churn < 1:
        raise ValueError("monthly churn is a fraction from 0 up to, not including, 1")
    if horizon_months < 1:
        raise ValueError("horizon must be at least one month")
    contribution = price - variable_cost
    keep = 1 - monthly_churn
    # A customer pays in the month they join, so month 0 counts in full.
    survival_months = horizon_months if monthly_churn == 0 else (1 - keep ** horizon_months) / monthly_churn
    lifetime_value = contribution * survival_months

    simple_payback = cac / contribution if contribution > 0 else None
    # Payback allowing for the customers who leave before paying it back. One customer pays
    # contribution / churn in the long run, so a cost of that or more is never paid back. The small
    # margin on both comparisons keeps float error from moving the answer.
    payback = None
    if contribution * (1 - 1e-9) > cac * monthly_churn:
        earned, alive = 0.0, 1.0
        for month in range(1, 1201):
            earned += contribution * alive
            alive *= keep
            if earned >= cac * (1 - 1e-9):
                payback = month
                break
    return {
        "contribution_per_month": round(contribution, 2),
        "contribution_margin": round(contribution / price, 4),
        "payback_months_ignoring_churn": None if simple_payback is None else round(simple_payback, 1),
        "payback_months_with_churn": payback,
        "expected_paying_months_within_horizon": round(survival_months, 1),
        "lifetime_value_within_horizon": round(lifetime_value, 2),
        "ltv_to_cac": None if cac == 0 else round(lifetime_value / cac, 2),
        "horizon_months": horizon_months,
    }


def self_test():
    r = compute(100, 20, 400, 0.0, 12)
    assert r["contribution_per_month"] == 80 and r["payback_months_ignoring_churn"] == 5.0
    assert r["payback_months_with_churn"] == 5 and r["lifetime_value_within_horizon"] == 960
    assert r["ltv_to_cac"] == 2.4
    # 50% monthly churn: paying months are 1 + .5 + .25 = 1.75 over three months.
    r = compute(100, 0, 150, 0.5, 3)
    assert r["expected_paying_months_within_horizon"] == 1.8 and r["lifetime_value_within_horizon"] == 175
    assert r["payback_months_with_churn"] == 2
    # Earnings converge on 200, so a 250 acquisition cost is never paid back.
    assert compute(100, 0, 250, 0.5, 36)["payback_months_with_churn"] is None
    assert compute(50, 60, 100, 0.02, 24)["payback_months_ignoring_churn"] is None
    # 4.90 a month pays back 39.20 in exactly 8 months.
    assert compute(9.90, 5.00, 39.20, 0.0, 36)["payback_months_with_churn"] == 8
    # 10 a month at 20% churn adds up to 50 and never reaches it.
    assert compute(10, 0, 50, 0.2, 36)["payback_months_with_churn"] is None
    assert math.isclose(compute(79, 20.54, 1150, 0.026, 36)["contribution_margin"], 0.74, abs_tol=1e-4)
    print("unit_economics: self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--price", type=float, help="revenue per unit per month")
    parser.add_argument("--variable-cost", type=float, help="costs that vary with the unit, per month")
    parser.add_argument("--cac", type=float, help="fully loaded cost to acquire one unit")
    parser.add_argument("--monthly-churn", type=float, help="fraction lost each month, e.g. 0.026")
    parser.add_argument("--horizon-months", type=int, default=36,
                        help="how far to count lifetime value; do not exceed your observed data")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if None in (args.price, args.variable_cost, args.cac, args.monthly_churn):
        parser.error("--price, --variable-cost, --cac and --monthly-churn are all required")
    try:
        result = compute(args.price, args.variable_cost, args.cac, args.monthly_churn, args.horizon_months)
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    for key, value in result.items():
        print(f"{key.replace('_', ' '):<40} {'never' if value is None else value}")


if __name__ == "__main__":
    sys.exit(main())
