#!/usr/bin/env python3
"""Find two skills that claim the same request.

A skill loads because its description matches what someone asked. When two descriptions promise the
same thing in the same words, either can load, and they give different advice. D34 recorded one
such pair, found by reading all the descriptions by hand. This does that reading on every change,
without a model, so it costs nothing and runs in CI.

The test is deliberately narrow. It looks only at the trigger clause of each description, the part
from "Use this" onward, because that is where a skill says when to load, and it skips a sentence
that points at another skill by name, because that sentence gives a request away. It reduces the clause to
content words, and reports a pair of skills when they share a phrase of two or more consecutive
content words that no third skill uses. A phrase three skills share is vocabulary. A phrase exactly
two share is a claim on the same request.

A pair that is legitimate goes in `evals/overlap-allow.toml` with the reason and the phrase it was
accepted for. The check then fails only on a pair nobody has looked at, or on a listed pair that no
longer overlaps, so the list cannot rot.
"""
import collections
import glob
import os
import re
import sys
import tomllib

ALLOW = os.path.join("evals", "overlap-allow.toml")
STOP = set("""
a an and any are as at be been before but by can for from has have how if in into is it its more
most much no not of on or our so than that the their them then these this those to up use used using
want was what when where whether which while who why will with without you your yours
about across after again against all also already because being between both each either every
existing get gets give given need needs new one only other out over own same should some such
there they through under until very well
anyone anything does doing done feel help keep make making nobody someone something still thing
versu whenever worth
""".split())


def words(text):
    out = []
    for word in re.findall(r"[a-z][a-z0-9-]*", re.sub(r"['’]s\b", "", text.lower())):
        if word in STOP:
            out.append(None)
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(None if word in STOP else word)
    return out


def phrases(text):
    """Every run of two or three consecutive content words, broken at punctuation and stop words."""
    found = set()
    for clause in re.split(r"[,.;:()—]| - ", text):
        run = words(clause)
        for size in (2, 3):
            for i in range(len(run) - size + 1):
                gram = run[i:i + size]
                if None not in gram:
                    found.add(" ".join(gram))
    return found


def trigger(description):
    """The clause that says when to load, less any sentence that hands off to a named skill.

    "For social graphics, use `marketing:visual-content` instead" names the other skill's territory
    in order to give it away. Counting that as a claim would report every resolved overlap forever.
    """
    cut = re.search(r"\bUse this\b", description)
    clause = description[cut.start():] if cut else description
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", clause) if "`" not in s)


def load():
    skills = {}
    for path in sorted(glob.glob(os.path.join("plugins", "*", "skills", "*", "SKILL.md"))):
        parts = path.split(os.sep)
        text = open(path, encoding="utf-8").read()
        match = re.search(r"^description:\s*(.+)$", text, re.M)
        if match:
            skills[f"{parts[1]}:{parts[3]}"] = phrases(trigger(match.group(1)))
    return skills


def overlaps(skills):
    owners = collections.defaultdict(set)
    for name, grams in skills.items():
        for gram in grams:
            owners[gram].add(name)
    pairs = collections.defaultdict(set)
    for gram, names in owners.items():
        if len(names) == 2:
            pairs[tuple(sorted(names))].add(gram)
    # A three-word phrase always carries its two-word halves; report the longest only.
    for pair, grams in pairs.items():
        longest = {g for g in grams if not any(g != h and g in h for h in grams)}
        pairs[pair] = longest
    return pairs


def main():
    skills = load()
    found = overlaps(skills)
    allowed = {}
    if os.path.exists(ALLOW):
        for entry in tomllib.load(open(ALLOW, "rb")).get("pair", []):
            allowed[tuple(sorted(entry["skills"]))] = entry

    problems = []
    for pair, grams in sorted(found.items()):
        entry = allowed.get(pair)
        if not entry:
            problems.append(f"{pair[0]} and {pair[1]} both claim: {', '.join(sorted(grams))}")
            continue
        fresh = grams - set(entry.get("phrases", []))
        if fresh:
            problems.append(
                f"{pair[0]} and {pair[1]} now also both claim: {', '.join(sorted(fresh))} "
                f"— accepted only for: {', '.join(entry.get('phrases', []))}"
            )
    for pair, entry in sorted(allowed.items()):
        if entry.get("status") not in ("distinct", "open"):
            problems.append(f"{ALLOW}: {pair[0]} and {pair[1]} need status \"distinct\" or \"open\"")
        if not entry.get("reason", "").strip():
            problems.append(f"{ALLOW}: {pair[0]} and {pair[1]} are listed without a reason")
        if pair not in found:
            problems.append(f"{ALLOW}: {pair[0]} and {pair[1]} no longer overlap — remove the entry")
        for name in pair:
            if name not in skills:
                problems.append(f"{ALLOW}: {name} is not a skill")

    for problem in problems:
        print(f"  {problem}")
    unresolved = sum(1 for entry in allowed.values() if entry.get("status") == "open")
    print(f"trigger overlap: {len(skills)} skills, {len(found)} overlapping pairs, "
          f"{len(allowed)} reviewed ({unresolved} open), {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
