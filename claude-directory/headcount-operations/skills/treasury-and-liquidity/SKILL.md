---
name: treasury-and-liquidity
description: Manages cash and liquidity — cash forecasting, runway, working capital, banking structure, and currency and counterparty exposure. Use this to build a cash forecast, extend runway, improve working capital, decide where cash should sit, or assess exposure to a bank, currency, or customer concentration.
---

# Treasury and liquidity

Profitable companies fail on cash. Earnings are an opinion arrived at through accruals; cash is a
balance you either have on the day or do not.

## Forecast cash directly

The indirect method — net income adjusted for non-cash items — is right for reporting and nearly
useless for operating. Build a direct forecast of receipts and disbursements by week, from actual
expected timing.

Thirteen weeks is the working horizon: long enough to act, short enough to be accurate. Roll it
weekly and **compare last week's forecast against what happened**. A forecast never checked against
outturn does not improve, and its errors are the most useful information it produces.

Model timing, not just amount. A receipt that arrives four days late is the same money and a
different liquidity position.

## Runway is a decision variable

Runway is cash divided by net burn, but the useful version is scenario-based: the plan, a downside
where revenue underperforms, and the case where a large receivable slips.

Know your decision points in advance — the date by which a raise must start, the date a cost
reduction must be committed to take effect in time. Decision dates always precede the cash-out date,
often by more than people assume, and discovering that late removes the good options.

## Working capital is free financing, or a leak

Cash is trapped in the cycle between paying for inputs and being paid for output:

- **Receivables** — invoice promptly and accurately; disputed invoices age indefinitely, and most
  disputes trace to an invoice that did not match the contract. Watch the aging trend, not the average.
- **Payables** — take terms offered, pay on time rather than early, and do not fund suppliers who did
  not ask to be funded.
- **Inventory** — every unit is cash on a shelf. See `operations:supply-chain-and-logistics`.

A week off the cycle is permanent working capital released, and it costs nothing in interest.

## Where cash sits

Concentration in one bank is a single point of failure, as depositors have periodically rediscovered.
Spread operating balances against counterparty limits, and hold reserves in instruments whose
maturity matches when the money is needed.

Do not reach for yield with money you have a date for. The return on operating cash is not worth the
liquidity risk, and treasury losses of this kind are always described afterwards as conservative
investments.

## Calculator

`scripts/runway.py` walks the cash balance forward month by month and reports runway under the plan
and under a downside you choose. Where you can run code, run it with the person's numbers and quote
its output, instead of doing the arithmetic in prose:

```
python3 scripts/runway.py --cash 1200000 --monthly-revenue 270000 --monthly-costs 420000 --downside-revenue-cut 0.2
```

Where you cannot run code, open the script, follow the same steps, and say the figures were worked
by hand. Run it with `--help` for every input.

It requires a downside case and will not run without one. It models steady monthly flows, so it does
not replace the direct cash forecast: a quarter-end tax payment or one late customer moves the real
date.

## Sources

`references/sources.md` in this skill lists the outside authorities that settle the questions
here — what each one is authoritative for, and what you may do with it. Check them before
answering on anything they cover, and cite what you used. Most are free to read and not free
to reproduce; the use note on each is binding.

## Tooling

Cash visibility and forecasting: Kyriba, Trovata, Tesorio, and similar. Bank portals plus
a spreadsheet cover a single-bank, single-currency position honestly.

Payments and AP: Bill.com, Tipalti, Ramp, Brex, and similar.

The control that matters is not in the tool list — it is dual approval on payment release,
by whatever means you get it.

## Never

- Run the business on an indirect cash forecast.
- Report runway as a single number without a downside case.
- Let the decision date for financing pass while watching the cash-out date.
- Concentrate operating cash in one counterparty because the relationship is convenient.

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
