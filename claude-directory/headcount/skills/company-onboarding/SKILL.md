---
name: company-onboarding
description: Interviews once about the company and writes a short company profile that every other skill reads, so answers are for this company rather than a generic one. Use this when starting to work with a company for the first time, when someone asks to set up, onboard or configure the organization, when answers keep coming back generic or keep re-asking the same background questions, or when the stage, business model, team, jurisdictions or regulated data have changed and the profile needs updating.
---

# Company onboarding

Every skill in this organization answers better when it knows whose company it is answering for.
Without that, a pricing question gets advice for a company of no particular size, a hiring question
ignores the country the hire is in, and a security question cannot say which rules apply. Each
skill then either guesses or asks, and the person answers the same five questions in every
conversation.

The profile fixes that once. It is a single short document, written in plain language, that the
other skills look for before they answer.

## What the profile is for

It is context, not a business plan. The test for every line is whether some skill would answer
differently because of it. "We are a twelve-person company" changes the answer to an org design
question. A mission statement changes nothing and does not belong.

Keep it to one page. A profile that takes effort to read gets skimmed, and a skimmed profile is
worse than none because the skill believes it has the context.

## Run the interview in one sitting

Ask in the order below, a few questions at a time, and accept "not known" or "not decided" as a
real answer. Record it as such. An honest gap is useful to the next skill; a plausible guess is a
defect that every later answer inherits.

If the person has already said something in this conversation, or there is a document, website or
repository to read, take the answer from there and confirm it instead of asking again.

1. **What the company does.** What it sells, to whom, and how the customer buys. One or two
   sentences. If the buyer and the user are different people, say so.
2. **Stage and size.** Idea, pre-revenue, early revenue, growing, or established. Team size, and
   which functions have a person in them. A rough revenue band if they will give one.
3. **How it makes money.** Subscription, usage, transaction, services, licensing, or a mix. Typical
   deal size and sales motion: self-serve, sales-assisted, or enterprise.
4. **Where it operates.** Where the company is incorporated, where its people are employed, and
   where its customers are. These are three different lists and each one brings different rules.
5. **What it is trusted with.** Personal data, health data, payment data, children's data,
   government or defense information, or none. Any certifications or attestations held, in
   progress, or demanded by customers.
6. **How it is built.** The main systems: cloud provider, core languages and frameworks, and the
   tools the business runs on for finance, sales and people.
7. **Money and time.** Funding stage, and how many months of runway if they will share it. The
   fiscal year end.
8. **What matters now.** The one to three priorities this quarter, and anything explicitly not
   being done.
9. **Hard constraints.** Anything a skill must not recommend: a market the company will not enter,
   a vendor it is committed to, a headcount freeze.

Stop there. More questions produce a longer profile, not a better one.

## Write it in the standard shape

Use the template in `assets/company-profile-template.md`, keeping its title and headings exactly.
Other skills find the profile by its title, so a renamed or restyled profile is a profile nobody
reads.

Fill every heading. Where there is no answer, write "Not known" or "Not decided" under it. Date
the profile, because a stage or a team size goes stale and the next reader needs to judge how far
to trust it.

## Put it where the other skills will find it

Where the profile lives depends on the tool, and the person should be told plainly which applies:

- **Where there is a working folder** (Claude Code, Codex, or any tool working in a project
  directory): save it as `.headcount/company.md` at the top of that folder.
- **Where there is no folder** (ChatGPT or Claude in a chat window): give the person the finished
  profile and tell them to keep it in the project's instructions or files, or in saved memory, so
  it is present in future conversations. In a single conversation, the profile being in the
  conversation is enough.

Show the finished profile before saving it, and save only after the person confirms it.

## Keep it current

When a conversation reveals that something in the profile has changed, say so and offer to update
it. Do not edit it silently: the person should know what the organization now believes about their
company. Change the date whenever the content changes.

A profile more than six months old deserves one question before relying on it: is this still
right?

## Never

- Invent an answer to fill a heading.
- Record secrets, credentials, bank details or personal information about named individuals.
- Add sections the template does not have.
- Save or overwrite a profile without showing it first.
- Treat the profile as verified fact when the person contradicts it in the conversation.
