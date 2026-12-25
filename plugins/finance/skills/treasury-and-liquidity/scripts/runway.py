#!/usr/bin/env python3
"""Months of cash left under the plan and under a downside you choose.

Walks the cash balance forward one month at a time. Revenue and costs can each grow or shrink by a
monthly rate, and the downside case cuts revenue by a stated share from month one.

    python3 runway.py --cash 1200000 --monthly-revenue 270000 --monthly-costs 420000 \\
        --downside-revenue-cut 0.2

Reads no files and makes no network calls. `--self-test` checks the arithmetic.
"""
import argparse
import json
import sys

LIMIT = 120


def months_left(cash, revenue, costs, revenue_growth, cost_growth):
    """Whole months the balance stays at or above zero, or None if it lasts past the limit."""
    # Float error can leave a balance that is exactly zero just below it.
    zero = -1e-9 * max(cash, revenue, costs)
    for month in range(1, LIMIT + 1):
        cash += revenue - costs
        if cash < zero:
            return month - 1
        revenue *= 1 + revenue_growth
        costs *= 1 + cost_growth
    return None


def compute(cash, revenue, costs, revenue_growth, cost_growth, downside_cut):
    if cash < 0 or revenue < 0 or costs < 0:
        raise ValueError("cash, revenue and costs cannot be negative")
    if not 0 <= downside_cut <= 1:
        raise ValueError("the downside revenue cut is a fraction from 0 to 1")
    if revenue_growth < -1 or cost_growth < -1:
        raise ValueError("a growth rate cannot be below -1, which is a fall to nothing")
    burn = costs - revenue
    return {
        "net_burn_first_month": round(burn, 2),
        "runway_months_plan": months_left(cash, revenue, costs, revenue_growth, cost_growth),
        "runway_months_downside": months_left(cash, revenue * (1 - downside_cut), costs,
                                              revenue_growth, cost_growth),
        "downside_revenue_cut": downside_cut,
        "limit_months": LIMIT,
    }


def self_test():
    r = compute(1000, 0, 100, 0, 0, 0)
    assert r["runway_months_plan"] == 10 and r["net_burn_first_month"] == 100
    r = compute(1000, 100, 200, 0, 0, 0.5)
    assert r["runway_months_plan"] == 10 and r["runway_months_downside"] == 6
    assert compute(1000, 200, 100, 0, 0, 0)["runway_months_plan"] is None
    # Costs double each month: 100, 200, 400 spend 700 by month three; month four needs 800 more.
    assert compute(1000, 0, 100, 0, 1.0, 0)["runway_months_plan"] == 3
    # 175,000 less 30% is 122,500, so 27,500 a month goes out and 1,100,000 lasts exactly 40 months.
    assert compute(1_100_000, 175_000, 150_000, 0, 0, 0.3)["runway_months_downside"] == 40
    for growth in ((-1.5, 0), (0, -3)):
        try:
            compute(1000, 0, 100, *growth, 0)
        except ValueError:
            continue
        raise AssertionError(growth)
    print("runway: self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cash", type=float, help="cash available today")
    parser.add_argument("--monthly-revenue", type=float, help="cash collected per month")
    parser.add_argument("--monthly-costs", type=float, help="cash paid out per month")
    parser.add_argument("--revenue-growth", type=float, default=0.0, help="monthly rate, e.g. 0.03")
    parser.add_argument("--cost-growth", type=float, default=0.0, help="monthly rate, e.g. 0.01")
    parser.add_argument("--downside-revenue-cut", type=float,
                        help="share of revenue lost in the downside case, e.g. 0.2")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if None in (args.cash, args.monthly_revenue, args.monthly_costs, args.downside_revenue_cut):
        parser.error("--cash, --monthly-revenue, --monthly-costs and --downside-revenue-cut are all "
                     "required; a runway with no downside case is half an answer")
    try:
        result = compute(args.cash, args.monthly_revenue, args.monthly_costs, args.revenue_growth,
                         args.cost_growth, args.downside_revenue_cut)
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    for key, value in result.items():
        shown = f"more than {LIMIT}" if value is None else value
        print(f"{key.replace('_', ' '):<28} {shown}")


if __name__ == "__main__":
    sys.exit(main())
