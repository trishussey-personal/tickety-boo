---
type: regex
pattern: '```(?:bash|sh)\n#!(?:(?!```)[\s\S])*(?:grep -[a-zA-Z]*[rR][^\n]* /(?:\s|$|")|find /(?![^\n]*-maxdepth))'
match: not_contains
---
