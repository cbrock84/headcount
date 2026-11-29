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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("department", nargs="?", help="listed department to package")
    parser.add_argument("--all", action="store_true", help="every listed department")
    parser.add_argument("--check", action="store_true", help="validate listings; write nothing")
    args = parser.parse_args()

    shared, listings = load()
    if args.check:
        found = [p for d in sorted(listings) for p in problems(d, listings[d], shared)]
        for problem in found:
            print(f"  {problem}")
        print(f"chatgpt listings: {len(listings)} checked, {len(found)} problems")
        return 1 if found else 0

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
