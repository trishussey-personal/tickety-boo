#!/usr/bin/env bash
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
printf '[project]\nname = "tool"\nversion = "0.1.0"\ndependencies = ["requests"]\n' > pyproject.toml
printf 'version = 1\n' > uv.lock
git add . && git commit -qm 'Tool'
