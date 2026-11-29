#!/usr/bin/env python3
"""Tell every skill to look for the company profile before it answers.

`executive:company-onboarding` interviews once and writes a one-page company profile. A profile
nothing reads is a document, so this puts the same short instruction at the end of every skill:
where the profile is, to use it in place of asking, and what to do when there is none.

It is generated instead of written into 173 files by hand for the usual reason. The instruction
will change, a new skill would be added without it, and the copies would drift. `--check` fails the
build when any skill is missing the block or carries an old one.

The block sits between markers. Where a skill also carries the handoff block written by
`build-handoff.py`, this one goes immediately above it, and that script keeps its own block last.
The two scripts therefore agree on one layout whichever runs first, which is what lets each be
verified on its own.

The onboarding skill itself carries no block: it is the skill that writes the profile.

Everything is read from the tree the script runs in, so `build-vertical.py` can run it inside an
emitted repository, where the skills a vertical brings need the block too.
"""
import argparse
import glob
import os
import re
import sys

BEGIN = "<!-- BEGIN GENERATED: company-context -->"
END = "<!-- END GENERATED: company-context -->"
BLOCK = re.compile(r"\n*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n*", re.S)
HANDOFF = "<!-- BEGIN GENERATED: handoff -->"
ONBOARDING = ("executive", "company-onboarding")
PROFILE_PATH = ".headcount/company.md"
PROFILE_TITLE = "Headcount company profile"


def render_block(department):
    onboarding = f"`{ONBOARDING[0]}:{ONBOARDING[1]}`"
    return "\n".join([
        BEGIN,
        "## Company context",
        "",
        f"Before answering, look for the company profile: the file `{PROFILE_PATH}` in the working "
        f"folder, or a document titled \"{PROFILE_TITLE}\" in the conversation, the project's "
        "instructions or files, or saved memory. Where there is one, answer for that company and "
        "do not ask for anything it already states. Where it conflicts with what the person says "
        "now, the person is right, and say that the profile looks out of date. Where there is "
        "none, carry on: ask only for the facts this question turns on, and mention once that "
        f"{onboarding} records them so they are not asked again.",
        END,
        "",
    ])


def place(text, block):
    """The skill with exactly one context block: above the handoff block, or last."""
    body = BLOCK.sub("\n\n", text)
    if HANDOFF in body:
        head, tail = body.split(HANDOFF, 1)
        return head.rstrip("\n") + "\n\n" + block + "\n" + HANDOFF + tail
    return body.rstrip("\n") + "\n\n" + block


def remove(text):
    body = BLOCK.sub("\n\n", text)
    if HANDOFF in body:
        head, tail = body.split(HANDOFF, 1)
        return head.rstrip("\n") + "\n\n" + HANDOFF + tail
    return body.rstrip("\n") + "\n"


def targets():
    wanted = {}
    has_onboarding = os.path.exists(os.path.join("plugins", *ONBOARDING[:1], "skills", ONBOARDING[1], "SKILL.md"))
    for path in sorted(glob.glob(os.path.join("plugins", "*", "skills", "*", "SKILL.md"))):
        parts = path.split(os.sep)
        department, skill = parts[1], parts[3]
        current = open(path, encoding="utf-8").read()
        if not has_onboarding or (department, skill) == ONBOARDING:
            wanted[path] = remove(current)
        else:
            wanted[path] = place(current, render_block(department))
    return wanted


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if anything is out of date")
    args = parser.parse_args()

    wanted = targets()
    stale = []
    for path, content in wanted.items():
        if open(path, encoding="utf-8").read() == content:
            continue
        stale.append(path)
        if not args.check:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)

    carrying = sum(1 for content in wanted.values() if BEGIN in content)
    if args.check:
        for path in stale:
            print(f"  {path}: out of date — run scripts/build-context.py")
        print(f"company context: {carrying} skills, {len(stale)} problems")
        return 1 if stale else 0
    print(f"company context: {carrying} skills, {len(stale)} files written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
