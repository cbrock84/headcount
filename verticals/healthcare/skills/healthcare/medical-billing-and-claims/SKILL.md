---
name: medical-billing-and-claims
description: Runs the medical revenue cycle from charge capture to payment — prior authorization, coding support, clean claims, denials and appeals, patient balances and the duty to return overpayments. Use this to find why claims are denied, build an appeal, cut days in accounts receivable, set up prior authorization tracking, plan patient billing and collections, or decide what to do after finding a payer paid too much.
---

# Medical billing and claims

> Not legal, coding or reimbursement advice. This organizes the work and finds the pattern. A
> certified coder settles codes, the clinician owns the documentation, and qualified counsel handles
> a suspected overpayment of any size that matters.

A claim is a signed statement to a payer that a service happened, was necessary, and was coded
correctly. That makes a billing error different from an ordinary invoicing error: repeated or ignored,
it can become a false claim.

## Work the cycle backward from denials

Denials are found at the end and caused at the start. Group them by the step that caused them:

| Denial reason | Where it was caused |
|---|---|
| Not eligible, wrong member ID | Registration |
| No authorization | Scheduling or ordering |
| Not medically necessary | Documentation or coverage check |
| Bundled, or units exceeded | Coding |
| Filed late | Billing queue |
| Provider not enrolled | Credentialing |

Rank groups by dollars and by whether they are preventable, then fix the largest at its source.
Working denials one at a time produces a busy team and the same denials next month.

Track these: first-pass acceptance rate, denial rate by dollars, share of denials overturned, days in
accounts receivable, and balance over 90 days. A high overturn rate means the payer was wrong or the
first claim was incomplete. Find out which.

## Prior authorization

Keep one record per request: service, code, payer, date sent, clinical information sent, decision,
number, approved units and expiration. An approval that expires before the visit is a denial waiting
to happen.

From 2026, a federal rule (CMS-0057-F) requires Medicare Advantage and certain other plans to
decide in 72 hours for expedited requests and 7 calendar days for standard ones, and to give a specific
reason for a denial. Drugs are excluded, and marketplace plans are exempt from the timeframes. Log
the timestamps and escalate late decisions by citing the rule.

Authorization is not a promise of payment. Eligibility and coverage still apply on the date of
service.

## Coding support without choosing codes

What helps a coder: finding documentation that does not support the billed service, listing claims
that will hit an edit, and drafting a neutral question to the clinician.

- **ICD-10-CM** updates take effect October 1, sometimes with an April update. Use the guidelines for
  the date of service.
- **CPT** changes January 1. It is licensed by the American Medical Association, so do not
  reproduce its descriptors.
- **NCCI edits** change quarterly. They set which codes may not be billed together and unit limits.

**A query must not lead.** "Can you clarify the type of heart failure?" is a question. "Please document
acute systolic heart failure" is an instruction to change a record for money.

A modifier that bypasses an edit needs support in the note. A modifier applied automatically because
it gets the claim paid is a pattern auditors look for.

## File on time and appeal with evidence

Original Medicare claims must be filed within 1 calendar year of the date of service, with narrow
exceptions (42 CFR 424.44). Commercial limits are in the contract and are often far shorter. Keep a
table of limits by payer and work the queue by days remaining.

For original Medicare, the first appeal is due within 120 days of receiving the decision and the
second within 180 days. Other payers set their own.

An appeal that works states the payer's reason, quotes the payer's own policy, points to the page of
the record that meets it, and asks for a specific outcome. A form letter saying the service was
necessary restates the claim.

## Overpayments have a deadline

Medicare overpayments must be reported and returned within 60 days of being identified, or by the
date a corresponding cost report is due if that is later (42 CFR 401.305). An overpayment is
identified when the provider knowingly receives or keeps it, and "knowingly" includes reckless
disregard and deliberate ignorance. A timely good-faith investigation can suspend the deadline for up
to 180 days. The lookback is 6 years.

- Write down the date someone first had reason to look.
- Involve counsel before sizing the problem, and check whether the same error repeats across claims.
- Do not quietly fix the process and leave the past claims alone. Correcting the future is evidence
  that you knew.

`legal-risk:healthcare-fraud-and-abuse` covers what happens when it looks like a pattern.

## Patient balances

Send the first bill after insurance has finished, in plain language, showing what insurance paid and
why the rest is owed. Compare it with the good faith estimate where one was given.

Before asking a patient to pay an out-of-network balance, check the federal surprise billing
protections. Many of those balances may not be billed at all.

Nonprofit hospitals must make reasonable efforts to determine eligibility for financial assistance
before extraordinary collection actions: at least 120 days from the first bill, a 240-day application
window, and 30 days' written notice.

Waiving copays routinely is a fraud risk. Waiving one after an individual finding of financial need is
allowed. Record the finding.

## Tooling

Clearinghouses such as Waystar, Availity, Optum and Experian Health scrub claims and return status.
Practice systems carry the work queues. Buy denial analytics after the denial reasons are being
mapped to causes by hand, or the tool will chart payer codes nobody acts on.

## Sources

`references/sources.md` in this skill lists the outside authorities that settle the questions
here — what each one is authoritative for, and what you may do with it. Check them before
answering on anything they cover, and cite what you used. Most are free to read and not free
to reproduce; the use note on each is binding.

## Never

- Change or add a code to get a claim paid without support in the record.
- Write a query that tells the clinician what to document.
- Keep a payment you have reason to believe was too much while you decide whether to look.
- Waive copays as a routine courtesy.
- Send an out-of-network balance to a patient before checking the surprise billing rules.
