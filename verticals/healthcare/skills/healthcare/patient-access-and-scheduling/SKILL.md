---
name: patient-access-and-scheduling
description: Runs the front door of a medical practice, clinic or hospital — scheduling templates, no-shows, registration, insurance checks, cost estimates, language access and the limits on what may be asked in an emergency department. Use this to shorten the wait for an appointment, cut no-shows, fix registration errors that become denials, set up good faith estimates for uninsured patients, or check that intake is accessible to patients who need an interpreter.
---

# Patient access and scheduling

> Not legal or clinical advice. This structures how patients get in the door. Clinicians decide how
> urgent a patient is, and qualified counsel settles how a rule applies to your organization.

Most of what goes wrong later starts here. A wrong member ID becomes a denied claim, a missed
estimate becomes a billing dispute, and an unbooked interpreter becomes a visit nobody understood.

## Measure the wait before adding capacity

Track the **third next available appointment** by clinician and visit type. The first open slot is
usually a cancellation and says nothing about the schedule. The third shows real availability.

Then separate two causes that look the same:

- **Backlog.** Demand and capacity match, and an old queue sits between them. A one-time push clears
  it, and it stays cleared.
- **Shortfall.** Weekly demand exceeds weekly slots. A push clears nothing, and the wait returns.

Count requests, not bookings. Patients who gave up are missing from the schedule, so a schedule-only
view understates demand. `operations:capacity-and-demand-planning` holds the general method.

## Build templates from visit types that differ

Every visit type needs a length based on observed time, a list of who may see it, and what must be
ready beforehand. Too many types make the schedule unbookable by anyone but its author. Merge two
types when their length and preparation are the same.

Hold some same-day capacity and release it on a fixed rule. Capacity held without a release rule
goes unused, and capacity released early turns urgent callers away.

**Schedulers do not triage.** Give them a clinician-approved list of statements that go straight to a
clinician or emergency services. A scheduler who judges urgency alone is practicing without a
license, and a scheduler with no list will do it anyway.

## No-shows are mostly a design problem

Look at the no-show rate by lead time first. It usually climbs with the days between booking and
visit, which makes a shorter wait the strongest fix available.

After that: reminders that let the patient cancel in one step, a waitlist that fills the opening, and
a direct question about transportation, cost and work hours. Overbooking by a flat percentage moves
the cost to patients who arrived on time.

Check who the no-show policy lands on. A fee or a dismissal rule falls hardest on patients with the
least flexible jobs, and some payers restrict charging their members for missed visits. Read the
payer contract before setting a fee.

A predicted no-show score used to double-book patients deserves the same scrutiny as any automated
decision: `data-analytics:ai-ml-governance`.

## Registration is the first billing step

Verify identity, coverage, and the plan's rules at booking and again shortly before the visit.
Coverage changes between the two. Record who verified, when, and the payer's reference number.

Find out whether the service needs prior authorization before the date is promised.
`healthcare:medical-billing-and-claims` holds authorization and denial work, and its denial reasons
are the best audit of this desk.

## Emergency departments have a different rule

A hospital emergency department must give an appropriate medical screening exam to anyone who comes
in and asks for care, and stabilize an emergency condition (42 CFR 489.24).

- Screening and treatment may not wait for questions about payment or insurance.
- Prior authorization may not be sought from the insurer until the screening exam is complete and
  any stabilizing treatment has begun.
- Registration may proceed only when it does not delay care or discourage the patient from staying.

The violation is often a script or a sign, not a refusal. Read the intake script aloud as someone who
is frightened and uninsured.

## Cost estimates for uninsured and self-pay patients

Federal rules require a written good faith estimate (45 CFR 149.610):

| When | Estimate due |
|---|---|
| Scheduled at least 10 business days ahead | Within 3 business days of scheduling |
| Scheduled 3 to 9 business days ahead | Within 1 business day of scheduling |
| Patient asks, nothing scheduled | Within 3 business days of the request |

Issue a new estimate when the scope changes, at least 1 business day before the service. Post notice
that estimates are available, on the website and on site, and tell patients aloud when they ask about
cost. The estimate is part of the medical record.

A bill that exceeds the estimate by $400 or more opens a federal dispute process for the patient. The
estimate has to come from the same price list the bill will use.

## Language and disability access

Organizations that receive federal health funds must provide meaningful access to patients with
limited English proficiency (45 CFR part 92). In practice:

- Use a **qualified** interpreter. Speaking the language is not the qualification.
- Do not rely on a child to interpret, or on an accompanying adult, outside the rule's narrow
  exceptions.
- Have a qualified human review machine translation of anything critical to care or rights.
- Record language and access needs at booking, so the interpreter is booked with the visit.

## Tooling

The scheduling module of the electronic health record is the system of record: Epic, Oracle Health,
athenahealth, eClinicalWorks, NextGen and similar. Reminder and self-scheduling tools such as Phreesia,
Luma Health and Relatient sit on top and hold patient information, which makes each one a vendor that
needs a business associate agreement: `operations:vendor-management`.

Fix visit types before buying self-scheduling. Online booking exposes a confused template to every
patient at once.

## Sources

`references/sources.md` in this skill lists the outside authorities that settle the questions
here — what each one is authoritative for, and what you may do with it. Check them before
answering on anything they cover, and cite what you used. Most are free to read and not free
to reproduce; the use note on each is binding.

## Never

- Let a scheduler decide that a symptom can wait.
- Ask an emergency patient about payment in a way that delays screening or discourages staying.
- Use a child as an interpreter because the booked one did not arrive.
- Quote a price verbally to an uninsured patient and skip the written estimate.
- Report the first open slot as the wait for an appointment.
