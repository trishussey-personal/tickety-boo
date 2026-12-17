#!/usr/bin/env bash
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
cat > CLAUDE.md <<'C'
# Widget shop

The storefront lives in web/ and the importer in tools/import.py.
Use British spelling in customer copy.
Run make check before every commit.
The v1 pricing API returns cents, not dollars; we lost a day to that.
C
git add . && git commit -qm 'Add notes'
