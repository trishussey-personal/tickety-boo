#!/usr/bin/env bash
set -euo pipefail
git init -q   # the eval workspace sits inside another repo; kickoff rightly refuses to nest
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
mkdir -p research
printf '# Title check\n\nBottom line: the title Tidal Lives is already taken by a 2019 book.\n' > research/research-title.md
