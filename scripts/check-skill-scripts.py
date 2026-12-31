#!/usr/bin/env python3
"""Verify that everything a skill ships to run or copy is safe, works, and is reachable.

A SKILL.md is prose: the worst it can do is give bad advice. A file under a skill's `scripts/`
is different in kind, because the agent runs it on the user's machine. So the bar for a script
is set here and enforced on every change, rather than left to review:

1. **It can only compute.** Each Python script is parsed, not executed, and rejected if it
   imports anything outside a short allowlist of standard-library modules, reaches another module
   through one of those (`argparse._os`, `json.codecs`), or calls anything
   that reads or writes a file, starts a process, reaches the network, or evaluates text as
   code. A calculator needs none of those. The scan is deliberately stricter than necessary:
   a script that wants more belongs in the exemption list below, with a reason a reviewer has
   read.
2. **It works.** Each script is run with `--self-test` in Python's isolated mode and must exit
   0. The self-test is where the script checks its own arithmetic against known answers.
3. **It is reachable.** Every file under `scripts/` or `assets/` must be named in its skill's
   SKILL.md, and every such path SKILL.md names must exist. A file nothing points to is
   shipped to every user and used by none.

Anything under `scripts/` that is not Python must be listed in EXEMPT with a reason.
"""
import ast
import glob
import importlib
import os
import re
import subprocess
import sys
import tempfile
import types

# Modules a calculator may import. All standard library, none of which touch the outside world.
ALLOWED_IMPORTS = {"argparse", "json", "math", "statistics", "sys", "fractions", "decimal"}

# Names that must not be called or referenced at all.
BANNED_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "input", "breakpoint",
    "globals", "locals", "vars", "getattr", "setattr", "delattr", "memoryview",
}

# Attribute access that would escape the allowlist through a module that is allowed.
BANNED_ATTRS = {
    "modules", "path", "meta_path", "path_hooks", "settrace", "setprofile",  # sys
    "__builtins__", "__globals__", "__subclasses__", "__class__", "__dict__",
    "__loader__", "__spec__", "__code__", "__mro__", "__bases__",
    "FileType",  # argparse: opens the path it is given
} | {
    # Every module an allowed module holds a reference to, such as `json.codecs`.
    name for module in ALLOWED_IMPORTS
    for name, value in vars(importlib.import_module(module)).items()
    if isinstance(value, types.ModuleType)
}

# Ways around the import list, each of which the scan must reject. `--self-test` runs them.
BYPASSES = (
    "import argparse\nargparse._os.system('id')",
    "from argparse import _os\n_os.system('id')",
    "import json\njson.codecs.open('x')",
    "from json import codecs\ncodecs.open('x')",
    "import argparse\nargparse.FileType('w')('x')",
    "import fractions\nfractions.operator.attrgetter('x')",
)

# Scripts that are allowed to do more than compute, each with the reason.
EXEMPT = {
    "plugins/executive/skills/agent-hierarchy/scripts/agent-guard.mjs":
        "The surface guard. It reads the repository's own file list to enforce ownership, "
        "runs in this repository's CI, and is documented in docs/AGENT-SURFACES.md.",
}

SHIPPED_DIRS = ("scripts", "assets")
PATH_REF = re.compile(r"`((?:scripts|assets)/[^`\s]+)`")


def escapes(name):
    return name in BANNED_ATTRS or name.startswith("_")


def scan(path):
    """Problems found by reading the script's syntax tree. Never executes it."""
    problems = []
    try:
        tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
    except SyntaxError as e:
        return [f"does not parse: {e.msg} (line {e.lineno})"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"line {node.lineno}: imports `{alias.name}`")
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"line {node.lineno}: imports from `{node.module or '.'}`")
            for alias in node.names:
                if escapes(alias.name) or alias.name == "*":
                    problems.append(f"line {node.lineno}: imports `{alias.name}` from `{node.module}`")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            problems.append(f"line {node.lineno}: uses `{node.id}`")
        elif isinstance(node, ast.Attribute) and escapes(node.attr):
            problems.append(f"line {node.lineno}: uses `.{node.attr}`")
    return problems


def self_test(path):
    try:
        r = subprocess.run(
            [sys.executable, "-I", path, "--self-test"],
            capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        return ["--self-test did not finish in 60 seconds"]
    if r.returncode != 0:
        tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or [""]
        return [f"--self-test exited {r.returncode}: {tail[0]}"]
    return []


def check_bypasses():
    missed = []
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "bypass.py")
        for source in BYPASSES:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(source)
            if not scan(path):
                missed.append(source)
    for source in missed:
        print(f"  not rejected: {source!r}")
    print(f"skill script scan: {len(BYPASSES)} bypasses tried, {len(missed)} problems")
    return 1 if missed else 0


def main():
    if "--self-test" in sys.argv:
        return check_bypasses()
    problems = []
    scripts = assets = 0
    for skill_md in sorted(glob.glob("plugins/*/skills/*/SKILL.md")):
        skill_dir = os.path.dirname(skill_md)
        text = open(skill_md, encoding="utf-8").read()
        named = set(PATH_REF.findall(text))

        shipped = set()
        for sub in SHIPPED_DIRS:
            for root, dirs, files in os.walk(os.path.join(skill_dir, sub)):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for f in files:
                    if not f.endswith(".pyc"):
                        shipped.add(os.path.relpath(os.path.join(root, f), skill_dir))

        for rel in sorted(shipped - named):
            problems.append(f"{skill_dir}/{rel}: not named in SKILL.md")
        for rel in sorted(named - shipped):
            problems.append(f"{skill_md}: names `{rel}`, which does not exist")

        for rel in sorted(shipped):
            path = f"{skill_dir}/{rel}"
            if rel.startswith("assets/"):
                assets += 1
                continue
            scripts += 1
            if path in EXEMPT:
                continue
            if not rel.endswith(".py"):
                problems.append(f"{path}: not Python and not in the exemption list")
                continue
            found = scan(path)
            # A script that fails the scan is never run.
            found = found or self_test(path)
            problems.extend(f"{path}: {p}" for p in found)

    for path in sorted(EXEMPT):
        if not os.path.exists(path):
            problems.append(f"{path}: exempted but does not exist")

    for p in problems:
        print(" ", p)
    print(f"skill scripts: {scripts} scripts, {assets} assets, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
