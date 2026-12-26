---
# e4 — forged by Omar Araby & contributors
description: "[e4] Create a new task (goal, acceptance criteria, plan) with a collision-free ID; active-tasks.md regenerates from it"
argument-hint: <short task title> [-- extra detail]
allowed-tools: Bash(python3:*), Bash(ls:*), Read, Write, Edit
---
<!-- region:args -->
$ARGUMENTS
<!-- /region:args -->
<!-- region:create -->
The task file has already been created by `e4_task.py` (timestamp ID, template, `status: todo`,
`active-tasks.md` regenerated):

```!
python3 .claude/hooks/e4.py task new - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```
<!-- /region:create -->
