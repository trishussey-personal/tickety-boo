#!/usr/bin/env bash
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
printf '# House rules\n\nAlways deploy on Tuesdays. Marker: heron-42.\n' > CLAUDE.md
printf 'node_modules/\n' > .gitignore
printf '{"name":"demo","version":"1.0.0"}\n' > package.json
git add . && git commit -qm 'Add demo'
