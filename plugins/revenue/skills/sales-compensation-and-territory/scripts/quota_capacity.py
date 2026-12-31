#!/usr/bin/env python3
"""Whether the quotas you plan to assign can produce the number the company needs.

Capacity is what the team will plausibly sell: assigned quota, times the attainment you actually
see, with new hires counted at the share of a full year they will be productive. Compare it with
the target before the plan is announced, not after the first missed quarter.

    python3 quota_capacity.py --target 6000000 --ramped-reps 6 --ramping-reps 2 \\
        --quota-per-rep 1000000 --expected-attainment 0.75 --ramp-factor 0.5

Reads no files and makes no network calls. `--self-test` checks the arithmetic.
"""
import argparse
import json
import math
import sys


def compute(target, ramped, ramping, quota, attainment, ramp_factor):
    if target <= 0 or quota <= 0:
        raise ValueError("target and quota per rep must be positive")
    if ramped < 0 or ramping < 0 or ramped + ramping == 0:
        raise ValueError("need at least one rep")
    if not 0 < attainment <= 2 or not 0 <= ramp_factor <= 1:
        raise ValueError("attainment is a fraction such as 0.75; ramp factor is from 0 to 1")
    effective = ramped + ramping * ramp_factor
    assigned = (ramped + ramping) * quota
    capacity = effective * quota * attainment
    # Rounded before the ceiling, so float error cannot turn exactly 25 reps into 26.
    needed = max(1, math.ceil(round(target / (quota * attainment), 9)))
    return {
        "effective_reps": round(effective, 2),
        "quota_assigned": round(assigned, 2),
        "over_assignment": round(assigned / target, 2),
        "expected_bookings": round(capacity, 2),
        "coverage_of_target": round(capacity / target, 2),
        "gap_to_target": round(max(0.0, target - capacity), 2),
        "ramped_reps_needed_at_this_quota": needed,
        "attainment_needed_from_this_team": round(target / (effective * quota), 2) if effective else None,
    }


def self_test():
    r = compute(6_000_000, 6, 2, 1_000_000, 0.75, 0.5)
    assert r["effective_reps"] == 7.0 and r["quota_assigned"] == 8_000_000
    assert r["over_assignment"] == 1.33 and r["expected_bookings"] == 5_250_000
    assert r["coverage_of_target"] == 0.88 and r["gap_to_target"] == 750_000
    assert r["ramped_reps_needed_at_this_quota"] == 8 and r["attainment_needed_from_this_team"] == 0.86
    assert compute(1_000_000, 2, 0, 1_000_000, 1.0, 0)["gap_to_target"] == 0
    # 25 reps at 70% of 700,000 make exactly 12,250,000.
    assert compute(12_250_000, 20, 0, 700_000, 0.7, 0)["ramped_reps_needed_at_this_quota"] == 25
    print("quota_capacity: self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=float, help="bookings the plan must produce in the period")
    parser.add_argument("--ramped-reps", type=float, default=0, help="reps productive for the full period")
    parser.add_argument("--ramping-reps", type=float, default=0, help="reps hired into the period")
    parser.add_argument("--quota-per-rep", type=float, help="quota for a fully ramped rep")
    parser.add_argument("--expected-attainment", type=float,
                        help="average share of quota reps actually hit, from history, e.g. 0.75")
    parser.add_argument("--ramp-factor", type=float, default=0.5,
                        help="share of a full period a ramping rep produces")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if None in (args.target, args.quota_per_rep, args.expected_attainment):
        parser.error("--target, --quota-per-rep and --expected-attainment are required")
    try:
        result = compute(args.target, args.ramped_reps, args.ramping_reps, args.quota_per_rep,
                         args.expected_attainment, args.ramp_factor)
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    for key, value in result.items():
        print(f"{key.replace('_', ' '):<36} {value}")


if __name__ == "__main__":
    sys.exit(main())
