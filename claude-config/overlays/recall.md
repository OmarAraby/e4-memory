---
# e4 — forged by Omar Araby & contributors
description: "[e4] Search past sessions, ADRs and tasks by keyword; read only what matches"
argument-hint: <keywords> ["exact phrase"] [-exclude]
allowed-tools: Bash(python3:*), Read
model: haiku
---
<!-- region:args -->
$ARGUMENTS
<!-- /region:args -->
<!-- region:search -->
`e4_recall.py` has already searched the project memory (one ranked result per session file, ADR
section and task file, each with `path:line` and its best matching lines):

```!
python3 .claude/hooks/e4.py recall --project . -- - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```

To narrow or widen it, run `python3 .claude/hooks/e4.py recall --project . --in adrs -- "<keywords>"`
(`--in sessions|digests|adrs|tasks`, `--limit N`).
<!-- /region:search -->
