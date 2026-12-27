#!/usr/bin/env bash
# Resolve a non-empty, verified commit range for the existing secret scanner.
set -euo pipefail

fail() { echo "Invalid secret-scan range: $1" >&2; exit 1; }
valid_sha() { [[ "$1" =~ ^[0-9a-f]{40}$ && "$1" != 0000000000000000000000000000000000000000 ]]; }

[[ "${EVENT_NAME:-}" == push || "${EVENT_NAME:-}" == pull_request ]] || fail "unsupported event"
valid_sha "${EVENT_BASE:-}" || fail "missing or invalid event base SHA"
valid_sha "${EVENT_HEAD:-}" || fail "missing or invalid event head SHA"
[[ "$EVENT_BASE" != "$EVENT_HEAD" ]] || fail "base and head are identical"
[[ "$(git cat-file -t "$EVENT_BASE" 2>/dev/null)" == commit ]] || fail "base commit unavailable"
[[ "$(git cat-file -t "$EVENT_HEAD" 2>/dev/null)" == commit ]] || fail "head commit unavailable"
[[ "$(git rev-parse --verify HEAD)" == "$EVENT_HEAD" ]] || fail "checkout is not the event head"

if [[ "$EVENT_NAME" == push ]]; then
  git merge-base --is-ancestor "$EVENT_BASE" "$EVENT_HEAD" || fail "push base is not an ancestor of head"
  base="$EVENT_BASE"
else
  # A pull request's base branch can advance independently; scan all commits
  # since its common ancestor with the reviewed head, not the merge-ref itself.
  base="$(git merge-base --all "$EVENT_BASE" "$EVENT_HEAD")" || fail "no common ancestor"
  valid_sha "$base" || fail "no unique common ancestor"
fi
[[ "$base" != "$EVENT_HEAD" ]] || fail "scan range contains no commits"
git merge-base --is-ancestor "$base" "$EVENT_HEAD" || fail "scan base is not an ancestor of head"
[[ "$(git rev-list --count "$base..$EVENT_HEAD")" -gt 0 ]] || fail "scan range contains no commits"
[[ -n "${GITHUB_OUTPUT:-}" ]] || fail "output path unavailable"
printf 'base=%s\nhead=%s\n' "$base" "$EVENT_HEAD" >> "$GITHUB_OUTPUT"
