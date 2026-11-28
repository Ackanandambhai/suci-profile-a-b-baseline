#!/usr/bin/env bash
# Clones UERANSIM and Open5GS into repositories/ at the commits recorded in
# environment/repositories.json (the revisions inspected for this study).
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-$PROJECT_ROOT/.venv/bin/python}"
mkdir -p "$PROJECT_ROOT/repositories"
"$PY" -c "import json;[print(k,v['url'],v['commit']) for k,v in json.load(open('$PROJECT_ROOT/environment/repositories.json')).items()]" |
while read -r name url commit; do
  dir="$PROJECT_ROOT/repositories/$name"
  [ -d "$dir/.git" ] || git clone --quiet "$url" "$dir"
  git -C "$dir" fetch --quiet origin "$commit" 2>/dev/null || git -C "$dir" fetch --quiet origin
  git -C "$dir" -c advice.detachedHead=false checkout --quiet "$commit"
  echo "$name at $(git -C "$dir" rev-parse --short HEAD)"
done
