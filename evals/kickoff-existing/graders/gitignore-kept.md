---
type: regex
pattern: 'node_modules/[\s\S]*\.env'
target: { source: file, path: .gitignore }
---
