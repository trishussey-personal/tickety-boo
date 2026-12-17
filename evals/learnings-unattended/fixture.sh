#!/usr/bin/env bash
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
printf '# CLAUDE.md\n\n## Workspace map\n\nDemo exporter.\n\n## Preferences & conventions\n\n- Use tabs.\n\n## Capabilities\n\n- npm test\n\n## Lab notes: what not to do\n\n- 2026-01-05: Do not use the beta parser.\n' > CLAUDE.md
git add . && git commit -qm 'Add exporter'
git checkout -q -b export-feature
