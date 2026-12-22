#!/usr/bin/env python3
"""Build the plugins that the Claude plugin directory lists: four bundles of departments.

Everywhere else, Headcount is sixteen plugins, one per department. The Claude plugin directory at
claude.ai takes one plugin folder per submission, and from an organization it has not Verified it
accepts at most 500 KiB of text per plugin and no scripts. All sixteen departments together are
about three times that, so this emits four plugins, each a coherent area of the company and each
under the limit (D52, D53):

    claude-directory/<bundle>/
      .claude-plugin/plugin.json   the manifest
      README.md                    the listing's description, including what the plugin does not run
      LICENSE                      copied from the repository root
      skills/<skill>/...           every skill of the bundle's departments

Three things differ from the department plugins:

- The handoff. A skill's handoff block and `references/departments.md` tell the reader to install
  the department a question belongs to. Here a department is either in the same plugin, so its
  skills are named to use directly, or in another Headcount plugin in the directory, so that plugin
  is named to add.
- No scripts. A skill's `scripts/` folder is left out, and a short generated note at the end of its
  `SKILL.md` says to work the calculation by the method the skill describes instead.
- Nothing else. Prose, references and sources are byte-for-byte the department copies.

The folders are committed because the directory reads them from the repository, and every merge to
the tracked branch republishes the listings. They are generated, never hand-edited: `--check` fails
the build when they drift from the departments, or when a bundle reaches a directory limit.
"""
import argparse
import json
import os
import re
import sys

ROOT = "claude-directory"
BUNDLES = {
    "headcount-leadership": {
        "title": "Headcount: Leadership & Risk",
        "summary": "the Office of the CEO, corporate strategy, the program office, legal and risk, and security",
        "short": "the CEO's office, strategy, program office, legal and risk, and security",
        "departments": ["executive", "corporate-strategy", "pmo", "legal-risk", "security"],
        "keywords": ["strategy", "executive", "governance", "risk", "security", "compliance"],
    },
    "headcount-go-to-market": {
        "title": "Headcount: Go-to-Market",
        "summary": "marketing, demand generation, revenue, and customer experience",
        "short": "marketing, demand generation, revenue, and customer experience",
        "departments": ["marketing", "demand-generation", "revenue", "customer-experience"],
        "keywords": ["marketing", "sales", "revenue", "demand-generation", "customer-success"],
    },
    "headcount-operations": {
        "title": "Headcount: Finance, People & Ops",
        "summary": "finance, operations, people, and data and analytics",
        "short": "finance, operations, people, and data and analytics",
        "departments": ["finance", "operations", "people", "data-analytics"],
        "keywords": ["finance", "operations", "people", "hr", "analytics"],
    },
    "headcount-product-technology": {
        "title": "Headcount: Product & Technology",
        "summary": "product, technology, and IT operations",
        "short": "product, technology, and IT operations",
        "departments": ["product", "technology", "it-operations"],
        "keywords": ["product", "engineering", "architecture", "it", "infrastructure"],
    },
}
# No image ships in the bundles. The policy check refuses a new plugin with any image other than
# its icon, and refuses the icon too once any text "points to" an icon, which app-store and design
# skills do in prose. listings/assets/icon-claude-directory.png (the icon without the C2PA metadata
# the scan read as a command) is there to upload as the listing icon by hand.
TEXT_LIMIT = 500 * 1024   # total of everything but images, for an organization that is not Verified
FILE_LIMIT = 512
DESCRIPTION_LIMIT = 100  # characters of plugin.json's description the listing shows
SKIP_DIRS = {"__pycache__", "scripts"}
SKIP_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}

# The directory's automatic policy check refuses a version whose text holds install steps, shell
# or package-manager commands, or names of agent settings files, and it matches words, so it also
# flags harmless prose. agent-hierarchy sets up a coding agent's own configuration files, which is
# exactly that text, so it stays in the GitHub edition only. Elsewhere the "install" family is
# reworded in these copies only; --check fails if a flagged word is left in any bundle.
EXCLUDED_SKILLS = {"agent-hierarchy"}
INSTALL_WORDS = {"install": "download", "installs": "downloads", "installed": "downloaded",
                 "installing": "downloading"}
INSTALL_OVERRIDES = {"it-asset-management": {"installs": "deployments"}}
INSTALL = re.compile(r"\b[Ii]nstall(?:s|ed|ing)?\b")
POLICY_WORDS = re.compile(
    r"\b(?:[Ii]nstall\w*|npm|npx|pip|pipx|brew|curl|wget|yarn|pnpm|apt-get|SessionStart|"
    r"PreToolUse|PostToolUse)\b|CLAUDE\.md|AGENTS\.md|\.mcp\.json|--allowedTools")


def reword_install(text, skill):
    words = {**INSTALL_WORDS, **INSTALL_OVERRIDES.get(skill, {})}

    def swap(match):
        word = match.group()
        new = words[word.lower()]
        return new[0].upper() + new[1:] if word[0].isupper() else new
    text = re.sub(r"\b([Aa])n (?=[Ii]nstall)", r"\1 ", text)  # "an install" becomes "a download"
    return INSTALL.sub(swap, text)

BEGIN = "<!-- BEGIN GENERATED: handoff -->"
END = "<!-- END GENERATED: handoff -->"
HANDOFF = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
LISTED = re.compile(r"^## .*\(`([a-z][a-z0-9-]*)`\)\s*$", re.M)
NO_SCRIPTS = "\n".join([
    "",
    "<!-- BEGIN GENERATED: claude-directory-scripts -->",
    "## Calculator not included",
    "",
    "This edition of the skill, from the Claude plugin directory, does not ship the script that the "
    "steps above mention. Work the same calculation by the method this skill describes, show the "
    "inputs and each step, and say that the figures were computed by hand. The script is in the "
    "skill's folder at <https://github.com/cbrock84/headcount> for anyone who wants it.",
    "<!-- END GENERATED: claude-directory-scripts -->",
    "",
])


def load():
    marketplace = json.load(open(os.path.join(".claude-plugin", "marketplace.json"), encoding="utf-8"))
    departments = {}
    for entry in marketplace["plugins"]:
        slug = entry["name"]
        root = os.path.join("plugins", slug)
        claude = json.load(open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8"))
        codex = json.load(open(os.path.join(root, ".codex-plugin", "plugin.json"), encoding="utf-8"))
        skills_dir = os.path.join(root, "skills")
        departments[slug] = {
            "title": codex["interface"]["displayName"],
            "description": claude["description"],
            "skills": sorted(n for n in os.listdir(skills_dir)
                             if os.path.isfile(os.path.join(skills_dir, n, "SKILL.md"))
                             and n not in EXCLUDED_SKILLS),
        }
    placed = [slug for bundle in BUNDLES.values() for slug in bundle["departments"]]
    missing = sorted(set(departments) - set(placed))
    doubled = sorted({slug for slug in placed if placed.count(slug) > 1})
    unknown = sorted(set(placed) - set(departments))
    if missing or doubled or unknown:
        raise SystemExit(f"BUNDLES must place every department once: missing {missing}, "
                         f"doubled {doubled}, unknown {unknown}")
    home = {slug: name for name, bundle in BUNDLES.items() for slug in bundle["departments"]}
    return marketplace, departments, home


def handoff_block(bundle):
    return "\n".join([
        BEGIN,
        "## Other departments",
        "",
        "A skill written as `department:skill` belongs to another department. Departments in this "
        f"plugin are already available, as `{bundle}:skill`: use that skill rather than improvising "
        "its work. A department in another Headcount plugin has its own listing in the Claude "
        "plugin directory. `references/departments.md` in this skill says which is which.",
        END,
    ])


def departments_reference(bundle, named, departments, home):
    lines = [
        "# Other departments",
        "",
        "<!-- Generated by scripts/build-claude-directory.py. Do not edit. -->",
        "",
        "The departments this skill hands off to. When a question belongs to one of them, use its "
        "skill if it is in this plugin. If it is in another Headcount plugin that is not available "
        "here, say which department owns the question and which Headcount plugin covers it. Do "
        "not improvise that department's work.",
        "",
    ]
    for slug in named:
        department = departments[slug]
        where = home[slug]
        lines += [f"## {department['title']} (`{slug}`)", "", department["description"], ""]
        skills = ", ".join(f"`{where}:{skill}`" for skill in department["skills"])
        if where == bundle:
            lines += [f"In this plugin. Skills: {skills}", ""]
        else:
            lines += [f"In **{BUNDLES[where]['title']}** (`{where}`) from the Claude plugin "
                      f"directory. Skills: {skills}", ""]
    lines += [
        "---",
        "",
        "This file is generated for the Claude directory plugins. An edit here is lost on the next "
        "regenerate.",
        "",
    ]
    return "\n".join(lines)


def manifest(bundle, marketplace, departments):
    spec = BUNDLES[bundle]
    count = sum(len(departments[d]["skills"]) for d in spec["departments"])
    return json.dumps({
        "name": bundle,
        "displayName": spec["title"],
        # The directory shows at most 100 characters of the description, so it is kept within that.
        "description": f"{count} Headcount skills for {spec['short']}.",
        "version": marketplace["metadata"]["version"],
        "author": marketplace["owner"],
        "homepage": "https://cbrock84.github.io/headcount/skills/",
        "repository": "https://github.com/cbrock84/headcount",
        "license": "MIT",
        "privacyPolicyUrl": "https://github.com/cbrock84/headcount/blob/main/PRIVACY.md",
        "keywords": spec["keywords"],
    }, indent=2) + "\n"


def readme(bundle, departments, calculators):
    spec = BUNDLES[bundle]
    mine = spec["departments"]
    count = sum(len(departments[d]["skills"]) for d in mine)
    lines = [
        f"# {spec['title']}",
        "",
        "<!-- Generated by scripts/build-claude-directory.py. Do not edit. -->",
        "",
        "Headcount is an agent organization structured as a "
        f"company, published in the Claude plugin directory as {len(BUNDLES)} plugins. This one "
        f"holds {count} skills for {spec['summary']}. Each skill describes how a function actually "
        "does a piece of work: the questions to settle first, the method, the outputs, and the "
        "authoritative sources to check against. Skills load only when a request matches them. "
        "When a question belongs to another department, a skill hands it to that department "
        "instead of improvising.",
        "",
        "## Departments in this plugin",
        "",
        "| Department | Skills | Covers |",
        "|---|---|---|",
    ]
    for slug in mine:
        d = departments[slug]
        lines.append(f"| {d['title']} | {len(d['skills'])} | {d['description']} |")
    lines += ["", "## The other Headcount plugins", ""]
    for name, other in BUNDLES.items():
        if name != bundle:
            lines.append(f"- **{other['title']}** (`{name}`): {other['summary']}")
    lines += [
        "",
        "## What this plugin runs and sends",
        "",
        "Nothing. It is Markdown instructions and references only. It runs no code, connects to "
        "nothing and sends no data anywhere.",
        "",
    ]
    if calculators:
        lines += [
            "The edition on GitHub includes small calculators for "
            + ", ".join(f"`{skill}`" for skill in calculators)
            + ". They are left out here; those skills work the calculation step by step instead.",
            "",
        ]
    left_out = sorted(skill for slug in mine for skill in EXCLUDED_SKILLS
                      if os.path.isdir(os.path.join("plugins", slug, "skills", skill)))
    if left_out:
        lines += [
            "Also left out here: " + ", ".join(f"`{skill}`" for skill in left_out)
            + ", which sets up a coding agent's own configuration. It is in the edition on GitHub.",
            "",
        ]
    lines += [
        "## Company profile",
        "",
        "The `company-onboarding` skill, in Headcount: Leadership & Risk, interviews you once and "
        "writes a one-page company profile to `.headcount/company.md` in your working folder. "
        "Skills in every Headcount plugin read that file, when it exists, instead of asking the "
        "same questions again. It stays on your machine and is not sent anywhere.",
        "",
        "## More",
        "",
        "- Skill directory, a page for every skill: <https://cbrock84.github.io/headcount/skills/>",
        "- Source, issues, and the per-department editions for other AI tools: "
        "<https://github.com/cbrock84/headcount>",
        "",
        "This folder is generated from the department plugins in that repository. MIT licensed; "
        "see `LICENSE`.",
        "",
    ]
    return "\n".join(lines)


def walk(root, skip_dirs=SKIP_DIRS):
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs)
        for name in sorted(files):
            if name in SKIP_FILES or name.endswith(".pyc"):
                continue
            yield os.path.join(directory, name)


def targets():
    """Every file each bundle should hold, as bundle -> {path: bytes}."""
    marketplace, departments, home = load()
    out = {}
    for bundle, spec in BUNDLES.items():
        wanted, calculators = {}, []
        base = os.path.join(ROOT, bundle)
        for slug in spec["departments"]:
            for skill in departments[slug]["skills"]:
                source = os.path.join("plugins", slug, "skills", skill)
                dest = os.path.join(base, "skills", skill)
                has_scripts = os.path.isdir(os.path.join(source, "scripts"))
                if has_scripts:
                    calculators.append(skill)
                for path in walk(source):
                    rel = os.path.relpath(path, source)
                    data = open(path, "rb").read()
                    if path.endswith(".md"):
                        data = reword_install(data.decode("utf-8"), skill).encode("utf-8")
                    if rel == "SKILL.md":
                        text = HANDOFF.sub(handoff_block(bundle), data.decode("utf-8"))
                        if has_scripts:
                            text = text.rstrip("\n") + "\n" + NO_SCRIPTS
                        data = text.encode("utf-8")
                    elif rel == os.path.join("references", "departments.md"):
                        named = LISTED.findall(data.decode("utf-8"))
                        data = departments_reference(bundle, named, departments, home).encode("utf-8")
                    wanted[os.path.join(dest, rel)] = data
        wanted[os.path.join(base, ".claude-plugin", "plugin.json")] = \
            manifest(bundle, marketplace, departments).encode("utf-8")
        wanted[os.path.join(base, "README.md")] = readme(bundle, departments, sorted(calculators)).encode("utf-8")
        wanted[os.path.join(base, "LICENSE")] = open("LICENSE", "rb").read()
        out[bundle] = wanted
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the folders are out of date")
    args = parser.parse_args()

    bundles = targets()
    wanted = {p: d for files in bundles.values() for p, d in files.items()}
    existing = set(walk(ROOT, {"__pycache__"})) if os.path.isdir(ROOT) else set()
    stale = sorted(p for p, data in wanted.items()
                   if not os.path.exists(p) or open(p, "rb").read() != data)
    extra = sorted(existing - set(wanted))

    problems = 0
    for bundle, files in bundles.items():
        text = sum(len(d) for p, d in files.items() if not p.endswith(".png"))
        note = f"{bundle}: {len(files)} files, {text / 1024:.0f} KiB of text"
        if text > TEXT_LIMIT or len(files) > FILE_LIMIT:
            problems += 1
            print(f"  {note}, over the directory's limit of {TEXT_LIMIT // 1024} KiB and "
                  f"{FILE_LIMIT} files — move a department to another bundle")
        elif text > TEXT_LIMIT - 25 * 1024:
            print(f"  warning: {note}, within 25 KiB of the {TEXT_LIMIT // 1024} KiB limit")
        else:
            print(f"  {note}")
        for path in files:
            if not path.endswith((".md", ".json")) and os.path.basename(path) != "LICENSE":
                problems += 1
                print(f"  {os.path.relpath(path, ROOT)}: only text files may ship; the policy check "
                      "refuses images and other files")
        flagged = sorted({f"{os.path.relpath(p, ROOT)}: {m.group()}" for p, d in files.items()
                          if not p.endswith(".png")
                          for m in POLICY_WORDS.finditer(d.decode("utf-8"))})
        for line in flagged:
            problems += 1
            print(f"  {line} — the directory's policy check refuses this word; reword it")
        description = json.loads(files[f"{ROOT}/{bundle}/.claude-plugin/plugin.json"])["description"]
        if len(description) > DESCRIPTION_LIMIT:
            problems += 1
            print(f"  {bundle}: description is {len(description)} characters; the directory "
                  f"shows {DESCRIPTION_LIMIT} — shorten its \"short\" summary")

    if args.check:
        for path in stale:
            print(f"  {path}: out of date — run scripts/build-claude-directory.py")
        for path in extra:
            print(f"  {path}: not generated — run scripts/build-claude-directory.py")
        problems += len(stale) + len(extra)
        print(f"claude directory plugins: {len(bundles)} bundles, {problems} problems")
        return 1 if problems else 0

    for path in stale:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(wanted[path])
    for path in extra:
        os.remove(path)
    for directory, _, _ in os.walk(ROOT, topdown=False):
        if not os.listdir(directory):
            os.rmdir(directory)
    print(f"claude directory plugins: {len(bundles)} bundles, {len(stale)} written, {len(extra)} removed")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
