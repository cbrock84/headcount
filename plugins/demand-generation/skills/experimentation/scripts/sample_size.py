#!/usr/bin/env python3
"""Visitors needed per variant for an A/B test on a conversion rate, and how long that takes.

Uses the standard two-proportion formula with a two-sided test. The duration is rounded up to whole
weeks, with a minimum of one, because a test that stops mid-week measures the days it ran.

    python3 sample_size.py --baseline 0.10 --relative-lift 0.10 --daily-visitors 4000

Reads no files and makes no network calls. `--self-test` checks the arithmetic.
"""
import argparse
import json
import math
import statistics
import sys


def compute(baseline, relative_lift, daily_visitors, alpha, power, variants):
    if not 0 < baseline < 1:
        raise ValueError("baseline is a rate between 0 and 1, e.g. 0.04 for 4%")
    if relative_lift <= 0:
        raise ValueError("relative lift must be positive, e.g. 0.10 for a 10% improvement")
    target = baseline * (1 + relative_lift)
    if target >= 1:
        raise ValueError("baseline plus the lift reaches 100%")
    if not 0 < alpha < 1 or not 0 < power < 1 or variants < 2:
        raise ValueError("alpha and power are fractions between 0 and 1; variants is 2 or more")
    normal = statistics.NormalDist()
    z_alpha, z_power = normal.inv_cdf(1 - alpha / 2), normal.inv_cdf(power)
    pooled = (baseline + target) / 2
    top = (z_alpha * math.sqrt(2 * pooled * (1 - pooled))
           + z_power * math.sqrt(baseline * (1 - baseline) + target * (1 - target)))
    per_variant = math.ceil(top ** 2 / (target - baseline) ** 2)
    total = per_variant * variants
    result = {
        "baseline_rate": baseline,
        "rate_to_detect": round(target, 6),
        "visitors_per_variant": per_variant,
        "visitors_total": total,
        "significance_level": alpha,
        "power": power,
    }
    if daily_visitors:
        if daily_visitors <= 0:
            raise ValueError("daily visitors must be positive")
        # Rounded before the ceiling, so float error cannot turn exactly 15 weeks into 16.
        weeks = max(1, math.ceil(round(total / daily_visitors / 7, 9)))
        result["weeks_to_run"] = weeks
        result["days_to_run"] = weeks * 7
    return result


def self_test():
    # 10% to 11% at 5% significance and 80% power is the textbook 14,751 per variant.
    r = compute(0.10, 0.10, 4000, 0.05, 0.80, 2)
    assert r["visitors_per_variant"] == 14751, r
    assert r["visitors_total"] == 29502 and r["weeks_to_run"] == 2 and r["days_to_run"] == 14
    # A large effect still runs a full week.
    assert compute(0.20, 1.0, 100000, 0.05, 0.80, 2)["weeks_to_run"] == 1
    # Halving the lift roughly quadruples the sample.
    ratio = compute(0.10, 0.05, 0, 0.05, 0.80, 2)["visitors_per_variant"] / r["visitors_per_variant"]
    assert 3.8 < ratio < 4.2, ratio
    assert compute(0.10, 0.10, 0, 0.05, 0.80, 3)["visitors_total"] == 3 * 14751
    # 17,136 visitors at 163.2 a day is 105 days, exactly 15 weeks.
    r = compute(0.08, 0.15, 163.2, 0.05, 0.80, 2)
    assert (r["visitors_total"], r["weeks_to_run"]) == (17136, 15), r
    print("sample_size: self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baseline", type=float, help="current conversion rate, e.g. 0.04")
    parser.add_argument("--relative-lift", type=float,
                        help="smallest improvement worth detecting, relative, e.g. 0.10 for 10%%")
    parser.add_argument("--daily-visitors", type=float, default=0,
                        help="visitors entering the test per day, across all variants")
    parser.add_argument("--alpha", type=float, default=0.05, help="significance level, two-sided")
    parser.add_argument("--power", type=float, default=0.80)
    parser.add_argument("--variants", type=int, default=2, help="including the control")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.baseline is None or args.relative_lift is None:
        parser.error("--baseline and --relative-lift are required")
    try:
        result = compute(args.baseline, args.relative_lift, args.daily_visitors, args.alpha,
                         args.power, args.variants)
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    for key, value in result.items():
        print(f"{key.replace('_', ' '):<22} {value}")
    if args.variants > 2:
        print("note: with more than two variants, also correct the significance level for the "
              "number of comparisons")


if __name__ == "__main__":
    sys.exit(main())
