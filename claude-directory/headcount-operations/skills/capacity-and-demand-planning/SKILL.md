---
name: capacity-and-demand-planning
description: Matches operational capacity to expected demand — forecasting load, sizing teams and systems, managing queues, and deciding when to add capacity. Use this to plan staffing for expected volume, diagnose a queue that keeps growing, size support or fulfillment capacity, or decide whether a bottleneck needs more capacity or better flow.
---

# Capacity and demand planning

This is operational throughput — how much work the organization can absorb. Allocating people
across projects is portfolio work, handled in `pmo:portfolio-governance`.

## Forecast demand honestly

Separate the three components, because they need different treatment:

- **Baseline** — the steady rate, best estimated from your own history rather than from a plan.
- **Trend** — the direction, measured over enough periods to distinguish it from noise.
- **Spikes** — launches, seasonality, campaigns, incidents. Known spikes are a planning input;
  unknown ones are what headroom is for.

Forecast in the unit the work actually arrives in — tickets, orders, shipments, minutes of handling
— not in revenue. Revenue divided by an average is a forecast of an average, and averages are where
capacity planning goes to die.

## Capacity is not headcount

Usable capacity is people multiplied by available hours multiplied by the fraction spent on the work
in question. The last term is the one everyone omits and it is rarely above 70%: meetings, training,
holiday, and the interruptions that come with the job are real.

Plan against realistic effective capacity. Planning at 100% guarantees the plan fails on its first
ordinary week.

## Queues tell you before the dashboard does

Utilization above roughly 80% makes wait times rise sharply and non-linearly — a system at 95% is not
slightly slower than one at 85%, it is qualitatively worse. This is why "we have spare capacity on
paper" coexists with a queue that never clears.

Watch the **trend in queue age**, not the queue length. A stable-length queue whose oldest item keeps
getting older is a queue that is quietly failing its slowest customers.

## Add capacity or fix flow

Before adding capacity, establish which it is:

- **Genuine capacity shortfall** — arrival rate exceeds service rate at reasonable utilization. Add
  capacity.
- **Flow problem** — rework, handoffs, waiting on another team, batching. Adding capacity here adds
  cost and often makes throughput worse by increasing coordination. Send this to
  `operations:process-design`.

The tell: if work spends most of its life waiting rather than being worked, it is a flow problem.

## Calculator

`scripts/queue_staffing.py` finds the people needed to answer a queue within a target time, by the
Erlang C formula, and adds cover for breaks, meetings and leave. Where you can run code, run it with
the person's numbers and quote its output, instead of doing the arithmetic in prose:

```
python3 scripts/queue_staffing.py --contacts-per-hour 120 --handle-seconds 300 --answer-within-seconds 60 --service-level 0.8 --shrinkage 0.3
```

Where you cannot run code, open the script, follow the same steps, and say the figures were worked
by hand. Run it with `--help` for every input.

It fits work that arrives at random and is handled live: calls, chats, a walk-up desk. It does not
fit email or back-office work handled in batches. Staff each interval of the day from its own
arrival rate, because an average across the day understaffs the peak.

## Sources

`references/sources.md` in this skill lists the outside authorities that settle the questions
here — what each one is authoritative for, and what you may do with it. Check them before
answering on anything they cover, and cite what you used. Most are free to read and not free
to reproduce; the use note on each is binding.

## Never

- Plan against nominal headcount rather than effective capacity.
- Run a critical queue at sustained high utilization and treat the wait times as a mystery.
- Add capacity to a process you have not measured.
- Forecast in aggregate currency when work arrives in discrete units.

<!-- BEGIN GENERATED: company-context -->
## Company context

Before answering, look for the company profile: the file `.headcount/company.md` in the working folder, or a document titled "Headcount company profile" in the conversation, the project's instructions or files, or saved memory. Where there is one, answer for that company and do not ask for anything it already states. Where it conflicts with what the person says now, the person is right, and say that the profile looks out of date. Where there is none, carry on: ask only for the facts this question turns on, and mention once that `executive:company-onboarding` records them so they are not asked again.
<!-- END GENERATED: company-context -->

<!-- BEGIN GENERATED: handoff -->
## Other departments

A skill written as `department:skill` belongs to another department. Departments in this plugin are already available, as `headcount-operations:skill`: use that skill rather than improvising its work. A department in another Headcount plugin is one the person can add from the Claude plugin directory. `references/departments.md` in this skill says which is which.
<!-- END GENERATED: handoff -->

<!-- BEGIN GENERATED: claude-directory-scripts -->
## Calculator not included

This edition of the skill, from the Claude plugin directory, does not ship the script that the steps above mention. Work the same calculation by the method this skill describes, show the inputs and each step, and say that the figures were computed by hand. The script is in the skill's folder at <https://github.com/cbrock84/headcount> for anyone who wants to run it.
<!-- END GENERATED: claude-directory-scripts -->
