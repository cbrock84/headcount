---
name: identity-lifecycle-administration
description: Executes joiner, mover and leaver processes — provisioning, group membership, access changes on role change, and complete deprovisioning. Use this to set up or fix joiner-mover-leaver, deprovision someone completely, clean up accumulated access, audit group membership, or find accounts that outlived their owners.
---

# Identity lifecycle administration

This is execution: creating, changing and removing access as people arrive, move and leave.
**Policy — what a role should be entitled to, and least privilege — belongs to
`security:access-and-identity`.** This skill runs the process that policy defines, and the gap
between the two is where most access problems live.

## Joiners

Provision from the role, not by copying a colleague. Copying is the single largest source of
privilege accumulation: it inherits everything that person collected, including access they should
not have had, and it propagates that indefinitely.

Define role-based bundles for the common cases so a standard joiner is one action, and treat
anything outside them as an exception requiring approval. Exceptions are fine; unrecorded exceptions
are not.

Time provisioning to be complete before the start date — coordinated through
`people:onboarding-and-offboarding`.

## Movers are the neglected case

Leavers get attention because someone is going. Movers do not, and so access accrues: the person who
has worked in three departments has permissions from all three, and nobody ever removed the first
two.

Treat a role change as a **revoke and re-provision**, not an addition. This is the single highest-
value fix available in most organizations, and it is almost always skipped because the person is
still present and nothing appears broken.

## Leavers, completely

Disable promptly at the agreed time, then work a checklist that reaches past the directory: systems
outside single sign-on, local accounts, shared credentials the person knew, API keys and tokens they
created, external services procured on a personal login, and any mail or calendar delegation.

The gap is almost always the systems identity management does not reach. Maintain the list of them
explicitly rather than discovering it during an audit.

Preserve rather than delete where there is any prospect of investigation or legal hold — deletion is
irreversible and occasionally very expensive.

## Recertify, and act on it

Periodically, system owners confirm who should still have access. This is worth doing only if
non-response defaults to removal; where non-response means retain, recertification becomes a
formality that certifies whatever exists.

Hunt specifically for orphaned accounts — accounts with no owner, service accounts nobody claims,
and credentials that have not been used in months but still work.

## Sources

`references/sources.md` in this skill lists the outside authorities that settle the questions
here — what each one is authoritative for, and what you may do with it. Check them before
answering on anything they cover, and cite what you used. Most are free to read and not free
to reproduce; the use note on each is binding.

## Tooling

Directory and SSO: Microsoft Entra ID, Okta, Google Workspace, JumpCloud, and similar.

HRIS as the trigger: Workday, BambooHR, Rippling, HiBob, Gusto, ADP, and similar. Identity
should follow the HRIS record rather than a separate list of who works here.

Provisioning runs on SCIM wherever the application supports it. Where it does not, the
joiner-mover-leaver steps are manual and belong in a ticket template, not in someone's head.

## Never

- Provision by copying an existing user.
- Add access on a role change without removing the old.
- Consider a leaver deprovisioned when the directory account is disabled.
- Run recertification where non-response means retain.

<!-- BEGIN GENERATED: company-context -->
## Company context

Before answering, look for the company profile: the file `.headcount/company.md` in the working folder, or a document titled "Headcount company profile" in the conversation, the project's instructions or files, or saved memory. Where there is one, answer for that company and do not ask for anything it already states. Where it conflicts with what the person says now, the person is right, and say that the profile looks out of date. Where there is none, carry on: ask only for the facts this question turns on, and mention once that `executive:company-onboarding` records them so they are not asked again.
<!-- END GENERATED: company-context -->

<!-- BEGIN GENERATED: handoff -->
## Other departments

A skill written as `department:skill` belongs to another department, and each department installs separately. If the one a question belongs to is not installed, name the department that owns it and how to add it, and do not improvise its work. `references/departments.md` in this skill lists each department this skill names, with the install step for Claude Code and for ChatGPT.
<!-- END GENERATED: handoff -->
