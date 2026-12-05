---
# e4 — forged by Omar Araby & contributors
description: "[e4] Scaffold .e4-memory/ and CLAUDE.md for this project"
argument-hint: [project name (optional)]
allowed-tools: Bash(python3:*), Bash(python:*), Bash(ls:*), Bash(test:*), Bash(cat:*), Bash(mkdir:*), Bash(cp:*), Read, Write, Edit
model: haiku
---
<!-- region:args -->
"$ARGUMENTS"
<!-- /region:args -->
<!-- region:detect-extra -->
, every hook file listed in step 7a under `./.claude/hooks/`, hooks in `./.claude/settings.json`, `CLAUDE.md` (and its `@AGENTS.md` import line)
<!-- /region:detect-extra -->
<!-- region:agent-steps -->
### 7a — Install the auto-load hooks (PER-PROJECT)
The hooks give this repo mechanical guarantees that don't depend on the model: **SessionStart**
auto-loads memory into context, **SessionEnd** leaves a breadcrumb + refreshes maintenance, **Stop**
nudges to run `/e4:end-session`. Install them **into this project only** — never globally
(a global hook would fire in every repo you open, including ones with no `.e4-memory/`).

Find the hook source (first match wins):
- `<e4 vault>/claude-config/.claude/`
- `./scripts/.claude/`

If a source is found:
1. Copy each of these into `./.claude/hooks/` **only if that file is missing** (never overwrite):
   `session_start.sh`, `session_end.sh`, `stop_reminder.sh`, `e4.py` (the launcher the `/e4:*`
   commands call), `context_nudge.py`, `read_guard.py`, `adr_nudge.py`.
2. Install the hooks config into `./.claude/settings.json`:
   - If `settings.json` does NOT exist, copy the source `settings.json`.
   - If it DOES exist, add each source hook entry whose script (e.g. `adr_nudge.py`) is not yet
     referenced under the same event — append it to that event's array, creating the event if
     needed. Never overwrite other keys (e.g. `permissions`) or change existing hook entries.
     Leave any `settings.local.json` untouched.
3. Tell the user (Windows): the hooks run via **Git Bash** (`bash`) and call **`python3`** — both must be on PATH.

If no hook source is found, tell the user where the hooks live and continue without failing.

### 7b — Install CLAUDE.md
Claude Code reads `AGENTS.md` on its own only when the project has **no** `CLAUDE.md`, so the
shared contract is pulled in with an `@AGENTS.md` import.

If `CLAUDE.md` does not exist at the project root, create it from the bundled template
`<e4 vault>/project-template/CLAUDE.md` — a thin file that imports `@AGENTS.md` and adds the Claude Code specifics.
If no template is found, write a `CLAUDE.md` whose first content line is `@AGENTS.md`.

Wherever this step writes the `@AGENTS.md` line, also add (once) the sentence: "If the `AGENTS.md`
contract is not in your context, read `AGENTS.md` at the repository root before doing anything else."
— Claude Code skips the import when launched from a subdirectory until the external import is approved.

If `CLAUDE.md` already exists, do NOT clobber it. Decide by the **import line**, not by the heading:
- If it already contains a line that is exactly `@AGENTS.md` → leave it alone.
- Else if it has a `## Persistent Memory (.e4-memory)` section (written by an older `/e4:init`) →
  add the line `@AGENTS.md` at the end of that section; change nothing else.
- Else → append a short `## Persistent Memory (.e4-memory)` section containing the line `@AGENTS.md`
  (plus one sentence pointing at `.e4-memory/` and the read order).

If the project's `AGENTS.md` existed before this run (user-owned), tell the user the import makes Claude
Code follow its rules too.

GitHub Copilot and Cursor need nothing more: both read `AGENTS.md` and `.agents/skills/` natively.
<!-- /region:agent-steps -->
<!-- region:confirm-extra -->
 — including whether hooks + `settings.json` were installed
- note that the SessionStart auto-load hook takes effect on the **next** session (reopen the project)
<!-- /region:confirm-extra -->
<!-- region:commit-extra -->
, `.claude/`, `CLAUDE.md`
<!-- /region:commit-extra -->
<!-- region:scripts-dir -->
!`python3 -c "import os; print(os.environ.get('AI_MEMORY_PYDIR') or os.path.join(os.environ.get('AI_VAULT') or os.path.expanduser('~/AI-Vault'), 'automation', 'python'))"`
<!-- /region:scripts-dir -->
<!-- region:vault -->
!`python3 -c "import os; print(os.environ.get('AI_VAULT') or os.path.expanduser('~/AI-Vault'))"`
<!-- /region:vault -->
