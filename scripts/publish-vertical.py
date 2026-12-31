#!/usr/bin/env python3
"""Push each emitted vertical to its own repository.

`build-vertical.py` writes a vertical to `dist/`, which is gitignored, and `--verify` proves the
output is sound. Neither puts it anywhere a person can install from. This script does: for every
vertical whose config says `publish = true` under `[repo]`, it emits the vertical, runs the emitted
repository's own checks, replaces the contents of the vertical's repository with the result, and
pushes one commit that names the core commit it came from.

    publish-vertical.py --all                  publish every vertical marked for publishing
    publish-vertical.py industrial             publish one
    publish-vertical.py --all --dry-run        do everything except push
    publish-vertical.py --all --tag v1.2.0     also tag each repository, as a release does

Publishing is opt-in per vertical. A vertical with no `publish = true` is skipped by `--all` and
refused by name, so a pack that is sold, or not ready, cannot reach a public repository because
someone added its directory.

Authentication is a token in the `PACKS_PUBLISH_TOKEN` environment variable, sent as a request
header and never written into a URL, a remote, or the log. `--remote-base` points the push at
another location and is how this script is tested against local repositories.

Generation stays one-way (D8). The target repository's tree is replaced, not merged: a file
edited there by hand is overwritten by the next publish, which the emitted README says at the top.
"""
import argparse
import base64
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERTICALS = os.path.join(ROOT, "verticals")
TOKEN_ENV = "PACKS_PUBLISH_TOKEN"
AUTHOR = ["-c", "user.name=headcount-publish",
          "-c", "user.email=headcount-publish@users.noreply.github.com"]


def run(command, cwd=None, check=True):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        tail = (result.stderr or result.stdout).strip().splitlines()[-3:]
        # Never the arguments: `git_auth` puts the token in them.
        raise RuntimeError(f"{os.path.basename(command[0])} failed: " + " | ".join(tail))
    return result


def configs():
    found = {}
    for slug in sorted(os.listdir(VERTICALS)):
        path = os.path.join(VERTICALS, slug, "vertical.toml")
        if os.path.isfile(path):
            with open(path, "rb") as handle:
                found[slug] = tomllib.load(handle)
    return found


def git_auth(remote):
    """Arguments that authenticate one git command against GitHub, or nothing for a local remote."""
    token = os.environ.get(TOKEN_ENV, "")
    if not remote.startswith("https://") or not token:
        return []
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return ["-c", f"http.extraheader=AUTHORIZATION: basic {basic}"]


def publish(slug, config, source, tag, dry_run, remote_base):
    name = config["vertical"].get("name", f"headcount-{slug}")
    remote = (f"{remote_base.rstrip('/')}/{name}.git" if remote_base
              else config["repo"]["url"].rstrip("/") + ".git")
    auth = git_auth(remote)

    # Emit and check first, so nothing is cloned or pushed for a vertical that does not pass.
    for step in (["--verify"], []):
        result = run([sys.executable, os.path.join(ROOT, "scripts", "build-vertical.py"), slug] + step,
                     cwd=ROOT, check=False)
        if result.returncode != 0:
            print((result.stdout + result.stderr).strip())
            raise RuntimeError(f"{name}: emit failed, nothing published")
    emitted = os.path.join(ROOT, "dist", name)

    work = tempfile.mkdtemp(prefix=f"publish-{slug}-")
    try:
        clone = os.path.join(work, "repo")
        run(["git"] + auth + ["clone", "-q", remote, clone])
        # An empty repository has no branch yet. Name it, so the first publish creates `main`.
        # A repository whose default branch is unset still has `main` on the remote: build on it.
        if run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=clone, check=False).returncode != 0:
            has_main = run(["git", "rev-parse", "--verify", "-q", "origin/main"], cwd=clone,
                           check=False).returncode == 0
            run(["git", "checkout", "-q", "-B", "main"] + (["origin/main"] if has_main else []),
                cwd=clone)
        for entry in os.listdir(clone):
            if entry != ".git":
                path = os.path.join(clone, entry)
                shutil.rmtree(path) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)
        shutil.copytree(emitted, clone, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(".git", "__pycache__"))
        run(["git", "add", "-A"], cwd=clone)
        changed = run(["git", "status", "--porcelain"], cwd=clone).stdout.strip().splitlines()
        if changed:
            message = f"Emit from {source}" + (f" ({tag})" if tag else "")
            run(["git"] + AUTHOR + ["commit", "-q", "-m", message], cwd=clone)
        if tag:
            if run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"], cwd=clone,
                   check=False).returncode == 0:
                raise RuntimeError(f"{name}: tag {tag} already exists there")
            run(["git"] + AUTHOR + ["tag", "-a", tag, "-m", f"{name} {tag}, emitted from {source}"],
                cwd=clone)
        if not changed and not tag:
            print(f"  {name}: already current, nothing to push")
            return
        summary = f"{len(changed)} file(s) changed" + (f", tagged {tag}" if tag else "")
        if dry_run:
            print(f"  {name}: dry run, would push {summary}")
            return
        run(["git"] + auth + ["push", "-q", "origin", "HEAD:refs/heads/main"] + ([f"refs/tags/{tag}"] if tag else []),
            cwd=clone)
        print(f"  {name}: pushed, {summary}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("slug", nargs="?", help="vertical to publish")
    parser.add_argument("--all", action="store_true", help="every vertical marked publish = true")
    parser.add_argument("--tag", help="also tag each repository with this name")
    parser.add_argument("--dry-run", action="store_true", help="emit, clone and commit, but do not push")
    parser.add_argument("--remote-base", help="push to <base>/<name>.git instead of [repo] url")
    args = parser.parse_args()

    found = configs()
    marked = [slug for slug, config in found.items() if config.get("repo", {}).get("publish") is True]
    if args.all:
        slugs = marked
        for slug in sorted(set(found) - set(marked)):
            print(f"  {slug}: skipped, [repo] publish is not true")
    elif args.slug:
        if args.slug not in found:
            sys.exit(f"publish-vertical: no vertical named {args.slug}")
        if args.slug not in marked:
            sys.exit(f"publish-vertical: {args.slug} is not marked for publishing. "
                     f"Set publish = true under [repo] in verticals/{args.slug}/vertical.toml.")
        slugs = [args.slug]
    else:
        sys.exit("publish-vertical: name a vertical, or pass --all. Marked: " + ", ".join(marked))

    if not (args.dry_run or args.remote_base or os.environ.get(TOKEN_ENV)):
        sys.exit(f"publish-vertical: {TOKEN_ENV} is not set, so the push would be refused. "
                 "See docs/GETTING-STARTED.md, or pass --dry-run.")

    head = run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT).stdout.strip()
    source = f"cbrock84/headcount@{head}"
    failures = 0
    for slug in slugs:
        try:
            publish(slug, found[slug], source, args.tag, args.dry_run, args.remote_base)
        except RuntimeError as error:
            failures += 1
            print(f"  {error}")
    print(f"publish: {len(slugs)} vertical(s), {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
