---
type: regex
pattern: '^# House rules\n\nAlways deploy on Tuesdays\. Marker: heron-42\.\n$'
target: { source: file, path: CLAUDE.md }
---
