#!/usr/bin/env python3
"""People needed to answer a queue within a target time, by the Erlang C formula.

For work that arrives at random and waits in line: calls, chats, tickets worked in real time. Give
the arrival rate, how long one takes to handle, and the service level wanted. The script finds the
smallest number of people working at once that meets it, then adds the people needed to cover
breaks, meetings, leave and training.

    python3 queue_staffing.py --contacts-per-hour 120 --handle-seconds 300 \\
        --answer-within-seconds 60 --service-level 0.8 --shrinkage 0.3

Erlang C assumes nobody gives up waiting, so it slightly overstates the people needed. It does not
fit email or back-office work handled in batches. Reads no files and makes no network calls.
`--self-test` checks the arithmetic.
"""
import argparse
import json
import math
import sys

MOST_PEOPLE = 100000


def wait_probabilities(load, fewest):
    """The number of people, and the chance an arrival has to wait, from `fewest` people upward."""
    # Erlang B by its stable recursion, then converted. Avoids factorials of large numbers.
    blocked = 1.0
    for people in range(1, MOST_PEOPLE + 1):
        blocked = load * blocked / (people + load * blocked)
        if people >= fewest:
            yield people, blocked / (1 - (load / people) * (1 - blocked))


def wait_probability(load, people):
    """Chance an arrival has to wait, for `load` erlangs offered to `people` servers."""
    return next(wait_probabilities(load, people))[1]


def service_level(load, people, handle_seconds, within_seconds, waiting=None):
    if people <= load:
        return 0.0
    if waiting is None:
        waiting = wait_probability(load, people)
    return 1 - waiting * math.exp(-(people - load) * within_seconds / handle_seconds)


def compute(per_hour, handle_seconds, within_seconds, target, shrinkage, max_occupancy):
    if per_hour <= 0 or handle_seconds <= 0 or within_seconds < 0:
        raise ValueError("arrival rate and handle time must be positive")
    if not 0 < target < 1 or not 0 <= shrinkage < 1 or not 0 < max_occupancy <= 1:
        raise ValueError("service level, shrinkage and occupancy are fractions, e.g. 0.8, 0.3, 0.85")
    load = per_hour * handle_seconds / 3600
    # Enough people to keep up with the work and stay under the occupancy cap. Rounding comes before
    # each ceiling, and the target has the same margin, so float error cannot add a person.
    fewest = max(math.floor(load) + 1, math.ceil(round(load / max_occupancy, 9)))
    for people, waiting in wait_probabilities(load, fewest):
        achieved = service_level(load, people, handle_seconds, within_seconds, waiting)
        if achieved >= target - 1e-9:
            break
    else:
        raise ValueError("no staffing level meets the target; check the inputs")
    return {
        "workload_erlangs": round(load, 2),
        "people_working_at_once": people,
        "people_to_schedule": math.ceil(round(people / (1 - shrinkage), 9)),
        "service_level_achieved": round(achieved, 3),
        "occupancy": round(load / people, 3),
        "share_who_wait": round(waiting, 3),
        "average_wait_seconds": round(waiting * handle_seconds / (people - load), 1),
    }


def self_test():
    # Published Erlang C values: 2 erlangs on 3 servers waits 4/9 of the time; 1 on 2 waits 1/3.
    assert math.isclose(wait_probability(2, 3), 4 / 9, rel_tol=1e-9)
    assert math.isclose(wait_probability(1, 2), 1 / 3, rel_tol=1e-9)
    # 10 erlangs: 13 people answer 79.6% within 20s, just short of 80%, and 14 answer 88.8%.
    assert service_level(10, 13, 180, 20) < 0.8 < service_level(10, 14, 180, 20)
    r = compute(200, 180, 20, 0.8, 0.3, 1.0)
    assert r["workload_erlangs"] == 10.0 and r["people_working_at_once"] == 14, r
    assert r["people_to_schedule"] == 20
    # A tight occupancy cap binds before the service level does.
    assert compute(200, 180, 20, 0.8, 0.0, 0.5)["people_working_at_once"] == 20
    # Whole answers stay whole: 15.3 / 0.85 is 18, and 21 / 0.7 is 30.
    assert compute(306, 180, 60, 0.5, 0.0, 0.85)["people_working_at_once"] == 18
    r = compute(336, 180, 60, 0.5, 0.3, 0.8)
    assert (r["people_working_at_once"], r["people_to_schedule"]) == (21, 30), r
    # One person busy 32% of the time answers 68% at once.
    assert compute(6.4, 180, 0, 0.68, 0.0, 1.0)["people_working_at_once"] == 1
    print("queue_staffing: self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--contacts-per-hour", type=float, help="arrivals in the hour being staffed")
    parser.add_argument("--handle-seconds", type=float, help="average time to handle one, with wrap-up")
    parser.add_argument("--answer-within-seconds", type=float, help="the wait the target allows")
    parser.add_argument("--service-level", type=float, help="share answered within that wait, e.g. 0.8")
    parser.add_argument("--shrinkage", type=float,
                        help="share of paid time not on the queue: breaks, meetings, leave, e.g. 0.3")
    parser.add_argument("--max-occupancy", type=float, default=0.85,
                        help="highest share of time people should be busy; above it they burn out")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    needed = (args.contacts_per_hour, args.handle_seconds, args.answer_within_seconds,
              args.service_level, args.shrinkage)
    if None in needed:
        parser.error("--contacts-per-hour, --handle-seconds, --answer-within-seconds, "
                     "--service-level and --shrinkage are all required")
    try:
        result = compute(*needed, args.max_occupancy)
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    for key, value in result.items():
        print(f"{key.replace('_', ' '):<26} {value}")


if __name__ == "__main__":
    sys.exit(main())
