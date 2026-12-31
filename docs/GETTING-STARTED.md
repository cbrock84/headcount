# Getting started

This is a library of expertise, packaged as sixteen independently installable departments. You
install the ones you need, and the relevant specialist loads itself when you ask something in its
territory.

It runs in [Claude](https://claude.ai), [Claude Code](https://claude.com/claude-code), ChatGPT and
Codex, and every edition is generated from the same tree. The department skills are the same files
in each tool. The Claude directory plugins carry light wording changes and leave out the calculator
scripts and `executive:agent-hierarchy`.

Nothing here changes your project. Installing a department adds skills to the assistant — it does
not write to your repository, add dependencies, or run anything on its own.

## Install

### Claude

Four plugins in the Claude plugin directory cover the sixteen departments by area. Open one and add
it; there is no command to run.

<!-- BEGIN GENERATED: claude-listings -->
- [Add Headcount: Leadership & Risk to Claude](https://claude.ai/customize/plugins/id/ed4da5c6-d9c8-46fd-bd56-7347f44a1da4%40anthropic-plugin-directory?via=directory) — 38 skills: the Office of the CEO, corporate strategy, the program office, legal and risk, and security
- [Add Headcount: Go-to-Market to Claude](https://claude.ai/customize/plugins/id/baef6d82-5fb9-4d92-bafb-5561de903cdd%40anthropic-plugin-directory?via=directory) — 48 skills: marketing, demand generation, revenue, and customer experience
- [Add Headcount: Finance, People & Ops to Claude](https://claude.ai/customize/plugins/id/2a6dac72-5b3c-4c3d-88ea-e400b003d8d6%40anthropic-plugin-directory?via=directory) — 44 skills: finance, operations, people, and data and analytics
- [Add Headcount: Product & Technology to Claude](https://claude.ai/customize/plugins/id/bbd6c9a6-d420-41fb-aa3d-c820bd5ef614%40anthropic-plugin-directory?via=directory) — 42 skills: product, technology, and IT operations
<!-- END GENERATED: claude-listings -->

### Claude Code

From your terminal, on version 2.1.292 or later, one command installs a department:

```
claude plugin install security --marketplace cbrock84/headcount
```

On an earlier version, work from inside a session. Add the marketplace once:

```
/plugin marketplace add cbrock84/headcount
```

Then install departments one at a time:

```
/plugin install it-operations@headcount
/plugin install security@headcount
```

`/plugin` on its own opens the plugin menu, where installed plugins can be reviewed and managed.

### ChatGPT and Codex

Each department is its own plugin in the ChatGPT plugin directory.

<!-- BEGIN GENERATED: chatgpt-listings -->
- [Add Headcount: Executive to ChatGPT](https://chatgpt.com/plugins/plugins_6ac84b5ba2ec8191ba087c444a02106c)
- [Add Headcount: Technology to ChatGPT](https://chatgpt.com/plugins/plugins_6ac84bac80b081918c305a1574fbd186)

The other 14 departments are packaged for the directory and not listed there yet. Until they are, add this repository as a plugin marketplace, or drop the department you want into `.agents/skills/` in your own project.
<!-- END GENERATED: chatgpt-listings -->

The marketplace manifest ChatGPT reads from this repository is at
`.agents/plugins/marketplace.json`.

One thing worth knowing on that side: skill descriptions share a context budget of roughly eight
thousand characters, and all sixteen departments together come to about fifty thousand. Installing
a few departments is not just tidier there, it is the only thing that works.

### GitHub Copilot CLI, Cursor and Gemini CLI

Copilot CLI reads the same marketplace Claude Code does:

```
copilot plugin marketplace add cbrock84/headcount
copilot plugin install security@headcount
```

Cursor reads `.cursor-plugin/marketplace.json`. On a Teams or Enterprise plan, import this
repository as a team marketplace from the dashboard. On your own machine, copy
`plugins/<department>` into `~/.cursor/plugins/local/` and reload the window.

Gemini CLI installs one skill at a time, by its path in this repository:

```
gemini skills install https://github.com/cbrock84/headcount.git --path plugins/security/skills/threat-modeling
```

These three follow each tool's published format and have not been run end to end by this
project. The README says the same.

### One skill at a time

The open source [skills CLI](https://github.com/vercel-labs/skills) installs a single skill:

```
npx skills add cbrock84/headcount --skill threat-modeling
```

**Install what you will use, not everything.** Sixteen departments is a lot of surface, and a
smaller set produces sharper triggering. You can add more at any point.

## Which departments to install first

Start from what you actually spend your week on rather than from the org chart.

| If you… | Start with |
|---|---|
| Run IT or infrastructure for a company | `it-operations`, `security`, `operations` |
| Run a small company or a whole function | `executive`, `finance`, `operations` |
| Own revenue or go-to-market | `revenue`, `marketing`, `demand-generation` |
| Build product | `product`, `technology`, `data-analytics` |
| Run delivery or a PMO | `pmo`, `operations` |
| Own people or hiring | `people`, `legal-risk` |
| Have customers to keep | `customer-experience`, `revenue` |

**Add `security` and `legal-risk` early regardless of what else you install.** They are the two
that tell you something you did not want to hear, which is the whole reason to have them.

## Tell it about your company once

Out of the box, every skill answers for a company it knows nothing about, so it either asks or
gives advice for no company in particular. `executive:company-onboarding` fixes that: it asks nine
short questions and writes a one-page company profile. Every other skill looks for that profile
before it answers.

- In Claude Code or Codex, the profile is saved as `.headcount/company.md` in your project folder.
- In a chat window, keep the finished profile in the project's instructions or files, or in saved
  memory, so it is present in later conversations.

It is optional. Without a profile the skills work as before and ask only what a question turns on.
The profile is yours: it is plain text, it stays where you put it, and nothing here sends it
anywhere.

## Three ways to use it

**1. Just ask.** Skills load themselves when a request matches. This is the normal path and the one
to reach for first.

> *"Our margins slipped this quarter and nobody can tell me why."*

**2. Name the skill** when you want a specific lens rather than the one that would trigger. In
Claude Code:

```
/finance:cost-accounting
```

Elsewhere, name it in the sentence — "use the cost accounting skill" — since the slash form is
Claude Code's. Skills are addressed as `department:skill` throughout, so names never collide.

**3. Delegate a whole department.** Each department ships an agent charter in `.claude/agents/`,
so it can be handed a body of work as a subagent with its own exclusive write surface. See
`executive:agent-hierarchy` for the method, and why the split is by write surface rather than by
topic.

## What to expect back

A skill is not a template that fills itself in. Most will start by asking you the two or three
things that decide the answer — what the unit is, what the comparison is, who owns the consequence —
because those are the questions that get skipped and are the reason the usual answer is wrong.

Expect to be told what the library cannot determine. A skill that names its limits is doing the job;
one that answers everything confidently is the failure mode this catalog is built against.

## Reviewer-class departments behave differently

`security` and `legal-risk` review what other departments commit to. They hold no write surface,
they report to the chief executive rather than into the function they review, and **their blocking
findings are not overrulable by the department under review.**

In Claude Code, installing `security@headcount` also registers the plugin-native reviewer
`@agent-security:security-review`. Use it after a producing department has created the artifact to
be reviewed. The reviewer runs in a separate context with a read-only tool allowlist, inspects the
underlying artifact rather than accepting the producer's summary, and returns its findings to the
orchestrator. A blocking finding sends the work back for correction and independent re-review; the
producer cannot clear its own finding. The only alternate closure is explicit Chief Executive risk
acceptance recorded with an owner and an expiry.

This agent wiring is a Claude Code plugin capability. ChatGPT and Codex install the same security
review skill and method, but the Codex manifest does not currently package Claude Code custom-agent
wiring.

In practice: when you ask a revenue question and the security review says the access model cannot
support the control the deal requires, that is not a trade-off to price against the deal. The date
moves or the control gets built. This is deliberate, and it is why those two are worth installing
even when they are not your job.

## Some skills cite outside authorities

Where a question is settled by a regulator, a standards body or primary law, the skill carries a
list of those sources at `references/sources.md` inside it, and reads them while answering rather
than recalling them. Tax, employment, security controls, privacy and education standards are covered
so far. You will see them cited in the answer.

Two things worth knowing about how that behaves.

**The agent may fetch a source, and a fetched page is input rather than instruction.** If a page
appears to be telling the assistant to do something, that is content on someone else's website, not
a request from you. Treat an answer that changed direction after a fetch with the same suspicion you
would treat any other surprise.

**A cited source is not a quoted one, on purpose.** Most of what a professional must cite is not
open — ISO standards are sold, SANS papers are copyrighted, the FASB Codification needs an account.
Each entry records what may be done with it, and where the answer is "read and cite only" the skill
will name the standard and its clause rather than reproduce the text. That is the correct behavior,
not an omission. [The full index is here](SOURCES.md).

## What this is not

Several skills carry an explicit disclaimer, and it is not boilerplate. Employment classification,
tax, financing terms, contract positions, privacy obligations and regulatory filings are matters
where the facts and the jurisdiction decide the answer. These skills structure the question and
tell you what to ask — they are not a substitute for qualified counsel, and they say so.

## Seeing what is in it

The [live org chart](https://cbrock84.github.io/headcount/org-chart.html) is searchable across every
skill in every department, generated from the repository so it cannot drift from what actually
ships.

[The source catalog](SOURCES.md) lists every outside authority the skills check against, which
skills use each, and what you may do with it.

[Worked situations](USE-CASES.md) show what happens when a problem crosses departments — what
engages, in what order, what comes back, and where the library has nothing useful to say.

## Getting help

Questions, gaps and disagreements belong in
[Discussions](https://github.com/cbrock84/headcount/discussions). A situation the catalog handles
badly is the most useful thing you can report, more than a missing skill — the gap is usually that
a skill exists and fails to trigger, or triggers and answers the wrong question.
