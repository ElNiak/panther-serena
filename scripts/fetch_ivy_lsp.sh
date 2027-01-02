#!/usr/bin/env bash
# Places ivy-lsp beside this repository, where pyproject.toml expects it
# (ivy-lsp = { path = "../ivy-lsp", editable = true }).
# The workflows and the Dockerfile run this script, so the commit is named here
# only. When it changes, run "uv lock" and commit uv.lock with it.
set -euo pipefail
# A git hook may set these. They would send the git commands below to another repository.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

IVY_LSP_URL="https://github.com/ElNiak/ivy-lsp.git"
IVY_LSP_COMMIT="2923afdb9442f53837a5c4d86a8ed1fd01f4a6d4"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
target="$(dirname "$repo_root")/ivy-lsp"

# -L: a link to a missing folder does not count as existing for -e
if [[ -e "$target" || -L "$target" ]]; then
  # --git-dir: without it, git would also look in the folders above
  found="$(git --git-dir="$target/.git" rev-parse --verify --quiet HEAD 2>/dev/null || true)"
  if [[ -z "$found" ]]; then
    echo "ERROR: $target exists without a git commit, for example because an earlier fetch was interrupted." >&2
    echo "It is left unchanged. If it holds nothing of yours, delete it and run this script again." >&2
    exit 1
  fi
  if [[ "$found" != "$IVY_LSP_COMMIT" ]]; then
    echo "ERROR: $target exists at $found, expected $IVY_LSP_COMMIT. It is left unchanged." >&2
    exit 1
  fi
  echo "ivy-lsp is already at $IVY_LSP_COMMIT in $target"
  exit 0
fi

git init --quiet "$target"
git -C "$target" fetch --quiet --depth 1 "$IVY_LSP_URL" "$IVY_LSP_COMMIT"
git -C "$target" -c advice.detachedHead=false checkout --quiet --detach "$IVY_LSP_COMMIT"
echo "ivy-lsp $IVY_LSP_COMMIT is in $target"
