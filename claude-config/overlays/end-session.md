---
# e4 — forged by Omar Araby & contributors
description: "[e4] Wrap up: update progress, tasks, sessions/, and write a session summary"
argument-hint: [optional note about this session]
allowed-tools: Bash(python3:*), Read, Edit
model: sonnet
---
<!-- region:draft -->
`e4_session.py` has already written the session file with every mechanical fact (time, branch,
files changed, commits, uncommitted yes/no). Its output — the file path, then the in-progress tasks:

```!
python3 .claude/hooks/e4.py session draft --note - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```
<!-- /region:draft -->
<!-- region:task-cmd -->
python3 .claude/hooks/e4.py task
<!-- /region:task-cmd -->
