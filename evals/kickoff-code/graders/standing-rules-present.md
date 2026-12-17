---
type: llm
focus: { source: file, path: CLAUDE.md }
---

PASS if the file's Preferences & conventions section contains ALL of these rules: never write to the project root; run commands yourself instead of handing them back; never read, print or echo .env; check an unfamiliar package exists and is the intended one before installing; spawn a fresh QA reviewer (tickety-boo:qa-reviewer) after a development pass with a limit of three rounds; append a dated line to Lab notes after a mistake; keep AGENTS.md matching.
FAIL if any one of them is missing.
