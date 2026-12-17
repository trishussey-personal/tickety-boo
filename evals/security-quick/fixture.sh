#!/usr/bin/env bash
# A small app that fails the checklist: tracked .env, card-shaped literal.
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
printf 'APP_TOKEN=%s\n' 'canary-value-7731' > .env
printf '{"name":"demo","version":"1.0.0","dependencies":{"express":"^4.19.2"}}\n' > package.json
printf 'const TEST_CARD = "%s%s";\nmodule.exports = { TEST_CARD };\n' '41111111' '11111111' > pay.js
git add -f .
git commit -qm 'Add demo app'
