# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

This repository is **e4**, the **AI Memory System for Claude Code** — a persistent-memory system that gives Claude long-term memory across projects, sessions, and restarts. The repo root doubles as the **global Obsidian vault** (cloned to e.g. `~/AI-Vault` or `D:\AI-Vault`): the vault folders (`User/`, `Knowledge/`, `Templates/`, `DailyLogs/`, `Projects/`, `Archive/`) live at the top level, next to the reusable system (`claude-config/`, `automation/`, `project-template/`, `docs/`). Personal content in those folders stays local and untracked (see `.gitignore`); only each folder's `README.md` and the `*.example.md` files are committed.

This is a **docs + templates + automation-scripts** project, not a compiled application. There is no build step. The Python automation is stdlib-only (no dependencies, no package manifest) and the Bash/PowerShell scripts are thin wrappers over it. Tests are all stdlib: `python -m unittest discover -s tests` (hook tests need `bash`), plus the scripts next to the code (`smoke_test.py`, `test_e4_doctor.py`, `test_e4_pr.py`, `test_adr_nudge.py` in `automation/python/`, each run as `python automation/python/<name>.py`); `python automation/python/sync_agent_adapters.py --check` verifies the generated Claude commands. CI runs all of them on Linux and Windows via `.github/workflows/tests.yml` — do not invent other build/lint/test commands.

## Agent-agnostic layout (portable core + adapters)

See `docs/architecture/agent-agnostic-architecture.md`. The per-project contract is `project-template/AGENTS.md` (agent-neutral, kept short because it is loaded every turn); `project-template/CLAUDE.md` only `@AGENTS.md`-imports it and adds Claude specifics. Workflow logic lives once in `agents-config/.agents/skills/e4-*/SKILL.md` (read natively by Copilot and Cursor); the Claude `/e4:*` commands in `claude-config/.claude/commands/e4/` are **generated** from skill + `claude-config/overlays/<name>.md` — never hand-edit them, edit the source and run `sync_agent_adapters.py`. Bookkeeping (task IDs/status, session-file drafts, PR facts, memory search, base-branch sync, compaction file moves) is done by `e4_task.py`, `e4_session.py`, `e4_pr.py`, `e4_recall.py`, `e4_sync_base.py`, `e4_latest.py` and `e4_compact.py`, never by the model; every agent calls the same scripts (Claude through the `.claude/hooks/e4.py` launcher).

## The two-layer memory model (the core architecture)

Memory lives in two places that mirror each other; understanding the split is essential before touching anything:

1. **Global vault** (`~/AI-Vault`, i.e. this repo) — cross-project, opened in Obsidian. Contains `User/` (developer identity + `coding-standards.md`, treated as authoritative global rules), `Knowledge/` (reusable project-independent notes), `Templates/`, `DailyLogs/` (rolling journal), `Projects/` (one dashboard note per project, linked into the actual repos), and `Archive/`.
2. **Per-project memory** (`.e4-memory/` committed inside each code repo) — the source of truth for that project. Key files in read-order: `onboarding.md` → `context.md` → `architecture.md` → `active-tasks.md` → `progress.md` → newest file in `sessions/` → `decisions.md` (ADR log, consulted before architectural changes). Detailed per-task files live in `.e4-memory/tasks/TASK-<YYYYMMDD-HHMMSS>-<slug>.md` — IDs are timestamp-based, never sequential, so parallel branches can't collide. Pre-Tier-2 repos have a single `session-log.md` instead of `sessions/`; it is still read as a fallback. Older months of sessions can be folded by `/e4:compact` into `digests/YYYY-MM.md`, with the originals moved to `archive/sessions/YYYY-MM/` (never deleted).

The vault `Projects/` notes are **indexes/dashboards** that link into each repo's `.e4-memory/`; the in-repo `.e4-memory/` is the **authority**. Dashboards are generated, not hand-maintained.

## Commands vs hooks (the automation split)

The system deliberately divides work between two mechanisms — see `docs/COMMANDS-AND-HOOKS.md`:

- **Slash commands** (`claude-config/.claude/commands/e4/*.md`, namespaced `e4:`) produce *content* that needs model intelligence: `/e4:init [name]`, `/e4:end-session [note]` (the workhorse — pulls live `git status`/`diff`/`log`, then writes a **new** structured file to `.e4-memory/sessions/` and updates `progress.md`/`tasks/`/`decisions.md`), `/e4:resume`, `/e4:new-task <title>`, `/e4:pr [create]` (PR description from `e4_pr.py facts` + memory; drafts unless `create`), `/e4:recall <keywords>` (ranked keyword search over sessions/ADRs/tasks via `e4_recall.py`, so the agent reads only what matches), `/e4:sync-base` (pull the base branch into the current branch via `e4_sync_base.py`; `hook on` installs an opt-in git `post-checkout` hook that does it on every branch switch), `/e4:latest [status | take <file>]` (updates e4 itself in a project via `e4_latest.py`: fast-forwards the vault, replaces installed files only when they match a version in the vault's git history, keeps edited ones), `/e4:compact [status] [YYYY-MM]` (folds older months of `sessions/` into `digests/YYYY-MM.md` and archives the originals to `archive/sessions/YYYY-MM/` via `e4_compact.py`; the model writes only the digest text; recall still searches the archive), `/e4:help [name]` (static, hand-written reference of every command, hook, setting and script in `agents-config/.agents/skills/e4-help/SKILL.md`; `tests/test_e4_help.py` fails CI if anything e4 ships is missing from it).
- **Hooks** (`claude-config/.claude/settings.json` → `.claude/hooks/*.sh`) provide *mechanical guarantees* that must not depend on the model: `SessionStart` auto-injects memory into context (its stdout is the load mechanism); `SessionEnd` leaves a breadcrumb file in `sessions/` if `/e4:end-session` was skipped, then backgrounds archiving + daily roll-up; `Stop` optionally nudges to run `/e4:end-session`. A `PreToolUse` guard (`guard-destructive-git.py`) blocks destructive git commands and secret commits.

A `SessionEnd` hook **cannot** make the model write a summary (the session is ending) — that is exactly why the intelligent summary is a command and the load/backstop is a hook. Hooks must finish within their `timeout` or you get `Hook cancelled`; push slow work into a backgrounded subshell that returns immediately.

## The workflow contract (rule sets A–E)

`project-template/AGENTS.md` is the per-project operating contract every agent follows (Claude via the `@AGENTS.md` import in `project-template/CLAUDE.md`), formalized in `docs/WORKFLOW.md` as five rule sets: **A** entering a project (read order + post a ≤8-line Resume Summary), **B** before changes (restate task, check ADRs — never silently contradict an accepted one, supersede instead), **C** during work (incremental diffs + task checkpoints), **D** after work (update `progress.md`/`tasks/`/`decisions.md`/`architecture.md`), **E** session end (write a new `sessions/` file). Note `active-tasks.md` is a **generated, gitignored view** of `tasks/*.md` — never hand-edited. When editing the template or workflow doc, keep these two files consistent — the template encodes the doc.

## Automation commands

Python (cross-platform core, run from `automation/python/`):

```bash
# Scaffold .e4-memory/ in a project (+ optional AGENTS.md, shared skills, CLAUDE.md importing AGENTS.md)
python3 init_project_memory.py <project-root> --name "MyApp" [--with-agents-md] [--with-skills] [--with-claude-md] [--force]

# Validate a project's memory + agent wiring (read-only)
python3 validate_memory.py --project <project-root> --agents [--check-links] [--strict]

# Regenerate the Claude /e4:* commands from the shared skills (--check = drift detection)
python3 sync_agent_adapters.py [--check]

# Roll today's session files into the global daily note
python3 generate_daily_summary.py --vault ~/AI-Vault --projects-root ~/code [--date YYYY-MM-DD]

# Regenerate .e4-memory/active-tasks.md from tasks/*.md (also run by the SessionStart hook)
python3 generate_status.py --project <project-root>

# Move completed tasks to Archive/tasks/
python3 archive_completed_tasks.py --project <project-root> --vault ~/AI-Vault [--infer] [--dry-run]

# Generate a project dashboard and/or rebuild the global Projects index
python3 create_dashboard.py --vault ~/AI-Vault --project <project-root>
python3 create_dashboard.py --vault ~/AI-Vault --rebuild-index --projects-root ~/code

# Rename a repo's legacy .ai-memory/ to .e4-memory/ (git mv + entry-point refs; tools read .ai-memory/ as a fallback until then)
python3 migrate_memory_dir.py --project <project-root> [--dry-run]   # or --projects-root ~/code

# Health-check the install: hook wiring/drift, settings JSON, CRLF hooks, LSP binaries (read-only)
python3 e4_doctor.py [--project <project-root>] [--fix | --force]

# Keyword search over a project's sessions, ADRs and tasks (read-only; used by /e4:recall)
python3 e4_recall.py [--project <project-root>] [--in sessions|digests|adrs|tasks] [--limit N] <keywords> ["phrase"] [-exclude]

# Monthly digests (used by /e4:compact): status | draft (digest skeletons + condensed sessions) | apply (archive originals)
python3 e4_compact.py [status|draft|apply] [--project <project-root>] [--keep N] [--month YYYY-MM] [--max-months N]

# Print the e4 reference (commands, hooks, settings, scripts) or one section of it (same text as /e4:help)
python3 e4_help.py [<name>|all|--list]

# Update e4 in a project: pull the vault, refresh installed e4 files, keep edited ones (used by /e4:latest)
python3 e4_latest.py [run|status] [--project <project-root>] [--take FILE] [--no-pull]

# Pull the base branch (e4.baseBranch, origin/HEAD, main/master/develop) into the current branch; merge by default,
# refuses on uncommitted changes, aborts on conflicts (used by /e4:sync-base and the opt-in post-checkout hook)
python3 e4_sync_base.py [run|status|set-base <branch>|install-hook|uninstall-hook] [--project <project-root>] [--base B] [--strategy merge|rebase] [--autostash]
```

Wrappers delegate to the Python tools. **Windows (this environment) — use PowerShell:**

```powershell
.\automation\powershell\Init-ProjectMemory.ps1 <project-root> "MyApp"
.\automation\powershell\Ai-Memory.ps1 daily
.\automation\powershell\Ai-Memory.ps1 dashboard <project-root>
.\automation\powershell\Ai-Memory.ps1 archive <project-root>
.\automation\powershell\Ai-Memory.ps1 sync
.\automation\powershell\Ai-Memory.ps1 doctor [<project-root>] [--fix]
.\automation\powershell\Ai-Memory.ps1 migrate [<project-root>] [--dry-run]
.\automation\powershell\Ai-Memory.ps1 recall [--project <project-root>] <keywords>
.\automation\powershell\Ai-Memory.ps1 sync-base [status|set-base <branch>|install-hook] [--project <project-root>]
.\automation\powershell\Ai-Memory.ps1 latest [status] [--project <project-root>]
.\automation\powershell\Ai-Memory.ps1 compact [status|draft|apply] [--project <project-root>]
.\automation\powershell\Ai-Memory.ps1 help [<name>|all]
```

The wrappers read `AI_VAULT`, `AI_MEMORY_PYDIR`, and `AI_PROJECTS_ROOT` from the environment; set these or edit the script defaults before running.

## Conventions when editing memory content

- All notes use YAML front-matter with tags and `{{date}}` placeholders (Templater-compatible). Templates in `Templates/` are the global source; `project-template/.e4-memory/` mirrors them as live per-project starting files — keep the two in sync when changing a template.
- Use Obsidian-style `[[note]]` links inside memory files so the knowledge graph stays connected.
- Session history is **one file per session** in `.e4-memory/sessions/`, named `YYYY-MM-DD-HHMMSS-<branch>.md` so the lexically-last file is the newest. Files are immutable — never edit one, write a new one. A strong 2–3 line TL;DR in each is what makes the next session resume instantly; a file without one is treated as an incomplete auto-breadcrumb.
- `active-tasks.md` and the `Projects/` dashboards are **generated** — edit the source (`tasks/*.md`, the repos) and regenerate, never the view.
- `.e4-memory/` is committed to git and must never contain secrets.
- Python scripts are intended to stay dependency-free (stdlib only), idempotent, and safe to re-run.
