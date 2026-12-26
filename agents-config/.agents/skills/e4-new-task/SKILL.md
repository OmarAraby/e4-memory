---
name: e4-new-task
description: "[e4] Create a new tracked task file in .e4-memory/tasks/ with a collision-free timestamp ID; active-tasks.md regenerates from it. Use when the user asks to add, create or track a task."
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

The script only creates an empty template; filling it in is your job:
1. If the output starts with `e4: error`, show it to the user and stop.
2. If the title is too vague to write a Goal, ask one clarifying question, then continue with the
   answer. Otherwise don't ask.
3. Read the new file and fill these sections from the user input, this conversation and the project
   memory you already have. Text after ` -- ` in the input is a requirement, so cover all of it:
   - **Goal**: what will be true when the task is done, and why it matters.
   - **Context**: the background someone needs to pick this up cold.
   - **Acceptance Criteria**: specific, checkable `- [ ]` items, replacing the `- [ ] ...` placeholder.
   - **Implementation Plan**: ordered steps.
   - **Files Likely Affected**: real paths. Look in the repo to confirm them; never guess a path.
   Leave a section empty rather than invent facts. Don't change the front-matter, Checkpoints or
   Notes / Log, and don't start implementing the task.
4. Print the task ID, title and path.
