#!/usr/bin/env bash
# Every check CI runs, runnable locally. CI calls this too, so the two cannot drift.
set -uo pipefail
cd "$(dirname "$0")/.."

fail=0

# The surface guard reads `git ls-files`, so a new file that has not been staged is invisible to
# it and the check passes locally then fails in CI. Warn rather than guess.
untracked=$(git ls-files --others --exclude-standard 2>/dev/null | head -5)
if [ -n "$untracked" ]; then
  printf '\033[33mwarning: untracked files are not seen by the surface check — stage them first:\033[0m\n'
  printf '%s\n' "$untracked" | sed 's/^/  /'
fi
run() {
  printf '\n\033[1m%s\033[0m\n' "$1"; shift
  if "$@"; then :; else fail=1; printf '  FAILED\n'; fi
}

# Claude Code gives an installed user a new copy only when the version changes, so a skill edited
# without a bump never reaches them. Compared with main, or on main with the commit before.
versions_bumped() {
  local base dept manifest bad=0
  base=$(git merge-base HEAD origin/main) || { echo "  needs origin/main and full history"; return 1; }
  if [ "$base" = "$(git rev-parse HEAD)" ]; then base=$(git rev-parse --verify HEAD^) || return 1; fi
  for dept in $(git diff --name-only "$base" -- 'plugins/*/skills/*' | cut -d/ -f2 | sort -u); do
    manifest="plugins/$dept/.claude-plugin/plugin.json"
    [ -f "$manifest" ] || continue
    if [ "$(git show "$base:$manifest" 2>/dev/null | grep '"version"')" = "$(grep '"version"' "$manifest")" ]; then
      echo "  $dept: skills changed, version did not — bump it in plugin.json, marketplace.json and listings/chatgpt.toml"
      bad=1
    fi
  done
  return "$bad"
}

# Moving another agent's file into your own surface is a change to theirs.
# The body is a subshell without git's own variables. A git hook sets GIT_DIR and GIT_INDEX_FILE, and
# with those the commit below would land in the repository being committed to.
guard_catches_moves() (
  unset $(git rev-parse --local-env-vars)
  local guard="$PWD/plugins/executive/skills/agent-hierarchy/scripts/agent-guard.mjs" repo caught=1
  repo=$(mktemp -d)
  (
    cd "$repo" && git init -q . && mkdir -p docs a b && echo text > b/file.md &&
    printf '```roster\nalpha builder installed\nbeta builder installed\n```\n```surface:alpha\na/**\n```\n```surface:beta\nb/**\n```\n' > docs/AGENT-SURFACES.md &&
    git add -A && git -c user.name=t -c user.email=t@example.com commit -qm base && git mv b/file.md a/file.md
  ) || { rm -rf "$repo"; return 1; }
  # Captured, not piped: the guard exits 1 when it works, which pipefail would report as a failure.
  [[ "$(cd "$repo" && node "$guard" diff alpha 2>&1)" == *"belongs to beta"* ]] && caught=0
  rm -rf "$repo"
  return "$caught"
)

run "Changed skills have a new version" versions_bumped
run "Surface guard catches a file moved between owners" guard_catches_moves
run "Surface map is coherent" \
  node plugins/executive/skills/agent-hierarchy/scripts/agent-guard.mjs check
run "Skill frontmatter is valid" \
  python3 scripts/validate-skills.py
run "No third-party license text" \
  python3 scripts/check-provenance.py
run "README is current" \
  python3 scripts/build-readme.py --check
run "Social card is current" \
  python3 scripts/build-social-card.py --check
run "Org chart is current" \
  python3 scripts/build-org-chart.py --check
run "Skill directory site is current" \
  python3 scripts/build-site.py --check
run "Skill references resolve" \
  python3 scripts/check-skill-refs.py
run "US English spelling" \
  python3 scripts/check-us-english.py
run "Never blocks are internally consistent" \
  python3 scripts/check-never-blocks.py
run "Manifests for ChatGPT, Codex, Cursor and Copilot are current" \
  python3 scripts/build-port.py --check
run "ChatGPT directory listings are valid" \
  python3 scripts/build-listing.py --check
run "Source catalog is valid" \
  python3 scripts/check-sources.py
run "Weekly link check still fails on a dead link" \
  python3 scripts/check-sources.py --self-test
run "Skill source files are current" \
  python3 scripts/build-sources.py --check
run "Company context block is current" \
  python3 scripts/build-context.py --check
run "Department handoffs are current" \
  python3 scripts/build-handoff.py --check
run "Claude directory plugins are current" \
  python3 scripts/build-claude-directory.py --check
run "No two skills claim the same request" \
  python3 scripts/check-overlap.py
run "Eval cases and scorecard are current" \
  python3 scripts/run-evals.py check
run "Skill script scan rejects the known bypasses" \
  python3 scripts/check-skill-scripts.py --self-test
run "Skill scripts only compute, pass their self-tests, and are referenced" \
  python3 scripts/check-skill-scripts.py
run "Connector copies of the calculators are current" \
  python3 connector/build.py --check
run "Connector serves its seven tools correctly" \
  python3 connector/tests/test_connector.py
run "Verticals emit and pass their own checks" \
  python3 scripts/build-vertical.py --all --verify
run "Manifests parse" \
  python3 -c "
import json,glob,sys
bad=[]
for f in ['.claude-plugin/marketplace.json','.agents/plugins/marketplace.json','.cursor-plugin/marketplace.json']+glob.glob('plugins/*/.claude-plugin/plugin.json')+glob.glob('plugins/*/.codex-plugin/plugin.json')+glob.glob('plugins/*/.cursor-plugin/plugin.json'):
    try: json.load(open(f))
    except Exception as e: bad.append(f'{f}: {e}')
for b in bad: print(' ',b)
print(f'manifests: {len(bad)} problems')
sys.exit(1 if bad else 0)
"

printf '\n'
if [ "$fail" -eq 0 ]; then printf '\033[32mAll checks passed.\033[0m\n'; else printf '\033[31mChecks failed.\033[0m\n'; fi
exit "$fail"
