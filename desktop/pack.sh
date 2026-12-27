#!/usr/bin/env bash
# Build the Claude Desktop extension: desktop/pack.sh [output-dir]  (needs Node.js)
set -euo pipefail

MCPB="@anthropic-ai/mcpb@2.1.2"
# The Python that uv picks inside the extension. Without a pin, a user whose newest
# Python has no wheel yet for a locked dependency would need a compiler to install.
PYTHON_VERSION="3.12"

cd "$(dirname "$0")/.."
mkdir -p "${1:-dist}"
out="$(cd "${1:-dist}" && pwd)"
version="$(node -p 'require("./manifest.json").version')"

# Pack a copy of the files git tracks, so untracked local files are never read.
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$stage"
echo "$PYTHON_VERSION" > "$stage/.python-version"

npx -y "$MCPB" validate "$stage/manifest.json"
npx -y "$MCPB" pack "$stage" "$out/mcp-garmin-connect-$version.mcpb"
