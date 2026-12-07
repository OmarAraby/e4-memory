---
# e4 — forged by Omar Araby & contributors
description: "[e4] Fold old session files into short monthly digests (archives the originals)"
argument-hint: [status] [YYYY-MM ...]
allowed-tools: Bash(python3:*), Read, Edit
model: sonnet
---
<!-- region:args -->
$ARGUMENTS
<!-- /region:args -->
<!-- region:draft -->
`e4_compact.py` has already run: `status` if that is all `$ARGUMENTS` asked for, otherwise
`draft` for the months named (or the oldest ready ones), with the sessions printed below:

```!
python3 .claude/hooks/e4.py compact words --project . -- - <<'E4_ARGS'
$ARGUMENTS
E4_ARGS
```
<!-- /region:draft -->
<!-- region:apply -->
```
python3 .claude/hooks/e4.py compact apply --project .
```
<!-- /region:apply -->
