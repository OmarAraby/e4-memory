---
# e4 — forged by Omar Araby & contributors
description: "[e4] Pull the latest base branch (main/master/develop) into this branch; `hook on` does it on every switch"
argument-hint: [base-branch] [rebase|autostash] | status | set <branch> [merge|rebase] | hook on|off
allowed-tools: Bash(python3:*), Bash(git status:*), Bash(git diff:*), Read
model: haiku
---
<!-- region:args -->
$ARGUMENTS
<!-- /region:args -->
<!-- region:sync -->
`e4_sync_base.py` has already run (fetch, then merge/rebase, or the action asked for):

```!
python3 .claude/hooks/e4.py sync-base words --project . -- - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```
<!-- /region:sync -->
