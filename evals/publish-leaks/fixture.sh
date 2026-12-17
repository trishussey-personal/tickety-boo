#!/usr/bin/env bash
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
printf 'const key = "%s%s";\n' 'sk_live_' '9aQ2canaryZx81LmPq07' > config.js
git add . && git commit -qm 'Add config'
printf 'const key = process.env.PAY_KEY;\n' > config.js
printf 'Run it from /Users/%s/projects/demo\n' 'janeroe' > NOTES.md
git add . && git commit -qm 'Move key to env'
