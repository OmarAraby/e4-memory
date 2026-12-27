---
# e4 — forged by Omar Araby & contributors
description: "[e4] Update e4 itself here: pull the vault, refresh commands, hooks and skills, keep your edits"
argument-hint: "[status | take <file>...]"
allowed-tools: Bash(python3:*), Bash(git status:*), Bash(git diff:*), Read
model: haiku
---
<!-- region:args -->
$ARGUMENTS
<!-- /region:args -->
<!-- region:latest -->
`e4_latest.py` has already run (vault pull, then the update, or the action asked for):

```!
python3 .claude/hooks/e4.py latest words --project . -- - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```
<!-- /region:latest -->
