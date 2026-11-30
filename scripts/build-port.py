#!/usr/bin/env python3
"""Generate the manifests other tools read, so this repository installs outside Claude Code too.

ChatGPT and Codex came first and the reasoning below was written for them. Cursor and GitHub
Copilot CLI were added the same way, and what each needs is in the table and in D48:

    Cursor         plugins/<dept>/.cursor-plugin/plugin.json   .cursor-plugin/marketplace.json
    Copilot CLI    nothing new: it reads the Claude manifests, so `--check` verifies that they
                   stay inside the fields and limits Copilot documents
    Gemini CLI     nothing: it installs a skill directory straight from a repository path

The skills need no porting. ChatGPT and Claude Code read the same `SKILL.md` — YAML frontmatter
with `name` and `description`, a body, and optional `scripts/`, `references/` and `assets/`
alongside. What differs is where each tool looks for the manifests that describe a bundle:

    Claude Code    plugins/<dept>/.claude-plugin/plugin.json   .claude-plugin/marketplace.json
    OpenAI/Codex   plugins/<dept>/.codex-plugin/plugin.json    .agents/plugins/marketplace.json

So the port is a second set of manifests over the same tree, not a second tree. That is why this
emits *into* the repository rather than into `dist/` the way `build-vertical.py` does: there is no
fork to keep in step, one clone installs in either tool, and a skill fixed once is fixed for both.

The alternative, which this repository already had proposed to it, is to copy the whole tree into a
`Codex/` directory. That is the fork D8 rejected, and the copy offered was a month stale before it
was reviewed. Sixteen small generated manifests do the same job and cannot drift.

Generated, never hand-edited: `--check` fails the build when a manifest drifts from its Claude
counterpart.
"""
import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Display titles live in build-readme.py's META and nowhere else. Parsed rather than imported,
# because importing that module runs its tree walk as a side effect; parsed rather than duplicated,
# because a second copy of sixteen titles is a second thing to forget.
META_ENTRY = re.compile(r'^\s*"([a-z-]+)":\s*\(\s*\d+,\s*"([^"]+)",\s*"([^"]+)"\s*\),', re.M)

# Codex publishes no category vocabulary, and its own marketplace entries use a small set of broad
# labels. Everything here is a business function, so one conservative label beats sixteen guesses.
CATEGORY = "Productivity"


def titles():
    source = open(os.path.join(ROOT, "scripts", "build-readme.py"), encoding="utf-8").read()
    found = {slug: title for slug, title, _ in META_ENTRY.findall(source)}
    if not found:
        sys.exit("build-port: could not read META from scripts/build-readme.py")
    return found


def departments(marketplace):
    return [p["name"] for p in marketplace["plugins"]]


def codex_plugin(claude, title, license_="MIT"):
    """The Codex manifest for one department, from the Claude manifest of the same department.

    `license_` is a parameter because `build-vertical.py` calls this for departments that are not
    the core's to license: a vertical that is sold carries its own terms.
    """
    return {
        "name": claude["name"],
        "version": claude["version"],
        "description": claude["description"],
        "author": claude["author"],
        "repository": claude.get("repository", ""),
        "license": license_,
        "keywords": claude.get("keywords", []),
        # A path, not a list — Codex discovers the directory. One less thing to regenerate when a
        # skill is added.
        "skills": "./skills/",
        "interface": {
            "displayName": title,
            "category": CATEGORY,
            "shortDescription": f"{title}, as an installable department",
            "longDescription": claude["description"],
            "developerName": claude["author"]["name"],
        },
    }


def codex_marketplace(marketplace):
    """The marketplace file ChatGPT and Codex read, from the Claude marketplace beside it."""
    return json.dumps({
        "name": marketplace["name"],
        "interface": {"displayName": marketplace["name"]},
        "plugins": [
            {
                "name": p["name"],
                "source": {"source": "local", "path": f"./plugins/{p['name']}"},
                "policy": {"installation": "AVAILABLE"},
                "category": CATEGORY,
            }
            for p in marketplace["plugins"]
        ],
    }, indent=2) + "\n"


def cursor_plugin(claude, license_="MIT"):
    """The Cursor manifest for one department. Only fields Cursor's plugin reference documents.

    No `skills` path: Cursor discovers `skills/*/SKILL.md` by folder when the field is absent, and
    a declared path replaces discovery, which is one more thing that could point at nothing.
    """
    return {
        "name": claude["name"],
        "version": claude["version"],
        "description": claude["description"],
        "author": claude["author"],
        "repository": claude.get("repository", ""),
        "license": license_,
        "keywords": claude.get("keywords", []),
    }


def cursor_marketplace(marketplace):
    """`.cursor-plugin/marketplace.json`: Cursor's manifest for a repository holding many plugins."""
    return json.dumps({
        "name": marketplace["name"],
        "owner": marketplace["owner"],
        "metadata": marketplace.get("metadata", {}),
        "plugins": [
            {"name": p["name"], "source": f"plugins/{p['name']}", "description": p["description"]}
            for p in marketplace["plugins"]
        ],
    }, indent=2) + "\n"


# What GitHub Copilot CLI documents for the manifests it shares with Claude Code. Copilot reads
# `.claude-plugin/marketplace.json` and each `.claude-plugin/plugin.json` directly, so there is
# nothing to generate. There is something to hold still: a field or a length Claude accepts and
# Copilot does not would break the install there without failing anything here.
COPILOT_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
COPILOT_PLUGIN_FIELDS = {
    "name", "description", "version", "author", "homepage", "repository", "license", "keywords",
    "category", "tags", "agents", "skills", "commands", "hooks", "extensions", "mcpServers",
    "lspServers",
}
COPILOT_ENTRY_FIELDS = COPILOT_PLUGIN_FIELDS - {"extensions"} | {"source", "strict"}
COPILOT_MAX_NAME, COPILOT_MAX_DESCRIPTION = 64, 1024


def copilot_problems(marketplace, manifests):
    """Where the Claude manifests step outside what Copilot CLI's plugin reference accepts."""
    found = []

    def name_ok(value):
        return bool(COPILOT_NAME.match(value or "")) and len(value) <= COPILOT_MAX_NAME

    if not name_ok(marketplace.get("name")):
        found.append("marketplace name is not kebab-case of at most 64 characters")
    if not marketplace.get("owner", {}).get("name"):
        found.append("marketplace has no owner name")
    for entry in marketplace["plugins"]:
        label = f"marketplace entry {entry.get('name')}"
        if not name_ok(entry.get("name")):
            found.append(f"{label}: name is not kebab-case of at most 64 characters")
        if not entry.get("source"):
            found.append(f"{label}: no source")
        if len(entry.get("description", "")) > COPILOT_MAX_DESCRIPTION:
            found.append(f"{label}: description is over {COPILOT_MAX_DESCRIPTION} characters")
        for key in sorted(set(entry) - COPILOT_ENTRY_FIELDS):
            found.append(f"{label}: field `{key}` is not one Copilot documents")
    for department, claude in manifests.items():
        label = f"plugins/{department}/.claude-plugin/plugin.json"
        if not name_ok(claude.get("name")):
            found.append(f"{label}: name is not kebab-case of at most 64 characters")
        if len(claude.get("description", "")) > COPILOT_MAX_DESCRIPTION:
            found.append(f"{label}: description is over {COPILOT_MAX_DESCRIPTION} characters")
        if "author" in claude and not claude["author"].get("name"):
            found.append(f"{label}: author has no name")
        for key in sorted(set(claude) - COPILOT_PLUGIN_FIELDS):
            found.append(f"{label}: field `{key}` is not one Copilot documents")
    return found


def agents_md(department_count, skill_count, titles_by_slug, order):
    """The cross-tool repository context file.

    AGENTS.md is read by Codex, Cursor, Gemini CLI, Copilot and others, and describes the repository
    to an agent working *in* it — which is a different job from the skills, which describe how to do
    business work. Generated so the counts cannot go stale.
    """
    lines = [
        "# AGENTS.md",
        "",
        "<!-- Generated by scripts/build-port.py. Do not edit. -->",
        "",
        f"An agent organization structured as a company: {department_count} departments, "
        f"{skill_count} skills, each department installable on its own.",
        "",
        "This file describes the repository to an agent working *on* it. The skills under "
        "`plugins/` are a different thing — they describe how to do the work of a function, and "
        "they load when a request matches their description.",
        "",
        "## Installing, in any tool",
        "",
        "The skills are identical. Only the manifests differ, and all are generated from the same "
        "tree, so a skill fixed once is fixed everywhere.",
        "",
        "| | Manifests |",
        "|---|---|",
        "| Claude Code | `plugins/<department>/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` |",
        "| ChatGPT / Codex | `plugins/<department>/.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json` |",
        "| Cursor | `plugins/<department>/.cursor-plugin/plugin.json`, `.cursor-plugin/marketplace.json` |",
        "| GitHub Copilot CLI | the Claude Code manifests, read as they are |",
        "| Gemini CLI | none: `gemini skills install` takes a skill's path in this repository |",
        "",
        "## Before you open a pull request",
        "",
        "```",
        "./scripts/check-all.sh",
        "```",
        "",
        "Every check CI runs, in one script — the workflow calls this same file, so the two cannot "
        "drift. Stage new files first: the surface guard reads `git ls-files`, so an unstaged file "
        "is invisible to it and the check passes locally then fails in CI.",
        "",
        "## Rules that are enforced rather than suggested",
        "",
        "- **One owner per path.** `docs/AGENT-SURFACES.md` maps every tracked path to exactly one "
        "agent, and no two owners may claim the same path. A new department adds its roster row, "
        "its surface block and its charter in the same change.",
        "- **Generated files are never hand-edited.** The README, the org chart, the social card, "
        "each skill's `references/sources.md` and `references/departments.md`, and these manifests are all emitted from the tree "
        "and verified with `--check`. An edit to one is lost on the next regenerate.",
        "- **Sources are references, never copies.** `sources/*.toml` maps outside authorities to "
        "the skills they settle questions for, and `scripts/build-sources.py` emits each skill's "
        "list into its own `references/sources.md`. The `license` field decides whether an agent "
        "may quote a source or only cite it — most of what a professional must cite is not open, "
        "so when torn between two classes take the more restrictive one.",
        "- **Verticals emit one way.** `verticals/<slug>/` plus the core emits a standalone "
        "repository via `scripts/build-vertical.py`. Generated output is never hand-edited and is "
        "not committed; `--verify` emits to a temporary directory and runs the emitted "
        "repository's own checks instead.",
        "- **US English**, by exact word form. `scripts/check-us-english.py --fix` rewrites. It "
        "leaves URLs alone, which it did not always do.",
        "- **No third-party licensed content.** All prose here is original; "
        "`scripts/check-provenance.py` is the backstop.",
        "",
        "## Departments",
        "",
    ]
    lines += [f"- `{slug}` — {titles_by_slug[slug]}" for slug in order]
    lines += [""]
    return "\n".join(lines)


def build():
    marketplace = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"),
                                 encoding="utf-8"))
    titles_by_slug = titles()
    order = departments(marketplace)

    wanted = {}
    manifests = {}
    total = 0
    for department in order:
        claude_path = f"plugins/{department}/.claude-plugin/plugin.json"
        claude = json.load(open(os.path.join(ROOT, claude_path), encoding="utf-8"))
        total += len(glob.glob(os.path.join(ROOT, "plugins", department, "skills", "*", "SKILL.md")))
        wanted[f"plugins/{department}/.codex-plugin/plugin.json"] = json.dumps(
            codex_plugin(claude, titles_by_slug[department]), indent=2) + "\n"
        wanted[f"plugins/{department}/.cursor-plugin/plugin.json"] = json.dumps(
            cursor_plugin(claude), indent=2) + "\n"
        manifests[department] = claude

    wanted[".agents/plugins/marketplace.json"] = codex_marketplace(marketplace)
    wanted[".cursor-plugin/marketplace.json"] = cursor_marketplace(marketplace)

    wanted["AGENTS.md"] = agents_md(len(order), total, titles_by_slug, order)
    return wanted, copilot_problems(marketplace, manifests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report drift instead of writing")
    args = parser.parse_args()

    wanted, copilot = build()
    # A department removed from the tree must lose its generated manifests too, or a marketplace
    # advertises a plugin that is not there.
    stale = sorted(set(glob.glob("plugins/*/.codex-plugin/plugin.json")
                       + glob.glob("plugins/*/.cursor-plugin/plugin.json")) - set(wanted))

    if args.check:
        drifted = [p for p, text in sorted(wanted.items())
                   if not os.path.exists(p) or open(p, encoding="utf-8").read() != text]
        for path in drifted:
            print(f"  stale or missing: {path}")
        for path in stale:
            print(f"  department no longer exists: {path}")
        for problem in copilot:
            print(f"  copilot: {problem}")
        problems = len(drifted) + len(stale)
        if problems:
            print("  run: python3 scripts/build-port.py")
        print(f"tool manifests: {len(wanted)} expected, {problems} out of date, "
              f"{len(copilot)} outside what Copilot reads")
        return 1 if problems or copilot else 0

    for path, text in sorted(wanted.items()):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    for path in stale:
        os.remove(path)
    print(f"tool manifests: {len(wanted)} written"
          + (f", {len(stale)} removed" if stale else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
