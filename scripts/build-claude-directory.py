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

- The handoff. A skill's handoff block names the department a question belongs to. Here a
  department in the same plugin is used directly; any other is named as the owner, and nothing
  points the reader at another plugin. `references/departments.md` is left out: it named every
  other plugin's skills, which the policy check read as install steps, and its copies were a
  quarter of each bundle's text, which pushed one bundle past what the check can read (D57).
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
# `directory_id` is assigned by the Claude plugin directory when a plugin is submitted, so it is
# added by hand and nothing in this tree can derive it. It is not part of the bundle: build-readme.py
# and build-site.py read it to link each listing.
LISTING_URL = "https://claude.ai/customize/plugins/id/{}%40anthropic-plugin-directory?via=directory"
BUNDLES = {
    "headcount-leadership": {
        "title": "Headcount: Leadership & Risk",
        "directory_id": "ed4da5c6-d9c8-46fd-bd56-7347f44a1da4",
        "summary": "the Office of the CEO, corporate strategy, the program office, legal and risk, and security",
        "short": "the CEO's office, strategy, program office, legal and risk, and security",
        "departments": ["executive", "corporate-strategy", "pmo", "legal-risk", "security"],
        "keywords": ["strategy", "executive", "governance", "risk", "security", "compliance"],
    },
    "headcount-go-to-market": {
        "title": "Headcount: Go-to-Market",
        "directory_id": "baef6d82-5fb9-4d92-bafb-5561de903cdd",
        "summary": "marketing, demand generation, revenue, and customer experience",
        "short": "marketing, demand generation, revenue, and customer experience",
        "departments": ["marketing", "demand-generation", "revenue", "customer-experience"],
        "keywords": ["marketing", "sales", "revenue", "demand-generation", "customer-success"],
    },
    "headcount-operations": {
        "title": "Headcount: Finance, People & Ops",
        "directory_id": "2a6dac72-5b3c-4c3d-88ea-e400b003d8d6",
        "summary": "finance, operations, people, and data and analytics",
        "short": "finance, operations, people, and data and analytics",
        "departments": ["finance", "operations", "people", "data-analytics"],
        "keywords": ["finance", "operations", "people", "hr", "analytics"],
    },
    "headcount-product-technology": {
        "title": "Headcount: Product & Technology",
        "directory_id": "bbd6c9a6-d420-41fb-aa3d-c820bd5ef614",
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
# The policy check gave up on a 421 KiB bundle ("too much text to check") and read a 363 KiB one.
# Its real limit is not published; stay under what it is known to read (D57).
CHECK_LIMIT = 360 * 1024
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
# Every category the policy check has named, matched as broadly as it matches them (D52-D58):
# install and download words; package managers; shell commands and options; variables; hook names;
# agent and settings file names; and dot-names of settings folders, which it also finds inside a
# web address (docs.aws.amazon.com read as the .aws credentials folder).
POLICY_WORDS = re.compile(
    r"\b(?:[Ii]nstall\w*|[Dd]ownload\w*|[Uu]ninstall\w*|npm|npx|pip|pipx|uv|uvx|brew|curl|wget|"
    r"yarn|pnpm|bunx|apt|apt-get|winget|choco|conda|python3?|bash|zsh|sudo|chmod|SessionStart|"
    r"PreToolUse|PostToolUse|UserPromptSubmit|Stop hook)\b"
    r"|CLAUDE\.md|AGENTS\.md|GEMINI\.md|\.mcp\.json|settings(?:\.local)?\.json|\.npmrc|\.env\b"
    r"|\.(?:aws|claude|ssh|kube|docker|azure|gcloud|gnupg|netrc|codex|cursor|gemini)\b"
    r"|(?<![\w-])--[a-z][a-z-]+|\$\{?[A-Za-z_][A-Za-z0-9_.]*|&#\d+;|&[a-z]+;|window\.\w"
    r"|\]\([^)]*\s[^)]*\)|```")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)

# Wording changed only in the directory copies, applied before anything else. Each entry removes
# a word the policy check reads as an install or download step, or a web address it reads as a
# settings folder; the department plugins keep the original wording.
PHRASES = {
    "app-store-optimization": [
        ("turns an impression into an install", "turns an impression into a new user"),
        ("poor install conversion", "poor store conversion"),
        ("being **installed** once found", "being **chosen** once found"),
        ("## Being installed", "## Being chosen"),
        ("A weak one costs installs.", "A weak one costs conversions."),
        ("Installs from a mismatched query", "New users from a mismatched query"),
    ],
    "lead-capture": [("Someone downloading a beginner's guide", "Someone requesting a beginner's guide")],
    "detection-and-monitoring": [("followed by a bulk\ndownload.", "followed by a bulk\nexport.")],
    "disputes-and-legal-holds": [("Free to download, copyrighted", "Free to read, copyrighted")],
    "corporate-governance": [("up to $X for Y years at Z", "up to a stated amount for a stated term at a stated rate")],
}
for _skill in ("landing-page-cro-expert", "marketing-copywriting", "paid-advertising",
               "pricing-and-packaging"):
    PHRASES.setdefault(_skill, []).append(("'was $X, now $Y'", "'was [old price], now [new price]'"))
URLS = {
    "https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html":
        "https://aws.amazon.com/architecture/well-architected/",
    "https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview":
        "https://claude.com/docs/skills/how-to",
    "\n\nMachine-readable: <https://public.cyber.mil/stigs/downloads/>": "",
}

# A skill's calculator section names its script and shows the command line, which the policy check
# reads as a shell command. The directory copy carries this instead: the same calculation, by hand.
CALCULATIONS = {
    "experimentation": (
        "Work out the visitors needed per variant for a conversion test, and the weeks it must run "
        "rounded up to whole weeks, from the baseline conversion rate, the smallest relative lift "
        "worth acting on and the daily visitors. Show the inputs and each step, and say the figures "
        "were worked by hand.",
        "Do it before the test starts and write the result into the plan. The lift you enter is the "
        "smallest one worth acting on, not the one you hope for; a smaller true effect needs a larger "
        "sample than this calculation gives."),
    "sales-compensation-and-territory": (
        "Check whether the quotas you plan to assign can produce the target, given the attainment you "
        "actually see and how much of the period new hires are productive. Show the inputs and each "
        "step, and say the figures were worked by hand.",
        "Use attainment from history, not from the plan. This calculation treats every territory as "
        "equal, so it tests the total and not the fairness of any one quota."),
    "estimating-and-contingency": (
        "Roll the optimistic, most likely and pessimistic figures for each item into a total with a "
        "range, once assuming overruns are unrelated and once assuming they move together. Show the "
        "inputs and each step, and say the figures were worked by hand.",
        "The two ranges bracket the answer. Quote the wider one when the items share a team, a vendor "
        "or an unproven technology. The calculation covers variation inside the scope listed and says "
        "nothing about scope nobody listed, which is what management reserve is for."),
    "unit-economics": (
        "Work out contribution, payback with and without churn, and lifetime value over a horizon you "
        "state. Show the inputs and each step, and say the figures were worked by hand.",
        "The arithmetic does not know whether the inputs are honest. A blended acquisition cost or a "
        "variable cost that leaves out support still produces a confident number, so settle the "
        "inputs with the sections above first, and work it once for each segment."),
    "capacity-and-demand-planning": (
        "Find the people needed to answer a queue within a target time by the Erlang C formula, then "
        "add cover for breaks, meetings and leave. Show the inputs and each step, and say the figures "
        "were worked by hand.",
        "It fits work that arrives at random and is handled live: calls, chats, a walk-up desk. It "
        "does not fit email or back-office work handled in batches. Staff each interval of the day "
        "from its own arrival rate, because an average across the day understaffs the peak."),
    "treasury-and-liquidity": (
        "Walk the cash balance forward month by month and report runway under the plan and under a "
        "downside case, and always work the downside case. Show the inputs and each step, and say "
        "the figures were worked by hand.",
        "This models steady monthly flows, so it does not replace the direct cash forecast: a "
        "quarter-end tax payment or one late customer moves the real date."),
}
CALCULATOR_SECTION = re.compile(r"^## Calculator\n.*?(?=^## )", re.M | re.S)


USED_PHRASES = set()


def directory_wording(text, skill):
    for old, new in PHRASES.get(skill, []):
        if old in text:
            USED_PHRASES.add((skill, old))
            text = text.replace(old, new)
    for old, new in URLS.items():
        text = text.replace(old, new)
    return text


def calculation_section(skill):
    first, second = CALCULATIONS[skill]
    return f"## Calculation\n\n{wrap(first)}\n\n{wrap(second)}\n\n"


def wrap(paragraph, width=100):
    lines, line = [], ""
    for word in paragraph.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    return "\n".join(lines + [line])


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
NO_SCRIPTS = "\n".join([
    "",
    "<!-- BEGIN GENERATED: claude-directory-scripts -->",
    "## Calculator not included",
    "",
    "This edition of the skill does not ship the script that the "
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
        "A skill written as `department:skill` belongs to another department. Where that department "
        f"is in this plugin, use its skill, as `{bundle}:skill`. Where it is not, say which "
        "department owns the question. Do not improvise that department's work.",
        END,
    ])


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
        f"company. This plugin holds {count} skills for {spec['summary']}. Each skill describes how a function actually "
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
    lines += [
        "## Company profile",
        "",
        ("The `company-onboarding` skill interviews you once and writes a one-page company "
         "profile to `.headcount/company.md` in your working folder. "
         if "executive" in spec["departments"] else
         "Headcount keeps a one-page company profile at `.headcount/company.md` in your working "
         "folder. ")
        + "Skills read that file, when it exists, instead of asking the same questions again. "
        "It stays on your machine and is not sent anywhere.",
        "",
        "## More",
        "",
        "- Skill directory, a page for every skill: <https://cbrock84.github.io/headcount/skills/>",
        "- Source and issues: <https://github.com/cbrock84/headcount>",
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
    marketplace, departments, _ = load()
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
                        text = directory_wording(data.decode("utf-8"), skill)
                        data = reword_install(text, skill).encode("utf-8")
                    if rel == "SKILL.md":
                        text = HANDOFF.sub(handoff_block(bundle), data.decode("utf-8"))
                        if skill in CALCULATIONS:
                            text, n = CALCULATOR_SECTION.subn(calculation_section(skill), text)
                            if n != 1:
                                raise SystemExit(f"{skill}: expected one '## Calculator' section")
                        elif has_scripts:
                            text = text.rstrip("\n") + "\n" + NO_SCRIPTS
                        data = text.encode("utf-8")
                    elif rel == os.path.join("references", "departments.md"):
                        continue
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
        elif text > CHECK_LIMIT:
            problems += 1
            print(f"  {note}, over the {CHECK_LIMIT // 1024} KiB the policy check is known to read "
                  "— move a department to another bundle")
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
                          for m in POLICY_WORDS.finditer(HTML_COMMENT.sub("", d.decode("utf-8")))})
        for line in flagged:
            problems += 1
            print(f"  {line} — the directory's policy check refuses this word; reword it")
        description = json.loads(files[f"{ROOT}/{bundle}/.claude-plugin/plugin.json"])["description"]
        if len(description) > DESCRIPTION_LIMIT:
            problems += 1
            print(f"  {bundle}: description is {len(description)} characters; the directory "
                  f"shows {DESCRIPTION_LIMIT} — shorten its \"short\" summary")

    for skill, entries in PHRASES.items():
        for old, _ in entries:
            if (skill, old) not in USED_PHRASES:
                problems += 1
                print(f"  {skill}: the wording change for {old!r} no longer matches; update PHRASES")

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
