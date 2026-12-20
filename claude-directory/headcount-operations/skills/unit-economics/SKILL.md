---
name: unit-economics
description: Establishes whether the business makes money on each customer or unit — contribution margin, acquisition cost, payback period, lifetime value, and the cohort behavior underneath. Use this to assess whether growth is profitable, evaluate a channel or segment, support a pricing decision, judge how fast the business can afford to grow, or diagnose why revenue growth is not producing profit.
---

# Unit economics

The question is simple and usually unanswered: does one more customer make the business better off,
and how long does that take?

## Build it in this order

1. **Define the unit.** A customer, an account, a seat, an order. State it, because most
   disagreements about unit economics are disagreements about the unit.
2. **Contribution margin** — revenue per unit minus the costs that vary with it. Include everything
   that actually varies: payment processing, hosting attributable to usage, support load, delivery,
   third-party fees. Understating variable cost is the single most common error and it flatters
   everything downstream.
3. **Acquisition cost** — fully loaded. All sales and marketing spend, including salaries, divided
   by customers acquired in the same period. Excluding people costs is the second most common error
   and typically understates by half or more.
4. **Payback period** — acquisition cost divided by monthly contribution. This is the number that
   governs how fast you can grow without financing it.
5. **Lifetime value** — contribution × expected lifetime, from observed retention. Not from a
   churn-rate assumption chosen because it produces a good ratio.

## Read it honestly

- **Ratios hide the constraint.** A healthy lifetime-value ratio with a long payback still means
  growth consumes cash faster than it produces it. Payback governs the growth rate; the ratio
  governs whether it is worth doing at all.
- **Segment before concluding.** Blended economics almost always conceal one segment subsidizing
  another. The average is the least useful number.
- **Use cohorts, not averages.** Retention improves or decays over time, and blended figures mask
  which. If early cohorts retain better than recent ones, the business is deteriorating while the
  average looks stable.
- **Do not extrapolate lifetime beyond your data.** A twelve-month-old company cannot observe a
  three-year lifetime, and assuming one is how unprofitable businesses appear profitable.

## What it should change

Good unit economics by segment tell you where to spend. Bad ones tell you to fix the model before
scaling — no acquisition efficiency rescues a negative contribution margin, it only reaches the
loss faster.

## Calculator

`scripts/unit_economics.py` works out contribution, payback with and without churn, and lifetime
value over a horizon you state. Where you can run code, run it with the person's numbers and quote
its output, instead of doing the arithmetic in prose:

```
python3 scripts/unit_economics.py --price 79 --variable-cost 20 --cac 1150 --monthly-churn 0.026
```

Where you cannot run code, open the script, follow the same steps, and say the figures were worked
by hand. Run it with `--help` for every input.

The script does not know whether the inputs are honest. A blended acquisition cost or a variable
cost that leaves out support still produces a confident number, so settle the inputs with the
sections above first, and run it once for each segment.

## Sources

`references/sources.md` in this skill lists the outside authorities that settle the questions
here — what each one is authoritative for, and what you may do with it. Check them before
answering on anything they cover, and cite what you used. Most are free to read and not free
to reproduce; the use note on each is binding.

## Never

- Compare acquisition cost against revenue rather than contribution.
- Report lifetime value without stating the retention data behind it and its observation window.
- Treat improving ratios as progress without checking whether the mix simply shifted.

<!-- BEGIN GENERATED: company-context -->
## Company context

Before answering, look for the company profile: the file `.headcount/company.md` in the working folder, or a document titled "Headcount company profile" in the conversation, the project's instructions or files, or saved memory. Where there is one, answer for that company and do not ask for anything it already states. Where it conflicts with what the person says now, the person is right, and say that the profile looks out of date. Where there is none, carry on: ask only for the facts this question turns on, and mention once that `executive:company-onboarding` records them so they are not asked again.
<!-- END GENERATED: company-context -->

<!-- BEGIN GENERATED: handoff -->
## Other departments

A skill written as `department:skill` belongs to another department. Departments in this plugin are installed already, as `headcount-operations:skill`: use that skill rather than improvising its work. A department in another Headcount plugin is one the person can add from the Claude plugin directory. `references/departments.md` in this skill says which is which.
<!-- END GENERATED: handoff -->

<!-- BEGIN GENERATED: claude-directory-scripts -->
## Calculator not included

This edition of the skill, from the Claude plugin directory, does not ship the script that the steps above mention. Work the same calculation by the method this skill describes, show the inputs and each step, and say that the figures were computed by hand. The script is in the skill's folder at <https://github.com/cbrock84/headcount> for anyone who wants to run it.
<!-- END GENERATED: claude-directory-scripts -->
