#!/usr/bin/env python3
"""Measure whether the right skill loads, and whether a loaded skill improves the answer.

Every other check in this repository reads the skills. None of them runs one. This does, in two
tests, and writes a scorecard from what it recorded.

    check      Validate the cases and the scorecard. No model, no network. CI runs this.
    triggers   For each request in evals/triggers/, ask a model which skill it would load.
    outputs    For each case in evals/outputs/, answer with and without the skill, then have a
               second model grade each answer against the case's criteria, one criterion at a time.
    report     Rewrite docs/EVALS.md from the recorded results. `report --check` verifies it.

`triggers` and `outputs` call a model and cost money. They are never run by CI. Results are
committed under evals/results/, one file per test and model, and the scorecard is generated from
those files, so a published number always has the run that produced it beside it.

Two ways to reach a model:

    --provider anthropic     The Anthropic SDK (`pip install anthropic`), credentials from the
                             environment.
    --provider claude-cli    The `claude` command in print mode, for a machine that has Claude Code
                             signed in and no API key. Tools, settings, plugins and MCP servers are
                             switched off so the model sees only what this script sends.

What the two tests are, and are not:

- The trigger test hands the model every skill's name and description and one request, and asks
  which single skill should load. That is the decision a harness makes, reproduced outside the
  harness. It does not prove what Claude Code or ChatGPT will do with their own system prompts
  around the same list. It measures whether the descriptions separate the requests.
- The output test compares an answer written with the skill loaded against one written without it,
  on criteria taken from the skill. So it measures whether the skill changes the answer in the way
  the skill intends. It does not measure whether the skill's advice is right.

A call that fails for a reason that is not the model's — a timeout, a rate limit, a refusal by the
transport — is recorded as an error and kept out of the score. A run with more than one error in
twenty is not written at all.
"""
import argparse
import concurrent.futures
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib

TRIGGERS = os.path.join("evals", "triggers")
OUTPUTS = os.path.join("evals", "outputs", "cases.toml")
PROFILE = os.path.join("evals", "fixtures", "company-profile.md")
RESULTS = os.path.join("evals", "results")
SCORECARD = os.path.join("docs", "EVALS.md")
NONE = "none"
MAX_ERROR_SHARE = 0.05

ROUTER = """You decide which skill an assistant loads for a request.

Below is every available skill, one per line, as `department:skill` followed by the description \
that says when it should load. Read the request and choose the single skill that should load first \
to answer it. If the request needs no skill, choose none.

Reply with a JSON object and nothing else: {{"skill": "<department:skill, or none>"}}

Skills:
{listing}
"""

# Both arms are told the same thing about the conversation they are in. The test gives the model
# no tools, and a skill that says "look for the profile file" or "run the script" otherwise draws
# an answer made of tool calls that nothing executes. The first full run had three such answers.
NO_TOOLS = """You have no tools in this conversation: you cannot read files, run code or search. \
Answer in plain text, from what is in the conversation."""

WITH_SKILL = """You are answering with the skill below loaded. Follow it.

""" + NO_TOOLS + """

{skill}
"""

WITHOUT_SKILL = "You are a helpful assistant.\n\n" + NO_TOOLS

# Markup a model writes when it tries to call a tool that does not exist here.
TOOL_CALL = re.compile(r"<(?:antml:)?(?:invoke|function_calls|tool_use)\b")

PROFILE_PREFIX = """A document titled "Headcount company profile" is in this conversation:

{profile}

---

"""

JUDGE = """You grade one answer against one criterion.

Decide only whether the answer satisfies the criterion as it is written. Give no credit for a \
related point, for something implied, or for the quality of the answer overall. If the criterion \
says the answer does not do something, it is satisfied when the answer does not do it.

Reply with a JSON object and nothing else: {"evidence": "<the passage that decides it, quoted \
briefly, or 'none'>", "met": true or false}
"""

ROUTE_SCHEMA = {
    "type": "object",
    "properties": {"skill": {"type": "string"}},
    "required": ["skill"],
    "additionalProperties": False,
}
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"evidence": {"type": "string"}, "met": {"type": "boolean"}},
    "required": ["evidence", "met"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------------------------------------
# The tree


def load_skills():
    skills = {}
    for path in sorted(glob.glob(os.path.join("plugins", "*", "skills", "*", "SKILL.md"))):
        parts = path.split(os.sep)
        text = open(path, encoding="utf-8").read()
        match = re.search(r"^description:\s*(.+)$", text, re.M)
        skills[f"{parts[1]}:{parts[3]}"] = {
            "path": path,
            "text": text,
            "description": match.group(1).strip() if match else "",
        }
    return skills


def load_triggers():
    cases = []
    for path in sorted(glob.glob(os.path.join(TRIGGERS, "*.toml"))):
        for case in tomllib.load(open(path, "rb")).get("case", []):
            cases.append({**case, "file": path, "also": case.get("also", [])})
    return cases


def load_outputs():
    if not os.path.exists(OUTPUTS):
        return []
    return tomllib.load(open(OUTPUTS, "rb")).get("case", [])


def digest(*parts):
    """A short fingerprint of what a run was scored against, so a stale result can be seen."""
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:12]


def trigger_digest(skills, cases):
    listing = "\n".join(f"{name}\t{skill['description']}" for name, skill in sorted(skills.items()))
    asked = "\n".join(f"{c['expect']}\t{sorted(c['also'])}\t{c['prompt']}" for c in cases)
    return digest(ROUTER, listing, asked)


def output_digest(skills, cases):
    profile = open(PROFILE, encoding="utf-8").read() if os.path.exists(PROFILE) else ""
    body = json.dumps(cases, sort_keys=True)
    used = "\n".join(skills[c["skill"]]["text"] for c in cases if c["skill"] in skills)
    return digest(WITH_SKILL, WITHOUT_SKILL, PROFILE_PREFIX, JUDGE, profile, body, used)


# ---------------------------------------------------------------------------------------------
# check


def check_cases(skills, triggers, outputs):
    problems = []
    covered, seen = set(), {}
    for case in triggers:
        where = case["file"]
        expect, prompt = case.get("expect", ""), case.get("prompt", "").strip()
        if not prompt:
            problems.append(f"{where}: a case for {expect!r} has no prompt")
            continue
        if expect != NONE and expect not in skills:
            problems.append(f"{where}: expects {expect!r}, which is not a skill")
        for other in case["also"]:
            if other not in skills:
                problems.append(f"{where}: also accepts {other!r}, which is not a skill")
            if other == expect:
                problems.append(f"{where}: {expect!r} is listed as its own alternative")
        if prompt in seen:
            problems.append(f"{where}: the same prompt is used for {seen[prompt]!r} and {expect!r}")
        seen[prompt] = expect
        # A prompt that says the skill's name tests string matching, not the description. A
        # one-word name such as `tax` is exempt: nobody asks a tax question without the word.
        named = expect.split(":")[1].replace("-", " ") if expect != NONE else ""
        if " " in named and named in prompt.lower():
            problems.append(f"{where}: the prompt for {expect!r} contains the skill's own name")
        covered.add(expect)
    for name in sorted(set(skills) - covered):
        problems.append(f"{TRIGGERS}: no trigger case for {name}")
    if triggers and NONE not in covered:
        problems.append(f"{TRIGGERS}: no case that expects no skill to load")

    ids = set()
    for case in outputs:
        label = case.get("id", "?")
        if label in ids:
            problems.append(f"{OUTPUTS}: duplicate id {label!r}")
        ids.add(label)
        if case.get("skill") not in skills:
            problems.append(f"{OUTPUTS}: {label} names {case.get('skill')!r}, which is not a skill")
        if not case.get("prompt", "").strip():
            problems.append(f"{OUTPUTS}: {label} has no prompt")
        if len(case.get("criteria", [])) < 3:
            problems.append(f"{OUTPUTS}: {label} needs at least three criteria")
        if ("profile_prompt" in case) != ("profile_criteria" in case):
            problems.append(f"{OUTPUTS}: {label} needs both profile_prompt and profile_criteria")
        for criterion in case.get("criteria", []) + case.get("profile_criteria", []):
            if not re.match(r"The (answer|document|positioning statement) ", criterion):
                problems.append(f"{OUTPUTS}: {label} has a criterion that is not a statement about the answer: {criterion[:60]!r}")
    if any("profile_prompt" in case for case in outputs) and not os.path.exists(PROFILE):
        problems.append(f"{PROFILE} is missing, and the profile cases need it")
    return problems


def cmd_check(_args):
    skills, triggers, outputs = load_skills(), load_triggers(), load_outputs()
    problems = check_cases(skills, triggers, outputs)
    for path in sorted(glob.glob(os.path.join(RESULTS, "*.json"))):
        try:
            result = json.load(open(path, encoding="utf-8"))
            for key in ("kind", "provider", "model", "date", "digest", "rows", "usage"):
                if key not in result:
                    problems.append(f"{path}: missing {key!r}")
        except ValueError as error:
            problems.append(f"{path}: {error}")
    wanted = render_scorecard(skills, triggers, outputs)
    current = open(SCORECARD, encoding="utf-8").read() if os.path.exists(SCORECARD) else None
    if current != wanted:
        problems.append(f"{SCORECARD} is out of date — run scripts/run-evals.py report")
    for problem in problems:
        print(f"  {problem}")
    profile = sum(1 for case in outputs if "profile_prompt" in case)
    print(f"evals: {len(triggers)} trigger cases, {len(outputs)} output cases, "
          f"{profile} profile comparisons, {len(problems)} problems")
    return 1 if problems else 0


# ---------------------------------------------------------------------------------------------
# Reaching a model


class InfraError(Exception):
    """The call failed for a reason that says nothing about the model's answer."""


def parse_json(text):
    """The first JSON object in a reply, whether or not the model wrapped it in a code fence."""
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except ValueError:
        return None


class Anthropic:
    name = "anthropic"

    def __init__(self):
        try:
            import anthropic
        except ImportError:
            sys.exit("The anthropic provider needs the SDK: pip install anthropic")
        self.sdk = anthropic
        self.client = anthropic.Anthropic()

    def complete(self, model, system, user, schema=None):
        request = {
            "model": model,
            "max_tokens": 16000,
            # The system prompt is the long, repeated part: the full skill listing or one skill.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
        }
        if schema:
            request["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        # No fallback model is configured on purpose. A second model answering some of the cases
        # would put two models' results under one model's name.
        try:
            response = self.client.messages.create(**request)
        except self.sdk.RateLimitError as error:
            raise InfraError(f"rate limited: {error}") from error
        except self.sdk.APIStatusError as error:
            raise InfraError(f"API error {error.status_code}: {error}") from error
        except self.sdk.APIConnectionError as error:
            raise InfraError(f"connection error: {error}") from error
        if response.stop_reason in ("refusal", "max_tokens"):
            raise InfraError(f"stopped early: {response.stop_reason}")
        text = "".join(block.text for block in response.content if block.type == "text")
        usage = response.usage
        return text, {
            "input": usage.input_tokens,
            "output": usage.output_tokens,
            "cache_read": usage.cache_read_input_tokens or 0,
            "cache_write": usage.cache_creation_input_tokens or 0,
            "cost_usd": None,
        }


class ClaudeCli:
    name = "claude-cli"

    def complete(self, model, system, user, schema=None):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as handle:
            handle.write(system)
            system_file = handle.name
        command = [
            "claude", "-p", "--model", model, "--output-format", "json",
            "--system-prompt-file", system_file,
            # Nothing but this script's text reaches the model: no tools, no user or project
            # settings, no installed skills or plugins, no MCP servers.
            "--tools", "", "--setting-sources", "", "--disable-slash-commands", "--strict-mcp-config",
        ]
        try:
            # Run from an empty directory so no CLAUDE.md or project memory is picked up.
            with tempfile.TemporaryDirectory() as empty:
                done = subprocess.run(command, input=user, capture_output=True, text=True,
                                      timeout=600, cwd=empty)
        except subprocess.TimeoutExpired as error:
            raise InfraError("timed out") from error
        except FileNotFoundError:
            sys.exit("The claude-cli provider needs the `claude` command on PATH.")
        finally:
            os.unlink(system_file)
        try:
            reply = json.loads(done.stdout)
        except ValueError as error:
            raise InfraError(f"unreadable reply: {done.stdout[:200]!r} {done.stderr[:200]!r}") from error
        if done.returncode != 0 or reply.get("is_error"):
            raise InfraError(f"claude exited {done.returncode}: {str(reply.get('result'))[:200]}")
        if reply.get("stop_reason") not in (None, "end_turn"):
            raise InfraError(f"stopped early: {reply.get('stop_reason')}")
        usage = reply["usage"]
        return reply["result"], {
            "input": usage["input_tokens"],
            "output": usage["output_tokens"],
            "cache_read": usage.get("cache_read_input_tokens", 0),
            "cache_write": usage.get("cache_creation_input_tokens", 0),
            "cost_usd": reply.get("total_cost_usd"),
        }


PROVIDERS = {"anthropic": Anthropic, "claude-cli": ClaudeCli}


def total_usage(rows):
    total = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cost_usd": 0.0, "calls": 0}
    priced = True
    for row in rows:
        for usage in row.get("usage", []):
            total["calls"] += 1
            for key in ("input", "output", "cache_read", "cache_write"):
                total[key] += usage[key]
            if usage["cost_usd"] is None:
                priced = False
            else:
                total["cost_usd"] += usage["cost_usd"]
    # The SDK reports tokens, not money. A cost that was not measured is left out, not guessed.
    total["cost_usd"] = round(total["cost_usd"], 4) if priced and total["calls"] else None
    return total


def run_all(jobs, work, workers):
    """Run `work` over `jobs` a few at a time, keeping the order of the cases."""
    rows = [None] * len(jobs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(work, job): index for index, job in enumerate(jobs)}
        for count, future in enumerate(concurrent.futures.as_completed(futures), 1):
            rows[futures[future]] = future.result()
            print(f"\r  {count}/{len(jobs)}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    return rows


def commit():
    done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def write_result(kind, args, rows, fingerprint, extra=None):
    errors = sum(1 for row in rows if row["outcome"] == "error")
    partial = bool(args.limit or args.only)
    result = {
        "kind": kind,
        "provider": args.provider,
        "model": args.model,
        "date": datetime.date.today().isoformat(),
        "commit": commit(),
        "digest": fingerprint,
        "partial": partial,
        "errors": errors,
        "usage": total_usage(rows),
        **(extra or {}),
        "rows": rows,
    }
    if rows and errors / len(rows) > MAX_ERROR_SHARE:
        print(f"{errors} of {len(rows)} cases failed for reasons that are not the model's. "
              "Nothing was written. The first few:", file=sys.stderr)
        for row in [r for r in rows if r["outcome"] == "error"][:5]:
            print(f"  {row['detail']}", file=sys.stderr)
        return None, result
    # A run over part of the cases is a pilot. It is written where the scorecard does not read.
    folder = os.path.join(RESULTS, "pilot") if partial or args.pilot else RESULTS
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{kind}-{re.sub(r'[^a-z0-9.-]+', '-', args.model.lower())}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return path, result


def select(cases, args, key):
    if args.only:
        cases = [case for case in cases if args.only in key(case)]
    if args.limit:
        # Spread a pilot across the set instead of taking the first department.
        step = max(1, len(cases) // args.limit)
        cases = cases[::step][:args.limit]
    return cases


# ---------------------------------------------------------------------------------------------
# triggers


def cmd_triggers(args):
    skills, cases = load_skills(), load_triggers()
    problems = check_cases(skills, cases, [])
    if problems:
        sys.exit("The cases do not validate. Run: scripts/run-evals.py check")
    fingerprint = trigger_digest(skills, cases)
    cases = select(cases, args, lambda case: case["expect"])
    provider = PROVIDERS[args.provider]()
    listing = "\n".join(f"{name}: {skill['description']}" for name, skill in sorted(skills.items()))
    system = ROUTER.format(listing=listing)

    def work(case):
        row = {"expect": case["expect"], "also": case["also"], "prompt": case["prompt"], "usage": []}
        try:
            text, usage = provider.complete(args.model, system, case["prompt"], ROUTE_SCHEMA)
        except InfraError as error:
            return {**row, "got": None, "outcome": "error", "detail": str(error)}
        row["usage"].append(usage)
        reply = parse_json(text)
        got = str(reply.get("skill", "")).strip().strip("`") if isinstance(reply, dict) else ""
        if got != NONE and got not in skills:
            return {**row, "got": got or text[:80], "outcome": "invalid", "detail": "not a skill name"}
        if got == case["expect"]:
            outcome = "correct"
        elif got in case["also"]:
            outcome = "accepted"
        else:
            outcome = "wrong"
        return {**row, "got": got, "outcome": outcome, "detail": ""}

    print(f"triggers: {len(cases)} cases on {args.model} via {provider.name}", file=sys.stderr)
    rows = run_all(cases, work, args.workers)
    path, result = write_result("triggers", args, rows, fingerprint)
    summary = summarize_triggers(result)
    print(f"triggers: {summary['right']}/{summary['scored']} loaded the right skill "
          f"({summary['share']:.1%}); {summary['errors']} errors; usage {json.dumps(result['usage'])}")
    if path:
        print(f"written: {path}")
    return 0 if path else 1


def summarize_triggers(result):
    rows = [row for row in result["rows"] if row["outcome"] != "error"]
    right = sum(1 for row in rows if row["outcome"] in ("correct", "accepted"))
    exact = sum(1 for row in rows if row["outcome"] == "correct")
    return {
        "scored": len(rows),
        "right": right,
        "exact": exact,
        "share": right / len(rows) if rows else 0.0,
        "errors": result["errors"],
        "misses": [row for row in rows if row["outcome"] in ("wrong", "invalid")],
    }


# ---------------------------------------------------------------------------------------------
# outputs


def cmd_outputs(args):
    skills, cases = load_skills(), load_outputs()
    problems = check_cases(skills, load_triggers(), cases)
    if problems:
        sys.exit("The cases do not validate. Run: scripts/run-evals.py check")
    if not args.judge_model:
        sys.exit("outputs needs --judge-model, the model that grades the answers.")
    fingerprint = output_digest(skills, cases)
    cases = select(cases, args, lambda case: case["id"] + " " + case["skill"])
    provider = PROVIDERS[args.provider]()
    profile = open(PROFILE, encoding="utf-8").read()

    # One job is one answer to grade. `arm` says what the model was given.
    jobs = []
    for case in cases:
        loaded = WITH_SKILL.format(skill=skills[case["skill"]]["text"])
        jobs.append((case, "skill", "without", WITHOUT_SKILL, case["prompt"], case["criteria"]))
        jobs.append((case, "skill", "with", loaded, case["prompt"], case["criteria"]))
        if "profile_prompt" in case:
            asked = case["profile_prompt"]
            jobs.append((case, "profile", "without", loaded, asked, case["profile_criteria"]))
            jobs.append((case, "profile", "with", loaded,
                         PROFILE_PREFIX.format(profile=profile) + asked, case["profile_criteria"]))

    def work(job):
        case, test, arm, system, user, criteria = job
        row = {"id": case["id"], "skill": case["skill"], "test": test, "arm": arm, "usage": []}
        try:
            answer, usage = provider.complete(args.model, system, user)
            row["usage"].append(usage)
            if not answer.strip():
                raise InfraError("empty answer")
            if TOOL_CALL.search(answer):
                # Not an answer to grade: the model tried to act, and the test has nothing to act on.
                raise InfraError("answered with a tool call")
            grades = []
            for criterion in criteria:
                # The judge sees the request as the person typed it, never the profile or the skill,
                # so it cannot tell which arm it is grading.
                asked = case["profile_prompt"] if test == "profile" else case["prompt"]
                text, usage = provider.complete(
                    args.judge_model, JUDGE,
                    f"REQUEST\n{asked}\n\nANSWER\n{answer}\n\nCRITERION\n{criterion}", JUDGE_SCHEMA)
                row["usage"].append(usage)
                verdict = parse_json(text)
                if not isinstance(verdict, dict) or not isinstance(verdict.get("met"), bool):
                    raise InfraError(f"judge reply was not a verdict: {text[:120]!r}")
                grades.append({"criterion": criterion, "met": verdict["met"],
                               "evidence": str(verdict.get("evidence", ""))[:300]})
        except InfraError as error:
            print(f"\n  error in {case['id']} ({test}, {arm}): {str(error)[:120]}", file=sys.stderr)
            return {**row, "outcome": "error", "detail": str(error), "answer": None, "grades": []}
        return {**row, "outcome": "graded", "detail": "", "answer": answer, "grades": grades}

    print(f"outputs: {len(jobs)} answers on {args.model}, graded by {args.judge_model}, "
          f"via {provider.name}", file=sys.stderr)
    rows = run_all(jobs, work, args.workers)
    path, result = write_result("outputs", args, rows, fingerprint, {"judge_model": args.judge_model})
    summary = summarize_outputs(result)
    for test in ("skill", "profile"):
        pair = summary[test]
        if pair["with"]["total"]:
            print(f"outputs, {test}: without {pair['without']['met']}/{pair['without']['total']}, "
                  f"with {pair['with']['met']}/{pair['with']['total']}")
    print(f"outputs: {result['errors']} errors; usage {json.dumps(result['usage'])}")
    if path:
        print(f"written: {path}")
    return 0 if path else 1


def summarize_outputs(result):
    """Criteria met, by test and arm, counting only cases graded in both arms.

    A case that errored in one arm is dropped from both. Otherwise the two arms would be scored on
    different cases and the difference would mean nothing.
    """
    graded = {}
    for row in result["rows"]:
        if row["outcome"] == "graded":
            graded[(row["id"], row["test"], row["arm"])] = row
    summary = {test: {arm: {"met": 0, "total": 0, "cases": 0} for arm in ("without", "with")}
               for test in ("skill", "profile")}
    by_case = []
    for (label, test, arm), row in sorted(graded.items()):
        if arm != "with" or (label, test, "without") not in graded:
            continue
        pair = {"with": row, "without": graded[(label, test, "without")]}
        entry = {"id": label, "skill": row["skill"], "test": test}
        for side, answer in pair.items():
            met = sum(1 for grade in answer["grades"] if grade["met"])
            summary[test][side]["met"] += met
            summary[test][side]["total"] += len(answer["grades"])
            summary[test][side]["cases"] += 1
            entry[side] = met
        entry["of"] = len(row["grades"])
        by_case.append(entry)
    summary["by_case"] = by_case
    return summary


# ---------------------------------------------------------------------------------------------
# report


def share(met, total):
    return f"{met / total:.0%}" if total else "n/a"


def load_results():
    results = []
    for path in sorted(glob.glob(os.path.join(RESULTS, "*.json"))):
        results.append(json.load(open(path, encoding="utf-8")))
    return results


def headline(results=None):
    """The newest full trigger run, as the one number the README shows. None until a run exists."""
    runs = [r for r in (load_results() if results is None else results) if r["kind"] == "triggers"]
    if not runs:
        return None
    newest = max(runs, key=lambda run: run["date"])
    summary = summarize_triggers(newest)
    return {"share": summary["share"], "right": summary["right"], "scored": summary["scored"],
            "model": newest["model"], "date": newest["date"]}


def render_scorecard(skills, triggers, outputs):
    results = load_results()
    now = {"triggers": trigger_digest(skills, triggers), "outputs": output_digest(skills, outputs)}
    profile = sum(1 for case in outputs if "profile_prompt" in case)
    lines = [
        "# Evals",
        "",
        "<!-- Generated by scripts/run-evals.py report. Do not edit. -->",
        "",
        "Two measurements of the skills, taken by running them. Each number below comes from a",
        "result file in `evals/results/`, which records every case, what the model did, and what it",
        "cost in tokens.",
        "",
        "| Test | Question | Cases |",
        "|---|---|---|",
        f"| Triggers | Given a request, does the right skill load? | {len(triggers)} requests: one "
        f"or more for each of the {len(skills)} skills, and "
        f"{sum(1 for c in triggers if c['expect'] == NONE)} that no skill should answer |",
        f"| Outputs | Does loading the skill change the answer the way the skill intends? | "
        f"{len(outputs)} requests, each answered with and without the skill and graded on "
        f"{sum(len(c['criteria']) for c in outputs)} criteria |",
        f"| Company profile | Does the answer use the company's facts when the profile is present? | "
        f"{profile} requests, each answered with and without the profile and graded on "
        f"{sum(len(c.get('profile_criteria', [])) for c in outputs)} criteria |",
        "",
    ]
    if not results:
        lines += [
            "## Results",
            "",
            "No run has been recorded yet. The cases and the runner are in place; a result appears",
            "here when someone runs `scripts/run-evals.py triggers` or `outputs` and commits the file",
            "it writes.",
            "",
        ]
    trigger_runs = [r for r in results if r["kind"] == "triggers"]
    if trigger_runs:
        lines += ["## Triggers", "",
                  "| Model | Right skill loaded | Exact | Date | Commit | Note |", "|---|---|---|---|---|---|"]
        for run in trigger_runs:
            summary = summarize_triggers(run)
            note = [] if run["digest"] == now["triggers"] else ["cases or descriptions changed since"]
            if summary["errors"]:
                note.append(f"{summary['errors']} calls failed and are not counted")
            lines.append(
                f"| `{run['model']}` | **{summary['share']:.1%}** ({summary['right']} of "
                f"{summary['scored']}) | {summary['exact']} | {run['date']} | `{run['commit']}` | "
                f"{'; '.join(note)} |")
        lines += ["",
                  "\"Right skill loaded\" counts the expected skill and any alternative the case lists as",
                  "equally correct. \"Exact\" counts the expected skill only.", ""]
        for run in trigger_runs:
            misses = summarize_triggers(run)["misses"]
            if not misses:
                continue
            lines += [f"### Misses on `{run['model']}`", "",
                      "| Request | Expected | Loaded |", "|---|---|---|"]
            for row in misses:
                asked = row["prompt"] if len(row["prompt"]) <= 110 else row["prompt"][:107] + "..."
                lines.append(f"| {asked} | `{row['expect']}` | `{row['got']}` |")
            lines.append("")
    output_runs = [r for r in results if r["kind"] == "outputs"]
    if output_runs:
        lines += ["## Outputs and company profile", "",
                  "Criteria met, out of all criteria, counting only cases graded in both arms.", "",
                  "| Model | Judge | Without skill | With skill | Without profile | With profile | Date | Commit | Note |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for run in output_runs:
            summary = summarize_outputs(run)
            cells = []
            for test in ("skill", "profile"):
                for arm in ("without", "with"):
                    part = summary[test][arm]
                    cells.append(f"{share(part['met'], part['total'])} ({part['met']} of {part['total']})")
            note = [] if run["digest"] == now["outputs"] else ["cases or skills changed since"]
            if run["errors"]:
                note.append(f"{run['errors']} answers failed and are not counted")
            lines.append(f"| `{run['model']}` | `{run['judge_model']}` | {' | '.join(cells)} | "
                         f"{run['date']} | `{run['commit']}` | {'; '.join(note)} |")
        lines.append("")
        for run in output_runs:
            lines += [f"### By case on `{run['model']}`", "",
                      "| Case | Skill | Test | Without | With | Of |", "|---|---|---|---|---|---|"]
            for entry in summarize_outputs(run)["by_case"]:
                lines.append(f"| {entry['id']} | `{entry['skill']}` | {entry['test']} | "
                             f"{entry['without']} | {entry['with']} | {entry['of']} |")
            lines.append("")
    lines += [
        "## What these numbers do not say",
        "",
        "- The trigger test reproduces the choice a harness makes, outside the harness. Claude Code",
        "  and ChatGPT wrap the same skill list in their own instructions, and may choose differently.",
        "- The output criteria are taken from each skill, so the test shows that a skill changes the",
        "  answer in the direction the skill intends. It does not show that the direction is right.",
        "- The grader is a model. Each verdict is stored with the passage it was based on, in the",
        "  result file, so a disputed grade can be read.",
        "- Each case ran once. A difference of a few points between two runs is within the noise.",
        f"- The company in the profile test is invented. See `{PROFILE}`.",
        "",
        "## Run it",
        "",
        "```",
        "python3 scripts/run-evals.py check",
        "python3 scripts/run-evals.py triggers --provider anthropic --model <model>",
        "python3 scripts/run-evals.py outputs  --provider anthropic --model <model> --judge-model <model>",
        "python3 scripts/run-evals.py report",
        "```",
        "",
        "`--limit N` runs a spread of N cases as a pilot and writes to `evals/results/pilot/`, which",
        "this page does not read. `--provider claude-cli` uses a signed-in Claude Code in place of an",
        "API key.",
        "",
    ]
    return "\n".join(lines)


def cmd_report(args):
    wanted = render_scorecard(load_skills(), load_triggers(), load_outputs())
    current = open(SCORECARD, encoding="utf-8").read() if os.path.exists(SCORECARD) else None
    if args.check:
        if current != wanted:
            print(f"  {SCORECARD} is out of date — run scripts/run-evals.py report")
            return 1
        print("eval scorecard is current")
        return 0
    with open(SCORECARD, "w", encoding="utf-8") as handle:
        handle.write(wanted)
    print(f"{SCORECARD} written")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate cases and scorecard; no model")
    for name in ("triggers", "outputs"):
        run = commands.add_parser(name, help=f"run the {name} test against a model")
        run.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
        run.add_argument("--model", required=True, help="the model being measured")
        run.add_argument("--limit", type=int, help="run a spread of this many cases, as a pilot")
        run.add_argument("--only", help="run only cases whose skill or id contains this text")
        run.add_argument("--pilot", action="store_true", help="write to the pilot folder")
        run.add_argument("--workers", type=int, default=4)
        if name == "outputs":
            run.add_argument("--judge-model", help="the model that grades the answers")
    report = commands.add_parser("report", help="rewrite the scorecard from recorded results")
    report.add_argument("--check", action="store_true")
    args = parser.parse_args()
    return {"check": cmd_check, "triggers": cmd_triggers, "outputs": cmd_outputs,
            "report": cmd_report}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
