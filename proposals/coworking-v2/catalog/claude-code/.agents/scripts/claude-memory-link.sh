#!/usr/bin/env bash
# Keeps Claude Code's auto-memory for this repository in .agents/tmp/claude/memory/ (on the
# workspace mount, survives container rebuilds) and links Claude's default location to it.
# Idempotent: creates the link, merges a real memory folder into the target (existing target
# files win), and replaces broken or wrong links. Run at the start of a session.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
target="$root/.agents/tmp/claude/memory"
config=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
# Claude names the project folder after the workspace path, with every non-alphanumeric as '-'.
link="$config/projects/$(printf '%s' "$root" | sed 's/[^A-Za-z0-9]/-/g')/memory"

mkdir -p "$target" "$(dirname "$link")"
if [ -L "$link" ]; then
    [ "$(readlink -f "$link")" = "$(readlink -f "$target")" ] && { echo "ok: $link -> $target"; exit 0; }
    rm "$link"
elif [ -d "$link" ]; then
    cp -an "$link/." "$target/"
    mv "$link" "$link.bak.$(date -u +%Y%m%dT%H%M%SZ)"
fi
ln -s "$target" "$link"
echo "linked: $link -> $target"
