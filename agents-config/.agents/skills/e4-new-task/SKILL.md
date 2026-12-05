---
name: e4-new-task
description: "[e4] Create a new tracked task file in .ai-memory/tasks/ with a collision-free timestamp ID; active-tasks.md regenerates from it. Use when the user asks to add, create or track a task."
---

# e4-new-task — Create a tracked task

User input: <!-- adapter:args -->the task title the user gave with this request, optionally followed by ` -- ` and extra detail<!-- /adapter:args -->

<!-- adapter:create -->
Create the task with the script — never by hand. `e4_task.py` builds the collision-free
`TASK-<YYYYMMDD-HHMMSS>-<slug>` ID (timestamps, never sequential, so parallel branches can't
collide), writes the task template with `status: todo`, and regenerates `active-tasks.md`
(a generated view — never edit it). Run, passing the whole user input as one quoted argument
(the script keeps only the part before ` -- ` as the title):
```
python3 "<scripts dir>/e4_task.py" new "<user input>"
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
Its output is the new task path.
<!-- /adapter:create -->

Your job:
- If the output starts with `e4: error`, show it to the user and stop.
- If the user input contains ` -- ` followed by extra detail, turn that detail into a Goal line
  and `- [ ]` Acceptance Criteria in the new file — one read, one edit. Nothing else.
- Otherwise do nothing to the file.

Then reply with one line: the task path.
