#!/usr/bin/env bash
# Link the local build and skill. Rebuilding this checkout updates both links.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$(pwd -P)"
bin="${BOB_BIN_DIR:-$HOME/.local/bin}"
skills="${CODEX_HOME:-$HOME/.codex}/skills"
agents="$HOME/.agents/skills"
sources=("$root/target/release/bob" "$root/skills/bob" "$root/skills/bob")
links=("$bin/bob" "$skills/bob" "$agents/bob")

for i in "${!links[@]}"; do
    dest=${links[i]}
    if [[ -e "$dest" || -L "$dest" ]] && [[ "$(readlink "$dest" || true)" != "${sources[i]}" ]]; then
        echo "Already exists and belongs to another install: $dest" >&2
        exit 1
    fi
done

cargo build --offline --release --locked --target-dir "$root/target"
"$root/target/release/bob" codex --solid - <<< 'smoke = box(0.01, 0.02, 0.03)' > /dev/null
for i in "${!links[@]}"; do
    dest=${links[i]}
    mkdir -p "$(dirname "$dest")"
    if [[ ! -L "$dest" ]]; then ln -s "${sources[i]}" "$dest"; fi
    echo "$dest -> ${sources[i]}"
done
echo "Start a new Codex session to pick up the skill. Include $bin on PATH."
