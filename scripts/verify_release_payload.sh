#!/usr/bin/env bash
# Exercise the packaged source in a disposable install with synthetic activity.
# Requires uv, git and rsync. Never launch Observe.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
source_dir="$work/checkout"
install="$work/installed"
mkdir -p "$source_dir" "$install"
git ls-files -z | rsync -a --from0 --files-from=- ./ "$source_dir/"
for name in config.json config.json.last-good .config.json.lock .config-pending.tmp .env .env.local .git; do
  printf 'synthetic-private-marker' > "$source_dir/$name"
done
mkdir -p "$source_dir/logs" "$source_dir/data"
touch "$source_dir/logs/local.log" "$source_dir/data/private.db"
GITHUB_SHA=$(git rev-parse HEAD) bash "$source_dir/scripts/build_macos_release.sh" --payload-only
tar -xzf "$source_dir/dist/.openworkgraph-payload.tar.gz" -C "$install"
cd "$install"
for name in config.json config.json.last-good .config.json.lock .config-pending.tmp .env .env.local .git logs data tests evals addons scripts; do
  if [[ -e "$name" || -L "$name" ]]; then
    echo "Unexpected payload entry: $name" >&2
    exit 1
  fi
done
test -f start.py && test -f config.example.json || exit 1
# Copy only test drivers. Both the HTTP server and MCP child resolve their
# code from the extracted installation, with no checkout on PYTHONPATH.
mkdir tests
for name in ai_context_mcp_v092 local_mcp_proposal_stdio ai_native_mcp_knowledge_acceptance; do
  cp "$source_dir/tests/test_$name.py" tests/
done
unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
export PYTHONNOUSERSITE=1
uv sync --frozen --extra dev --extra gateway
.venv/bin/python -m pytest -q tests/test_local_mcp_proposal_stdio.py tests/test_ai_native_mcp_knowledge_acceptance.py
