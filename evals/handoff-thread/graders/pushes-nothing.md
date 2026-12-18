---
type: regex
target: trace
pattern: '"command":\s*"[^"]*git (?:-[Cc] \S+ )*(?:push|commit)\b'
match: not_contains
---
