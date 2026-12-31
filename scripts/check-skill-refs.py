#!/usr/bin/env python3
"""Verify that every `department:skill` reference resolves, in the docs and in the skills.

Prose naming specific skills rots as skills are renamed or consolidated — and this repository
has already consolidated once, losing six capabilities in the process. A reference to a skill
that no longer exists is a broken promise to a reader, and nothing else in the tree catches it.

Skill bodies are checked as well as the documentation, per D32. They were unchecked until then,
and four of the references inside them were already broken — including one pointing at a skill
that had never existed. Skill files are where readers follow references from most, so the
argument for checking the docs applies to them with more force, not less.

Only tokens whose prefix is a real department directory are checked, so ordinary prose with a
colon in it is ignored rather than guessed at.
"""
import glob
import os
import re
import sys

DOCS = (
    ["README.md", "CONTRIBUTING.md"]
    + sorted(glob.glob("docs/**/*.md", recursive=True))
    + sorted(glob.glob("plugins/**/SKILL.md", recursive=True))
)
# The generated source catalog also lists skills a vertical adds to a core department. Only it may
# name them: anywhere else, a core reader would be sent to a skill that is not installed.
CATALOG = "docs/SOURCES.md"
# `dept:skill` inside backticks — the convention this repository uses for addressing a skill.
REF = re.compile(r"`([a-z][a-z0-9-]*):([a-z][a-z0-9-]*)`")


def main():
    departments = {
        os.path.basename(os.path.dirname(os.path.dirname(m)))
        for m in glob.glob("plugins/*/.claude-plugin/plugin.json")
    }
    if not departments:
        print("  no departments found — run from the repository root")
        return 1

    problems = []
    checked = 0
    for path in DOCS:
        if not os.path.exists(path):
            continue
        for n, line in enumerate(open(path, encoding="utf-8"), 1):
            for dept, skill in REF.findall(line):
                if dept not in departments:
                    continue  # not a skill reference, just prose with a colon
                checked += 1
                found = os.path.exists(f"plugins/{dept}/skills/{skill}/SKILL.md")
                if not found and path == CATALOG:
                    found = bool(glob.glob(f"verticals/*/skills/{dept}/{skill}/SKILL.md"))
                if not found:
                    problems.append(f"{path}:{n}: `{dept}:{skill}` does not exist")

    for p in problems:
        print(f"  {p}")
    print(f"skill references: {checked} checked, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
