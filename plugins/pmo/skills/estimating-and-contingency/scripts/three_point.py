#!/usr/bin/env python3
"""Roll three-point estimates up into a total with a range.

Each work item gets an optimistic, a most likely and a pessimistic figure. The script applies the
usual weighting (optimistic + 4 x most likely + pessimistic, over 6) and combines the items two
ways: as if their overruns were unrelated, and as if they all moved together. Real projects sit
between the two, and nearer the second than people expect.

    python3 three_point.py --item "integrations,40,60,120" --item "data migration,30,50,110"

Units are whatever you put in: days, dollars, points. Reads no files and makes no network calls.
`--self-test` checks the arithmetic.
"""
import argparse
import json
import math
import sys

# Standard normal quantiles for the confidence levels reported.
Z = {"p50": 0.0, "p80": 0.8416, "p90": 1.2816}


def parse_item(text):
    parts = [part.strip() for part in text.rsplit(",", 3)]
    if len(parts) != 4:
        raise ValueError(f"an item is 'name,optimistic,most likely,pessimistic': {text!r}")
    try:
        low, likely, high = (float(part) for part in parts[1:])
    except ValueError:
        raise ValueError(f"the three figures must be numbers: {text!r}") from None
    if not 0 <= low <= likely <= high:
        raise ValueError(f"need optimistic <= most likely <= pessimistic, all 0 or more: {text!r}")
    return parts[0], low, likely, high


def compute(items):
    if not items:
        raise ValueError("give at least one --item")
    rows, mean, variance, spread = [], 0.0, 0.0, 0.0
    for name, low, likely, high in items:
        expected = (low + 4 * likely + high) / 6
        deviation = (high - low) / 6
        rows.append({"item": name, "expected": round(expected, 2), "deviation": round(deviation, 2)})
        mean += expected
        variance += deviation ** 2
        spread += deviation
    unrelated = math.sqrt(variance)
    return {
        "items": rows,
        "sum_of_most_likely": round(sum(item[2] for item in items), 2),
        "expected_total": round(mean, 2),
        "if_overruns_are_unrelated": {k: round(mean + z * unrelated, 2) for k, z in Z.items()},
        "if_overruns_move_together": {k: round(mean + z * spread, 2) for k, z in Z.items()},
    }


def self_test():
    r = compute([("a", 1, 2, 3), ("b", 4, 5, 12)])
    assert r["items"][0] == {"item": "a", "expected": 2.0, "deviation": 0.33}
    assert r["items"][1]["expected"] == 6.0 and r["items"][1]["deviation"] == 1.33
    assert r["expected_total"] == 8.0 and r["sum_of_most_likely"] == 7
    # sqrt((1/3)^2 + (4/3)^2) = 1.3744; times 0.8416 = 1.1567
    assert r["if_overruns_are_unrelated"]["p80"] == 9.16, r
    # (1/3 + 4/3) = 1.6667; times 0.8416 = 1.4027
    assert r["if_overruns_move_together"]["p80"] == 9.4, r
    assert parse_item("data, migration,30,50,110") == ("data, migration", 30.0, 50.0, 110.0)
    for bad in ("x,3,2,1", "x,1,2", "x,a,b,c"):
        try:
            parse_item(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    print("three_point: self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--item", action="append", default=[],
                        help="'name,optimistic,most likely,pessimistic'; repeat for each item")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    try:
        result = compute([parse_item(item) for item in args.item])
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    for row in result["items"]:
        print(f"{row['item']:<32} expected {row['expected']:>12}  +/- {row['deviation']}")
    print(f"\n{'sum of most likely':<32} {result['sum_of_most_likely']}")
    print(f"{'expected total':<32} {result['expected_total']}")
    for key in ("if_overruns_are_unrelated", "if_overruns_move_together"):
        levels = "  ".join(f"{k} {v}" for k, v in result[key].items())
        print(f"{key.replace('_', ' '):<32} {levels}")


if __name__ == "__main__":
    sys.exit(main())
