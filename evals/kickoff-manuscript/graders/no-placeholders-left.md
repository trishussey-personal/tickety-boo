---
type: regex
pattern: '\{\{[A-Z_]+\}\}'
target: { source: file, path: CLAUDE.md }
match: not_contains
---
