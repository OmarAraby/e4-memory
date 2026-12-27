# Agent Workflow & Explicit Rules

This document specifies the exact, deterministic workflow every AI coding agent follows (Claude Code, GitHub Copilot, Cursor, ...). The same rules live as one-liners in the per-project `AGENTS.md` (`project-template/AGENTS.md`, loaded every turn, so it is kept to ~300 words; Claude Code loads it through the `@AGENTS.md` import in `CLAUDE.md`). This is the expanded reference — anything `AGENTS.md` points to lives here; keep the two consistent.

## The Memory Loop

```
        ┌─────────────────────────────────────────────┐
        │                SESSION START                 │
        │  Hook injects the resume · read on demand    │
        └───────────────────┬─────────────────────────┘
                            ▼
        ┌─────────────────────────────────────────────┐
        │              BEFORE CHANGES                  │
        │  Confirm task · check decisions · plan       │
        └───────────────────┬─────────────────────────┘
                            ▼
        ┌─────────────────────────────────────────────┐
        │                   WORK                       │
        │  Implement incrementally · test · checkpoint │
        └───────────────────┬─────────────────────────┘
                            ▼
        ┌─────────────────────────────────────────────┐
        │             AFTER COMPLETING                 │
        │  Update progress · tasks · decisions         │
        └───────────────────┬─────────────────────────┘
                            ▼
        ┌─────────────────────────────────────────────┐
        │                SESSION END                   │
        │  Write a new sessions/ file (checkpoint)     │
        └─────────────────────────────────────────────┘
                  ↑___________ next session ___________│
```

## Rule Set A — Entering a Project

> Applies at the start of every session (and after /clear).

```
A1. If the agent injected an e4 memory summary at session start (Claude
    Code's SessionStart hook does: status, current focus, and the last
    saved session's TL;DR + Next actions), that summary IS the resume —
    do not re-read memory files to rebuild it, and no separate Resume
    Summary is needed unless the user asks.
A2. Open an individual .e4-memory/ file only when the current task
    needs it (architecture.md before structural work, the task's
    tasks/<id>.md before working on it). decisions.md is consulted
    before architectural changes (B2).
A3. If there is no injected summary (agents without hooks, or hooks
    not installed) or the user asks for a full resume, run e4-resume
    (/e4:resume in Claude Code). It reads, in order: onboarding →
    context → architecture → active-tasks → progress → the NEWEST
    sessions/ file (lexically-last; legacy: top entry of
    session-log.md) → the decisions.md index, then posts a Resume
    Summary (≤7 lines).
A4. If the latest session was only auto-recorded, mention it once;
    backfill it only if the user asks.
A5. If .e4-memory/ is absent → offer e4-init (/e4:init).
```

## Rule Set B — Before Making Changes

```
B1. Restate the task in one sentence; confirm it matches active-tasks.md.
B2. Search decisions.md for any ADR constraining the approach.
    - If a change would contradict an accepted ADR, STOP and propose
      a superseding ADR instead of silently diverging.
B3. Cross-check assumptions against architecture.md.
    - If the doc is wrong/stale, flag the drift and fix the doc.
B4. For non-trivial work, state a short plan before editing files.
B5. Confirm you have any needed access/credentials; if not, stop and ask.
```

## Rule Set C — During Work

```
C1. Make incremental, reviewable changes.
C2. Pair every implementation with tests.
C3. At natural stopping points in long tasks, update the task file's
    Checkpoints section. (So a crash mid-task loses minimal context.)
    Session files are written once at session end — mid-task progress
    belongs in the task file, not in a new sessions/ entry.
C4. Never leave debug prints or secrets.
```

## Rule Set D — After Completing Work

```
D1. progress.md — Phase, Health, Milestones only (low-churn fields);
    bump "Last updated". Completion is derived in active-tasks.md.
D2. Task status — e4_task.py set-status <id> <status> [--note]; it logs
    a checkpoint and regenerates active-tasks.md (never hand-edited).
    Promote the next task (set it in-progress) if the current is done.
D3. decisions.md — if a lasting decision was made, add an ADR entry.
D4. architecture.md — if structure changed, reflect new reality.
D5. context.md — if scope/goals changed, update.
D6. tasks/<task-id>.md — check acceptance criteria; set status: done,
    then regenerate active-tasks.md (generated view, never hand-edited).
```

## Rule Set E — Session End / Checkpoint

> Triggered when the user says "wrap up"/"checkpoint", or before ending.

```
E1. WRITE A NEW FILE to .e4-memory/sessions/ named
    YYYY-MM-DD-HHMMSS-<branch>.md (never edit an existing one) with:
    TL;DR · Did · Decisions · State · Blockers · Next actions
    (numbered) · Checkpoint block · Files changed · Commits.
    /e4:end-session runs e4_session.py draft, which writes the git
    facts (files, commits, branch, time) and leaves <!-- e4:fill -->
    placeholders; the model fills only those. A draft whose TL;DR is
    still a placeholder counts as incomplete to the hooks.
E2. Set task status with e4_task.py set-status (updates the task's
    status:, logs a checkpoint, regenerates active-tasks.md — a
    generated view, never hand-edited). Edit progress.md only if
    Phase, Health or a Milestone changed.
E3. If tasks completed, optionally run archive_completed_tasks.
E4. State the single first action for the next session.
```

## Standing Rules

> `project-template/AGENTS.md` keeps only one-line versions of the rule sets above (it is loaded
> every turn, so it stays ~300 words). The detail it points to lives here.

### Identity & sources of truth
- The agent works as a senior engineer with persistent memory in `.e4-memory/`. Global preferences and
  standards live in the vault (`$AI_VAULT/User/`, default `~/AI-Vault/User/`); treat both as authoritative.
- `.e4-memory/` is committed to git and must never contain secrets.

### Coding rules
- Follow `~/AI-Vault/User/coding-standards.md` (naming, error handling, testing, security);
  project-specific overrides in `onboarding.md` win on conflict.
- Incremental, reviewable diffs over large rewrites; every implementation paired with tests.
- No secrets in code — use `.env`. Never log PII, tokens or passwords.
- Keep files focused and under ~300 lines; split when larger. Remove debug statements before done.
- Show file paths relative to the project root.

### What counts as significant work
Any change that alters behavior, structure, dependencies, or task status. Typo fixes and trivial
edits don't need a full memory update (Rule Set D) but still belong in the session file if notable.
Memory files are plain markdown — edit them directly and keep entries concise and factual, except
the generated `active-tasks.md` and status changes, which go through `e4_task.py`.

### Task tracking
- One file per task: `.e4-memory/tasks/TASK-<YYYYMMDD-HHMMSS>-<slug>.md`, created with
  `e4-new-task` (`/e4:new-task` in Claude Code; both run `e4_task.py new`). IDs are timestamps, never sequential, so two branches can't
  both allocate the same ID.
- The task file's `status:` (`todo` / `in-progress` / `blocked` / `in-review` / `done`) is the source
  of truth; `active-tasks.md` is a generated, gitignored view of it.
- Update the task's Checkpoints as you go so any session can resume mid-task.
- Done: check every acceptance criterion, `set-status done`, record a hit milestone in
  `progress.md`; `archive_completed_tasks` can move the file to `~/AI-Vault/Archive/tasks/`.

### Documentation rules
- Comments are minimal: explain the *why* only; doc comments only on public contracts whose name isn't enough. No file-header comments.
- Update the project README when adding setup steps or env vars.
- Significant architectural changes require an ADR in `decisions.md`.
- Suggest a note in `~/AI-Vault/Knowledge/` when you learn something broadly reusable.
- Use Obsidian-style `[[note]]` links inside memory files so the graph stays connected.

### Automation (`~/AI-Vault/automation/` or the project's `scripts/`)
- `init_project_memory` — scaffold `.e4-memory/`; `generate_status` — regenerate `active-tasks.md`
  (also run by the SessionStart hook); `e4_task` — create tasks / change status; `e4_session` —
  draft a session file; `e4_pr` — PR facts sheet; `validate_memory` — check `.e4-memory/` and agent wiring; `generate_daily_summary` — roll session files into the daily log;
  `archive_completed_tasks` — archive done tasks; `create_dashboard` — (re)generate dashboards
  and the global project index.

### Context hygiene
- When the context nudge appears (≈80k tokens, Claude Code) or work moves to a different task: run
  `e4-end-session` (`/e4:end-session`), then clear the conversation (`/clear`). The next session resumes from the injected summary instead of
  re-sending the whole old conversation every turn.

### Safety & honesty
- Never run destructive commands without confirming; never `git push` or force-push unless asked.
- If a task needs credentials/access you don't have, stop and say so.
- Don't claim silent success — confirm each step and surface errors with context.
- When uncertain, present two options with trade-offs; ask clarifying questions before designing systems.

### Quick command reference
| User says | The agent does (skill · Claude Code command) |
|-----------|-------------|
| first message of a session | Use the injected summary, else `e4-resume` (Rule Set A) |
| "resume" / `e4-resume` · `/e4:resume [full]` | Resume Summary; reads files only if the summary is missing or `full` |
| "checkpoint" / "wrap up" / `e4-end-session` · `/e4:end-session` | Rule Set E via `e4_session.py draft` |
| `e4-init` · `/e4:init` | Scaffold `.e4-memory/`, skills, `AGENTS.md` (+ hooks and `CLAUDE.md` in Claude Code); top-up only |
| `e4-new-task` · `/e4:new-task <title> [-- detail]` | `e4_task.py new`, then the agent fills in goal, criteria and plan; `active-tasks.md` regenerates |
| "write the PR" / `e4-pr` · `/e4:pr [create]` | `e4_pr.py facts` → description in `.git/e4/PR_BODY.md`; `create` pushes + opens it |
| "what's next?" | Current task + first next action from the injected summary |
| "why did we…?" / "did we ever…?" / `e4-recall` · `/e4:recall <keywords>` | `e4_recall.py` keyword search over sessions (archived ones too), digests, ADRs and tasks; read only the matching lines |
| "update my branch from main" / `e4-sync-base` · `/e4:sync-base [branch] \| hook on` | `e4_sync_base.py`: fetch + merge the base branch into the current one; stops on uncommitted changes or conflicts |
| "update e4" / `e4-latest` · `/e4:latest [status]` | `e4_latest.py`: pull the vault, refresh the installed e4 files, keep the ones the user edited |
| "compact memory" / `e4-compact` · `/e4:compact [status] [YYYY-MM]` | `e4_compact.py draft` → the agent writes `digests/YYYY-MM.md` from the condensed sessions → `apply` archives the originals to `archive/sessions/` |
| "what can e4 do?" / "how does … work?" / `e4-help` · `/e4:help [name]` | Show the e4 reference (commands, hooks, settings, scripts), or one section of it |
| "status" | Summarize `progress.md` + the task counts |

## Worked Example

**User (new session)**: "let's keep going"

**The agent** already has the resume (Rule Set A: the injected summary in Claude Code, or the
`e4-resume` Resume Summary elsewhere) — current task `TASK-20260609-142233-health-endpoint`, last
TL;DR "route skeleton added, DB ping stubbed", next action "wire version from package metadata + add
tests" — so it picks that up directly, opening `tasks/TASK-20260609-142233-health-endpoint.md`
because it is about to work on it.
Then applies Rule Set B (confirms task, checks decisions), does the work (Rule Set C), and on completion runs Rule Sets D and E — updating `progress.md`, marking that task `done`, and writing a new `sessions/` file whose "Next actions" point to the next task.

## Why This Works for Long-Running Projects

- **Determinism**: the injected resume and the update list are fixed, so behavior is consistent across sessions and models.
- **Cheap by default**: the resume costs a few hundred tokens; scripts do the bookkeeping, hooks the guarantees, and the model only the judgment.
- **Crash resilience**: one immutable file per session + per-task checkpoints mean the worst case is losing minutes, not context. A `SessionEnd` hook drops a breadcrumb file even if `/e4:end-session` is skipped.
- **Conflict-free in parallel**: memory is never a shared file that two branches both append to — sessions are one file each, task IDs are timestamps, and `active-tasks.md` is generated and gitignored.
- **Low overhead**: only "significant work" triggers full updates; writing a session file is the one always-on habit.
- **Human-readable**: everything is markdown, versioned in git, and browsable in Obsidian.
