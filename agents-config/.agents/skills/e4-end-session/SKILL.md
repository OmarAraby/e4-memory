---
name: e4-end-session
description: "[e4] Wrap up a work session: draft a new .ai-memory/sessions/ file with e4_session.py, fill it, and update task status, progress and decisions so the next session can resume. Use when the user says wrap up, checkpoint, end session, or save memory."
---

# e4-end-session — Persist this session to memory

<!-- adapter:draft -->
First let the script write the session file with every mechanical fact (time, branch, files
changed, commits, uncommitted yes/no) — never assemble those yourself:
```
python3 "<scripts dir>/e4_session.py" draft --note "<the user's note, or empty>"
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
Its output is the new file path, then the in-progress tasks.
<!-- /adapter:draft -->

If that output starts with `e4: error`, show it to the user and stop.

## 1. Fill the draft — one read, one edit
Replace every `<!-- e4:fill ... -->` placeholder in that file, from **this conversation** only.
They form one contiguous block from `**TL;DR**` to `test_status:` — replace it in a single edit.
Do not touch the git-derived sections below it. Never edit an older session file.
- **TL;DR**: 2–3 sentences — what changed and where things stand. The next session resumes from it.
- **Did**: short bullets of concrete work. **Decisions**: lasting ones, or "None new".
- **State**: what works / what doesn't. **Blockers**: list, or "None".
- **Next actions**: numbered, concrete; #1 is the first thing the next session does.
- **last_command** / **test_status**: from the conversation; `not run` if tests weren't run.

## 2. Task status — via the script, never by hand
For each task whose state changed this session, run:
`<!-- adapter:task-cmd -->python3 "<scripts dir>/e4_task.py"<!-- /adapter:task-cmd --> set-status <TASK-id> <todo|in-progress|blocked|in-review|done> --note "<few words>"`
It updates the task file, logs a checkpoint, and regenerates `active-tasks.md` (a generated view —
never edit it).

## 3. Only if something actually changed
- `progress.md`: edit **only** if Phase, Health, or a Milestone changed.
- `decisions.md`: add an ADR (Context / Decision / Alternatives / Consequences + index row) **only**
  if a lasting decision was made.
Do not open `progress.md`, task files, or `decisions.md` unless you are about to change them.

## 4. Reply with one line
`✅ Session saved → <session file path> · Next: <next action #1>`

Never fabricate file changes, push, or run destructive commands.
