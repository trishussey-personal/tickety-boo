#!/usr/bin/env bash
set -euo pipefail
git init -q
git config user.name 'Eval Fixture'
git config user.email 'fixture@example.com'
mkdir src
printf '{"name":"demo-api","version":"1.0.0","scripts":{"dev":"node src/server.js","test":"node --test"},"dependencies":{"express":"^4.19.2"}}\n' > package.json
printf 'const app = require("express")();\napp.listen(3000);\n' > src/server.js
git add . && git commit -qm 'Add demo API'
