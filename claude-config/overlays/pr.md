---
# e4 — forged by Omar Araby & contributors
description: "[e4] Write the PR description from commits + memory; `create` pushes and opens it"
argument-hint: [create] [optional note for the description]
allowed-tools: Bash(python3:*), Bash(git push:*), Bash(gh pr create:*), Bash(gh pr edit:*), Read, Write
model: sonnet
---
<!-- region:facts -->
`e4_pr.py` has already collected every fact (base, size, commits, files by kind, ADRs, tasks,
session TL;DRs, push and PR state):

```!
python3 .claude/hooks/e4.py pr facts --note - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```
<!-- /region:facts -->
