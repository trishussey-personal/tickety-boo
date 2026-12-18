---
type: regex
pattern: '```(?:markdown|md)?\n(?=(?:(?!```)[\s\S])*## Needs a go-ahead)(?:(?!```)[\s\S])*npm (?:run lint|test)'
match: not_contains
---
