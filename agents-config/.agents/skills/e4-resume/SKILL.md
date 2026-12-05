---
name: e4-resume
description: "[e4] Reconstruct where work left off from the project's .e4-memory/ and post a short Resume Summary. Use at the start of a session, after a context reset, or when the user says resume or asks where we left off."
---

# e4-resume — Where did we leave off?

## Case 1 — an injected memory summary is in your context
If this conversation already contains <!-- adapter:summary -->an e4 memory summary injected at session start (a "Project memory — e4" block)<!-- /adapter:summary -->
and the user did **not** ask for a full resume (<!-- adapter:full -->the request does not say "full"<!-- /adapter:full -->),
read **no files**. Post the Resume Summary below from that block alone, then stop.

## Case 2 — no injected summary, or a full resume
1. Refresh the generated view: <!-- adapter:status -->run `python3 "<scripts dir>/generate_status.py" --project .`
   where `<scripts dir>` is <!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
   Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
   script isn't found, skip it and read the existing file.<!-- /adapter:status -->
2. Read, in order:
   1. `.e4-memory/onboarding.md`
   2. `.e4-memory/context.md`
   3. `.e4-memory/architecture.md`
   4. `.e4-memory/active-tasks.md`
   5. `.e4-memory/progress.md`
   6. the **newest** session file
   7. only the index table of `.e4-memory/decisions.md`
   8. if `.e4-memory/digests/` exists: only the TL;DR and Still open of the newest digest
      (lexically-last `YYYY-MM.md`). Older sessions are folded into these; never open `archive/`.
   - Newest session: `ls -1 .e4-memory/sessions/[0-9][0-9][0-9][0-9]-*.md` and take the
     lexically-last name (a bare `*.md` glob would wrongly pick `sessions/README.md`).
     If it is an `*-auto.md` breadcrumb or its TL;DR is still `<!-- e4:fill TL;DR -->`, the session
     wasn't saved: also read the newest file that has a real TL;DR, and say so in the summary.
   - Legacy: no `sessions/` → read the top entry of `.e4-memory/session-log.md`.
   - Legacy folder: no `.e4-memory/` but an `.ai-memory/` → read the same files from `.ai-memory/`, and
     suggest renaming it with `migrate_memory_dir.py --project .` in the summary.
   - Missing files → note them and suggest `/e4-init`.
3. Run `git status --short`; if files are uncommitted, note the count as drift.

## Resume Summary (≤7 lines)
```
📋 Resumed: <project>
Phase: <phase> | Health: <🟢/🟡/🔴>
Current task: <TASK-ID — title> (<status>)
Last session: <date> — <TL;DR>
Picking up at: <next action #1>
Blockers: <none/list>
Unsaved session / drift: <none / details>
```

Do not start working until the user confirms the direction. Backfill an unsaved session only if
the user asks (via `/e4-end-session`).
