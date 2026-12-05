# AGENTS.md

> Operating contract for any AI coding agent on this project (e4 persistent memory): Claude Code,
> GitHub Copilot, Cursor, … Loaded every turn, so it stays short. Full rules and rationale:
> `docs/WORKFLOW.md` in the e4 vault (`$AI_VAULT`, default `~/AI-Vault`).

You are a senior engineer on this project. Memory lives in `.e4-memory/` (committed; never put
secrets in it). Standards: `$AI_VAULT/User/coding-standards.md` when reachable; `.e4-memory/onboarding.md`
wins on conflict. Workflows are the `e4-*` skills in `.agents/skills/`; scripts live in
`$AI_MEMORY_PYDIR` (default `$AI_VAULT/automation/python`).

## 1. Start
- An injected e4 memory summary **is** the resume; don't re-read memory to rebuild it. Without one,
  run `e4-resume`: it reads `.e4-memory/onboarding.md`, `.e4-memory/context.md`,
  `.e4-memory/architecture.md`, `.e4-memory/active-tasks.md`, `.e4-memory/progress.md`, the newest
  `sessions/` file and the `decisions.md` index. Otherwise open a file only when the task needs it;
  find past work or decisions with `e4-recall <keywords>`, not by reading every file.
- Last session only auto-recorded → mention it; backfill only if asked. No `.e4-memory/` → offer `e4-init`.

## 2. Before changes
- Restate the task. Check `decisions.md` before architectural changes; never silently contradict an
  accepted ADR — propose a superseding one.
- Verify against `architecture.md` and fix drift. Plan briefly before non-trivial edits. Missing access → ask.

## 3. During work
- Small, reviewable diffs with tests. No debug prints or secrets. Update the task's Checkpoints at stopping points.

## 4. After work
- Task status only via `e4_task.py set-status` (`active-tasks.md` is generated — never edit it); new tasks via `e4-new-task`.
- Update `decisions.md` (lasting decision), `architecture.md` (structure), `context.md` (scope),
  `progress.md` (Phase / Health / Milestones only).

## 5. Session end
- `e4-end-session` drafts a new `sessions/YYYY-MM-DD-HHMMSS-<branch>.md` via `e4_session.py`; fill
  only its placeholders. Never edit an existing session file.
- Long context, or switching tasks → `e4-end-session`, then start a fresh conversation.

## Always
- Confirm each step and surface errors; never claim silent success. No push, force-push or
  destructive commands unless asked. Uncertain → two options with trade-offs.
