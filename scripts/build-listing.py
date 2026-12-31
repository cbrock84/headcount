#!/usr/bin/env python3
"""Emit upload-ready packages for the public ChatGPT and Codex plugin directory.

`build-port.py` writes the manifests that let this repository be added as a marketplace. The public
directory wants something else: one package per plugin, uploaded through OpenAI's developer portal,
with a `plugin.json` at its root whose listing fields sit under `extensions.com.openai`, an icon,
and the skills. Same skills, third manifest shape.

The listing text — display name, subtitle, description, starter prompts — is not derivable from the
tree, so it lives in `listings/chatgpt.toml`, one table per listed department. Everything else in
the package comes from the department's Claude manifest and its `skills/` directory, so a skill
fixed once is fixed in the next package without anyone remembering to copy it.

Output goes to `dist/chatgpt/`, which is gitignored for the reason `build-vertical.py` gives: a
committed package is a hand-editable copy.

Usage:
    build-listing.py --check        validate every listing against the portal's limits; write nothing
    build-listing.py executive      emit dist/chatgpt/headcount-executive-<version>.zip
    build-listing.py --all          emit every listed department
    build-listing.py --combined     emit dist/chatgpt/headcount-<version>.zip: every department's
                                    skills and the hosted connector in one package (D51)
"""
import argparse
import glob
import json
import os
import re
import struct
import sys
import tomllib
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "listings", "chatgpt.toml")

# The portal's limits as reported at submission time, in characters. OpenAI does not publish them
# in one place, so treat a failure here as a prompt to check the portal rather than as settled.
LIMITS = {"display_name": 30, "short_description": 30, "long_description": 4000}
MAX_PROMPTS, MAX_PROMPT = 3, 128
MIN_ICON, MAX_ICON_BYTES = 48, 5 * 1024 * 1024
REQUIRED = ("version", "display_name", "short_description", "long_description", "default_prompts",
            "release_notes")
COUNT = re.compile(r"includes (\w+) reusable skills")
NUMBERS = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty twenty-one twenty-two twenty-three twenty-four "
    "twenty-five".split())}
# A fixed timestamp, so the same tree always produces the same bytes and a package can be compared
# with the one that was uploaded.
EPOCH = (2026, 1, 1, 0, 0, 0)


def load():
    with open(CONFIG, "rb") as handle:
        config = tomllib.load(handle)
    return config.get("shared", {}), config.get("listing", {})


def load_combined():
    with open(CONFIG, "rb") as handle:
        return tomllib.load(handle).get("combined")


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def problems(department, listing, shared):
    found = []
    claude = os.path.join(ROOT, "plugins", department, ".claude-plugin", "plugin.json")
    if not os.path.exists(claude):
        return [f"{department}: no such department"]
    for key in REQUIRED:
        if not listing.get(key):
            found.append(f"{department}: missing {key}")
    # One version per release, in both places. The first two listings went out at 1.0.1 while the
    # department manifests said 1.0.0, and that gap is how nobody could tell what was published.
    released = json.load(open(claude, encoding="utf-8")).get("version")
    if listing.get("version") and listing["version"] != released:
        found.append(f"{department}: listing is version {listing['version']}, the department "
                     f"manifest is {released}")
    for key, limit in LIMITS.items():
        length = len(listing.get(key, ""))
        if length > limit:
            found.append(f"{department}: {key} is {length} characters, limit {limit}")
    # The number in a description is the first thing in a listing to go stale: a skill is added,
    # the package ships it, and the text still says seven.
    stated = COUNT.search(listing.get("long_description", ""))
    actual = len(glob.glob(os.path.join(ROOT, "plugins", department, "skills", "*", "SKILL.md")))
    if stated and NUMBERS.get(stated.group(1).lower()) != actual:
        found.append(f"{department}: description says {stated.group(1)} skills, the department "
                     f"has {actual}")
    prompts = listing.get("default_prompts", [])
    if len(prompts) > MAX_PROMPTS:
        found.append(f"{department}: {len(prompts)} starter prompts, limit {MAX_PROMPTS}")
    for prompt in prompts:
        if len(prompt) > MAX_PROMPT:
            found.append(f"{department}: a starter prompt is {len(prompt)} characters, "
                         f"limit {MAX_PROMPT}")
    icon = os.path.join(ROOT, "listings", shared.get("icon", ""))
    if not os.path.isfile(icon):
        found.append(f"{department}: icon not found at listings/{shared.get('icon', '')}")
    else:
        size = png_size(icon)
        if size is None:
            found.append(f"{department}: icon is not a PNG")
        elif size[0] != size[1] or size[0] < MIN_ICON:
            found.append(f"{department}: icon is {size[0]}x{size[1]}, must be square and at "
                         f"least {MIN_ICON}")
        if os.path.getsize(icon) > MAX_ICON_BYTES:
            found.append(f"{department}: icon is larger than 5 MiB")
    return found


def manifest(department, listing, shared):
    """The root `plugin.json` of an upload package.

    Key order follows the packages that were accepted, so a regenerated manifest diffs cleanly
    against a submitted one.
    """
    claude = json.load(open(os.path.join(ROOT, "plugins", department, ".claude-plugin",
                                         "plugin.json"), encoding="utf-8"))
    return {
        "$schema": shared["schema"],
        "name": department,
        "version": listing["version"],
        "description": claude["description"],
        "author": claude["author"],
        "repository": claude.get("repository", ""),
        "license": "MIT",
        "homepage": shared["homepage"],
        "extensions": {
            "com.openai": {
                "interface": {
                    "displayName": listing["display_name"],
                    "shortDescription": listing["short_description"],
                    "longDescription": listing["long_description"],
                    "developerName": claude["author"]["name"],
                    "category": shared["category"],
                    "websiteURL": shared["website_url"],
                    "supportURL": shared["support_url"],
                    "privacyPolicyURL": shared["privacy_policy_url"],
                    "termsOfServiceURL": shared["terms_of_service_url"],
                    "logo": "./assets/icon.png",
                    "composerIcon": "./assets/icon.png",
                    "defaultPrompt": listing["default_prompts"],
                },
                "publication": {
                    "countries": shared.get("countries", []),
                    "release_notes": listing["release_notes"],
                },
            }
        },
    }


def package(department, listing, shared):
    out_dir = os.path.join(ROOT, "dist", "chatgpt")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"headcount-{department}-{listing['version']}.zip")
    entries = {
        f"{department}/plugin.json":
            (json.dumps(manifest(department, listing, shared), indent=2) + "\n").encode("utf-8"),
        f"{department}/LICENSE": open(os.path.join(ROOT, "LICENSE"), "rb").read(),
        f"{department}/assets/icon.png":
            open(os.path.join(ROOT, "listings", shared["icon"]), "rb").read(),
    }
    skills = os.path.join(ROOT, "plugins", department, "skills")
    for path in sorted(glob.glob(os.path.join(skills, "**", "*"), recursive=True)):
        if os.path.isfile(path) and "__pycache__" not in path:
            rel = os.path.relpath(path, skills).replace(os.sep, "/")
            entries[f"{department}/skills/{rel}"] = open(path, "rb").read()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(entries):
            archive.writestr(zipfile.ZipInfo(name, EPOCH), entries[name],
                             compress_type=zipfile.ZIP_DEFLATED)
    count = sum(1 for name in entries if name.endswith("/SKILL.md"))
    print(f"{department} {listing['version']}: {count} skills → "
          f"{os.path.relpath(out, ROOT)}")

# The combined plugin (D51). OpenAI's limits for a plugin with a connector, as published on Dec 31,
# 2026: exactly five positive and three negative test cases, at most twenty capabilities of at most
# 120 characters, a skill's `plugin:skill` identity at most 64 characters, a skill description at
# most 1,024 characters, and all four policy URLs.
CONNECTOR_URL = "https://mcp.chrisbrockllc.com/mcp"
POSITIVE, NEGATIVE = 5, 3
MAX_CAPABILITIES, MAX_CAPABILITY = 20, 120
MAX_IDENTITY, MAX_SKILL_DESCRIPTION = 64, 1024
COMBINED_REQUIRED = ("name", "version", "display_name", "short_description", "long_description",
                     "default_prompts", "capabilities", "release_notes", "commerce_description")
FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# build-handoff.py tells a department's skills that every other department installs separately, and
# lists the install steps in `references/departments.md`. In this package they are all present, so
# the block says to use them and the list is left out, as in the Claude directory plugins (D57).
HANDOFF = re.compile(r"(<!-- BEGIN GENERATED: handoff -->\n).*?"
                     r"(\n<!-- END GENERATED: handoff -->)", re.S)
HANDOFF_LIST = "references/departments.md"
SEPARATE = re.compile(r"installs separately|installs on its own|references/departments\.md"
                      r"|from the plugin directory|/plugin install ")


def departments():
    return sorted(os.path.basename(os.path.dirname(os.path.dirname(path))) for path in
                  glob.glob(os.path.join(ROOT, "plugins", "*", ".claude-plugin", "plugin.json")))


def version_key(version):
    return tuple(int(part) for part in version.split("."))


def front_field(text, field):
    match = FRONT.match(text)
    if not match:
        return None
    for line in match.group(1).splitlines():
        if line.startswith(field + ":"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def skill_dirs():
    """Every department's skill directories, as (department, skill name, path)."""
    found = []
    for department in departments():
        for path in sorted(glob.glob(os.path.join(ROOT, "plugins", department, "skills", "*",
                                                  "SKILL.md"))):
            found.append((department, os.path.basename(os.path.dirname(path)),
                          os.path.dirname(path)))
    return found


def combined_skill_files(name):
    """Every skill file the combined package ships, as (path in the package, bytes)."""
    handoff = ("## Other departments\n\nA skill written as `department:skill` belongs to another "
               f"department. Every department is in this plugin, so use that skill, as `{name}:skill`.")
    found = []
    for _, skill, path in skill_dirs():
        for file in sorted(glob.glob(os.path.join(path, "**", "*"), recursive=True)):
            rel = os.path.relpath(file, path).replace(os.sep, "/")
            if not os.path.isfile(file) or "__pycache__" in file or rel == HANDOFF_LIST:
                continue
            with open(file, "rb") as handle:
                data = handle.read()
            if rel == "SKILL.md":
                data = HANDOFF.sub(lambda block: block[1] + handoff + block[2],
                                   data.decode("utf-8")).encode("utf-8")
            found.append((f"skills/{skill}/{rel}", data))
    return found


def connector_answer(tool, arguments):
    """What the connector returns for these arguments, run in-process from connector/src."""
    sys.path.insert(0, os.path.join(ROOT, "connector", "src"))
    import headcount_mcp
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": tool, "arguments": arguments}}
    reply = headcount_mcp.respond("POST", "/mcp", json.dumps(request))
    body = [part for part in reply if isinstance(part, (str, bytes))][-1]
    result = json.loads(body).get("result", {})
    if result.get("isError"):
        return None
    return result.get("structuredContent")


def tool_names():
    sys.path.insert(0, os.path.join(ROOT, "connector", "src"))
    import headcount_mcp
    reply = headcount_mcp.respond("POST", "/mcp", json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}))
    body = [part for part in reply if isinstance(part, (str, bytes))][-1]
    return {tool["name"] for tool in json.loads(body)["result"]["tools"]}


def combined_problems(combined, shared):
    found = []
    for key in COMBINED_REQUIRED:
        if not combined.get(key):
            found.append(f"combined: missing {key}")
    for key, limit in LIMITS.items():
        length = len(combined.get(key, ""))
        if length > limit:
            found.append(f"combined: {key} is {length} characters, limit {limit}")
    skills = skill_dirs()
    # The package carries every department at its current version, so its own version must not
    # fall behind the newest of them.
    newest = max((json.load(open(os.path.join(ROOT, "plugins", d, ".claude-plugin",
                                              "plugin.json"), encoding="utf-8"))["version"]
                  for d in departments()), key=version_key)
    if combined.get("version") and version_key(combined["version"]) < version_key(newest):
        found.append(f"combined: version {combined['version']} is behind the newest department "
                     f"version, {newest}")
    # The package records the department versions it carries. A department that moves changes
    # the package, so its new version must be recorded here, which is the signal to raise the
    # combined version too: one package version, one set of contents (D60).
    recorded = combined.get("departments", {})
    for department in departments():
        current = json.load(open(os.path.join(ROOT, "plugins", department, ".claude-plugin",
                                              "plugin.json"), encoding="utf-8"))["version"]
        if recorded.get(department) != current:
            found.append(f"combined: {department} is {current}, [combined.departments] records "
                         f"{recorded.get(department)}; record it and raise the combined version")
    for department in sorted(set(recorded) - set(departments())):
        found.append(f"combined: [combined.departments] names {department}, which does not exist")
    stated = re.search(r"includes ([\w-]+(?: [\w-]+)*?) reusable skills",
                       combined.get("long_description", ""))
    if stated:
        words = stated.group(1).replace("-", " ").split()
        units = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten "
                 "eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
                 .split())}
        tens = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
                "eighty": 80, "ninety": 90}
        total = 0
        for word in words:
            if word == "hundred":
                total *= 100
            elif word in tens:
                total += tens[word]
            elif word in units:
                total += units[word]
        if total != len(skills):
            found.append(f"combined: description says {stated.group(1)} skills, the departments "
                         f"have {len(skills)}")
    prompts = combined.get("default_prompts", [])
    if len(prompts) > MAX_PROMPTS:
        found.append(f"combined: {len(prompts)} starter prompts, limit {MAX_PROMPTS}")
    for prompt in prompts:
        if len(prompt) > MAX_PROMPT:
            found.append(f"combined: a starter prompt is {len(prompt)} characters, limit "
                         f"{MAX_PROMPT}")
        if "@" in prompt:
            found.append("combined: a starter prompt contains an @mention")
    capabilities = combined.get("capabilities", [])
    if len(capabilities) > MAX_CAPABILITIES:
        found.append(f"combined: {len(capabilities)} capabilities, limit {MAX_CAPABILITIES}")
    for capability in capabilities:
        if len(capability) > MAX_CAPABILITY:
            found.append(f"combined: a capability is {len(capability)} characters, limit "
                         f"{MAX_CAPABILITY}")
    for key in ("website_url", "support_url", "privacy_policy_url", "terms_of_service_url"):
        if not shared.get(key, "").startswith("https://"):
            found.append(f"combined: shared {key} must be an HTTPS address")
    # Skills from sixteen departments share one namespace in the package.
    seen = {}
    for department, name, path in skills:
        text = open(os.path.join(path, "SKILL.md"), encoding="utf-8").read()
        declared = front_field(text, "name")
        if declared != name:
            found.append(f"combined: {department}/{name} declares name {declared!r}")
        if name in seen:
            found.append(f"combined: skill {name} is in both {seen[name]} and {department}")
        seen[name] = department
        if len(f"{combined.get('name', '')}:{name}") > MAX_IDENTITY:
            found.append(f"combined: {combined.get('name')}:{name} is longer than {MAX_IDENTITY}")
        description = front_field(text, "description") or ""
        if len(description) > MAX_SKILL_DESCRIPTION:
            found.append(f"combined: {department}/{name} description is {len(description)} "
                         f"characters, limit {MAX_SKILL_DESCRIPTION}")
    separate = [path for path, data in combined_skill_files(combined.get("name", ""))
                if path.endswith(".md") and SEPARATE.search(data.decode("utf-8"))]
    if separate:
        found.append(f"combined: {len(separate)} files tell the reader to install a department on "
                     f"its own, the first is {separate[0]}")
    positive, negative = combined.get("positive", []), combined.get("negative", [])
    if len(positive) != POSITIVE:
        found.append(f"combined: {len(positive)} positive test cases, OpenAI wants {POSITIVE}")
    if len(negative) != NEGATIVE:
        found.append(f"combined: {len(negative)} negative test cases, OpenAI wants {NEGATIVE}")
    # Each positive case states the connector's answer, so check the connector still gives it.
    tools = tool_names()
    for case in positive:
        tool = case.get("tool")
        if tool not in tools:
            found.append(f"combined: test case {case.get('description')!r} names unknown tool "
                         f"{tool!r}")
            continue
        answer = connector_answer(tool, case.get("arguments", {}))
        if answer is None:
            found.append(f"combined: test case {case.get('description')!r}: the connector "
                         f"returned an error")
            continue
        for key, wanted in case.get("expect", {}).items():
            got = (answer.get("matches") or [{}])[0].get("department") \
                if key == "first_department" else answer.get(key)
            if got != wanted:
                found.append(f"combined: test case {case.get('description')!r} expects {key} = "
                             f"{wanted}, the connector returns {got}")
    for case in positive + negative:
        for key in ("description", "prompt", "expected_behavior"):
            if not case.get(key):
                found.append(f"combined: a test case is missing {key}")
    return found


def combined_manifest(combined, shared):
    executive = json.load(open(os.path.join(ROOT, "plugins", "executive", ".claude-plugin",
                                            "plugin.json"), encoding="utf-8"))
    review = {
        "test_cases": {
            "positive": [{"description": c["description"], "prompt": c["prompt"],
                          "tools_triggered": c["tool"],
                          "expected_behavior": c["expected_behavior"]}
                         for c in combined["positive"]],
            "negative": [{"description": c["description"], "prompt": c["prompt"],
                          "expected_behavior": c["expected_behavior"]}
                         for c in combined["negative"]],
        },
        "commerce": False,
        "commerce_description": combined["commerce_description"],
    }
    if combined.get("demo_recording_url"):
        review["demo_recording_url"] = combined["demo_recording_url"]
    return {
        "$schema": shared["schema"],
        "name": combined["name"],
        "version": combined["version"],
        "description": "Sixteen business departments of reusable skills, with hosted calculators "
                       "for runway, unit economics, test sizing, estimates, quota capacity and "
                       "staffing.",
        "author": executive["author"],
        "repository": executive.get("repository", ""),
        "license": "MIT",
        "homepage": shared["homepage"],
        "extensions": {
            "com.openai": {
                "interface": {
                    "displayName": combined["display_name"],
                    "shortDescription": combined["short_description"],
                    "longDescription": combined["long_description"],
                    "developerName": executive["author"]["name"],
                    "category": shared["category"],
                    "capabilities": combined["capabilities"],
                    "websiteURL": shared["website_url"],
                    "supportURL": shared["support_url"],
                    "privacyPolicyURL": shared["privacy_policy_url"],
                    "termsOfServiceURL": shared["terms_of_service_url"],
                    "logo": "./assets/icon.png",
                    "composerIcon": "./assets/icon.png",
                    "defaultPrompt": combined["default_prompts"],
                },
                "review": review,
                "publication": {
                    "countries": shared.get("countries", []),
                    "release_notes": combined_release_notes(combined),
                },
            }
        },
    }


def combined_release_notes(combined):
    """The release notes, with `{departments}` filled from the recorded department versions."""
    by_version = {}
    for department, version in sorted(combined.get("departments", {}).items()):
        by_version.setdefault(version, []).append(department)
    parts = [f"{', '.join(names)} {version}" for version, names in
             sorted(by_version.items(), key=lambda item: version_key(item[0]))]
    return combined["release_notes"].format(departments="; ".join(parts))


def combined_mcp():
    # No sign-in: every tool is a calculator over numbers the user gives, so `auth.type` is "none".
    # The key is required in every uploaded ZIP.
    return {
        "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
        "mcpServers": {
            "headcount": {
                "type": "streamable-http",
                "url": CONNECTOR_URL,
                "extensions": {"com.openai": {"auth": {"type": "none"}}},
            }
        },
    }


def combined_package(combined, shared):
    out_dir = os.path.join(ROOT, "dist", "chatgpt")
    os.makedirs(out_dir, exist_ok=True)
    name = combined["name"]
    out = os.path.join(out_dir, f"{name}-{combined['version']}.zip")
    entries = {
        f"{name}/plugin.json":
            (json.dumps(combined_manifest(combined, shared), indent=2) + "\n").encode("utf-8"),
        f"{name}/mcp.json": (json.dumps(combined_mcp(), indent=2) + "\n").encode("utf-8"),
        f"{name}/LICENSE": open(os.path.join(ROOT, "LICENSE"), "rb").read(),
        f"{name}/assets/icon.png": open(os.path.join(ROOT, "listings", shared["icon"]), "rb").read(),
    }
    for path, data in combined_skill_files(name):
        entries[f"{name}/{path}"] = data
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in sorted(entries):
            archive.writestr(zipfile.ZipInfo(entry, EPOCH), entries[entry],
                             compress_type=zipfile.ZIP_DEFLATED)
    count = sum(1 for entry in entries if entry.endswith("/SKILL.md"))
    print(f"{name} {combined['version']}: {count} skills and the connector → "
          f"{os.path.relpath(out, ROOT)} ({os.path.getsize(out) // 1024} KiB)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("department", nargs="?", help="listed department to package")
    parser.add_argument("--all", action="store_true", help="every listed department")
    parser.add_argument("--check", action="store_true", help="validate listings; write nothing")
    parser.add_argument("--combined", action="store_true",
                        help="the combined plugin with the connector")
    args = parser.parse_args()

    shared, listings = load()
    combined = load_combined()
    if args.check:
        found = [p for d in sorted(listings) for p in problems(d, listings[d], shared)]
        if combined:
            found += combined_problems(combined, shared)
        for problem in found:
            print(f"  {problem}")
        print(f"chatgpt listings: {len(listings)} checked"
              f"{' plus the combined plugin' if combined else ''}, {len(found)} problems")
        return 1 if found else 0

    if args.combined:
        if not combined:
            sys.exit("build-listing: no [combined] table in listings/chatgpt.toml")
        found = combined_problems(combined, shared)
        if found:
            sys.exit("build-listing: " + "; ".join(found))
        combined_package(combined, shared)
        return 0

    wanted = sorted(listings) if args.all else ([args.department] if args.department else [])
    if not wanted:
        sys.exit("build-listing: name a department, or pass --all or --check. Listed: "
                 + ", ".join(sorted(listings)))
    for department in wanted:
        if department not in listings:
            sys.exit(f"build-listing: {department} has no [listing.{department}] in "
                     f"listings/chatgpt.toml")
        found = problems(department, listings[department], shared)
        if found:
            sys.exit("build-listing: " + "; ".join(found))
        package(department, listings[department], shared)
    return 0


if __name__ == "__main__":
    sys.exit(main())
