# AI-Vault — Persistent Memory for AI Coding Agents · `e4`

> Give your coding agent long-term memory across **projects, sessions, and restarts** — with Obsidian as the knowledge base.
> Works with **Claude Code** (tested, with hooks), and **GitHub Copilot** and **Cursor** (via `AGENTS.md` + Agent Skills; unverified).

Open a project and the agent already knows its context, architecture, decisions, conventions, progress, and where the last session left off — then it keeps that memory current automatically. This repo is the **global vault** (your cross-project brain) plus the **tooling** that wires memory into each project.

*Forged by Omar Araby & contributors. The command namespace is the signature: when you type `/e4:` you know whose system you're in.*

---

## Why

Claude Code forgets everything when a session ends. This system makes the *mechanical* parts of remembering not depend on the model at all: memory is loaded by a hook on every session start, and persisted by a single command at the end. The result — you stop re-explaining your project every morning.

## Supported agents

| Agent | Entry point | Workflows | Lifecycle automation | Status |
|---|---|---|---|---|
| Claude Code | `CLAUDE.md` → `@AGENTS.md` | `/e4:*` commands | SessionStart / SessionEnd / Stop hooks | tested |
| GitHub Copilot | `AGENTS.md` (+ optional `.github/copilot-instructions.md`) | `.agents/skills/e4-*` | — | unverified |
| Cursor | `AGENTS.md` | `.agents/skills/e4-*` | — | unverified |

One knowledge base for all of them: the vault + each repo's `.e4-memory/`. Setup per agent:
[`docs/agent-setup.md`](docs/agent-setup.md) · design: [`docs/architecture/agent-agnostic-architecture.md`](docs/architecture/agent-agnostic-architecture.md).

## How it works — two layers

```
┌─ Global vault (this repo, opened in Obsidian) ──────────────┐
│  User/        who you are — preferences, coding standards    │
│  Knowledge/   reusable, project-independent notes            │
│  Templates/   starter files for every note type              │
│  DailyLogs/   rolling cross-project journal                  │
│  Projects/    one dashboard note per project (links in)      │
│  Archive/     completed work, superseded decisions           │
└──────────────────────────────────────────────────────────────┘
                    ▲ indexes / links into
                    │
┌─ Per-project memory (committed inside each repo) ───────────┐
│  AGENTS.md            agent-neutral operating contract        │
│  CLAUDE.md            thin Claude entry point (@AGENTS.md)    │
│  .agents/skills/e4-*  shared workflows (Copilot, Cursor)      │
│  .e4-memory/                                                  │
│    onboarding.md  context.md  architecture.md                 │
│    decisions.md (ADRs)  progress.md                           │
│    active-tasks.md (generated view, gitignored)               │
│    sessions/YYYY-MM-DD-HHMMSS-branch.md (the resume anchor)   │
│    tasks/TASK-<timestamp>-<slug>.md                           │
└──────────────────────────────────────────────────────────────┘
```

The **vault is personal** to each developer; the **`.e4-memory/` is shared** (committed, travels with the repo).

## The e4 workflows

Defined once as Agent Skills in `agents-config/.agents/skills/e4-*/` (used directly by Copilot and Cursor as
`e4-init`, `e4-resume`, …). For Claude Code they are generated into `/e4:*` slash commands, installed per-project
under `.claude/commands/e4/` (so the namespace — and the credit — travels with the code):

| Command | What it does |
|---|---|
| `/e4:init` | Scaffold `.e4-memory/` + a `CLAUDE.md` (won't clobber an existing one — it appends a memory section) |
| `/e4:resume` | Re-read memory in order and post a Resume Summary |
| `/e4:new-task <title>` | Create a tracked `tasks/TASK-<timestamp>-<slug>.md`; `active-tasks.md` regenerates from it |
| `/e4:end-session` | The workhorse — pull live `git` state, write a new `sessions/` file, update progress/tasks/decisions |
| `/e4:pr [create] [note]` | Draft the PR description from commits, tasks, sessions and ADRs; `create` pushes and opens (or updates) the PR |
| `/e4:recall <keywords>` | Keyword search over past sessions (archived ones too), digests, ADRs and tasks; the agent reads only the matching lines |
| `/e4:sync-base [branch]` | Pull the latest base branch (main/master/develop or the one you set) into the current branch; `hook on` does it after every branch switch |
| `/e4:latest [status]` | Update e4 itself in this project: pull the vault, refresh the installed commands, hooks and skills; files you edited are kept |
| `/e4:compact [status] [YYYY-MM]` | Fold older months of `sessions/` into one short digest each (`digests/YYYY-MM.md`: decisions, gotchas, what was open) and archive the originals, so memory stays small as a project grows. Not Claude's own `/compact` |
| `/e4:help [name]` | The e4 reference: every command, hook, setting and script, with usage and examples for one (`ai-memory.sh help [name]` in a terminal) |

## Hooks (the "doesn't rely on the model" guarantee — Claude Code)

Wired in `.claude/settings.json`:

- **SessionStart** → injects the current memory summary into context on every open/resume.
- **SessionEnd** → drops a breadcrumb if you forgot `/e4:end-session`, then archives + refreshes the daily roll-up.
- **Stop** → a one-time gentle nudge to save when there's uncommitted work and no log entry yet; and, when a change adds a new dependency (package, project reference, compose image) without an ADR, one line offering to record it in `decisions.md` (version bumps are ignored).

A `SessionEnd` hook can't write an intelligent summary (the model is already done) — that's why the summary is a *command* and the load/backstop are *hooks*.

---

## Quick start

### 1. Make this your global vault
```bash
# Open the vault in Obsidian, then enable: Dataview, Templater, Daily Notes (folder = DailyLogs/)
# Create your identity files from the examples (these stay local — they're gitignored):
#   cp User/profile.example.md User/profile.md
#   cp User/coding-standards.example.md User/coding-standards.md
```

Set three environment variables so the automation/hooks find the vault:

| Variable | Value |
|---|---|
| `AI_VAULT` | `D:\AI-Vault` |
| `AI_MEMORY_PYDIR` | `D:\AI-Vault\automation\python` |
| `AI_PROJECTS_ROOT` | wherever your repos live |

### 2. Onboard a project
```bash
# portable core (any agent): .e4-memory/ + AGENTS.md + .agents/skills/
python automation/python/init_project_memory.py <repo-path> --name "MyApp" --with-agents-md --with-skills
# Claude Code: add --with-claude-md (imports AGENTS.md) and copy the commands + hooks, then commit:
#   <repo>/.claude/commands/e4/   <repo>/.claude/hooks/   <repo>/.claude/settings.json
python automation/python/validate_memory.py --project <repo-path> --agents
```
Claude Code: open the repo → SessionStart auto-loads memory → work → `/e4:end-session`.
Copilot / Cursor: ask to *resume* (`e4-resume`) → work → *wrap up* (`e4-end-session`). Details: [`docs/agent-setup.md`](docs/agent-setup.md).

## Automation scripts

Dependency-free Python (stdlib only), with Bash + PowerShell wrappers.

| Task | Command |
|---|---|
| Scaffold project memory | `python automation/python/init_project_memory.py <repo> --name "X" --with-claude-md` |
| Daily roll-up | `python automation/python/generate_daily_summary.py --vault $AI_VAULT --projects-root $AI_PROJECTS_ROOT` |
| Archive done tasks | `python automation/python/archive_completed_tasks.py --project <repo> --vault $AI_VAULT --infer` |
| Project dashboard | `python automation/python/create_dashboard.py --vault $AI_VAULT --project <repo>` |
| Rebuild master index | `python automation/python/create_dashboard.py --vault $AI_VAULT --rebuild-index --projects-root $AI_PROJECTS_ROOT` |
| New task / change status | `python automation/python/e4_task.py new "Title"` · `... set-status <TASK-id> in-progress --note "..."` |
| Session-file draft | `python automation/python/e4_session.py draft --note "..."` |
| Rename legacy `.ai-memory/` → `.e4-memory/` | `python automation/python/migrate_memory_dir.py --project <repo> [--dry-run]` (or `--projects-root <dir>` for every repo) |
| Health check | `python automation/python/e4_doctor.py [--project <repo>] [--fix \| --force]` |
| PR facts sheet (used by `/e4:pr` / `e4-pr`) | `python automation/python/e4_pr.py facts [--project <repo>] [--base main]` |
| Search sessions, ADRs, tasks (used by `/e4:recall` / `e4-recall`) | `python automation/python/e4_recall.py [--project <repo>] [--in sessions\|digests\|adrs\|tasks] <keywords>` |
| Pull the base branch into this branch (used by `/e4:sync-base` / `e4-sync-base`) | `python automation/python/e4_sync_base.py [status\|set-base <branch>\|install-hook\|uninstall-hook] [--project <repo>]` |
| Update the e4 files installed in a repo (used by `/e4:latest` / `e4-latest`; run it from here the first time) | `python automation/python/e4_latest.py [status] [--project <repo>] [--take <file>] [--no-pull]` |
| Monthly digest bookkeeping (used by `/e4:compact` / `e4-compact`) | `python automation/python/e4_compact.py [status\|draft\|apply] [--project <repo>] [--keep N] [--month YYYY-MM]` |
| Print the e4 reference, or one section (same text as `/e4:help`) | `python automation/python/e4_help.py [<name>\|all\|--list]` |
| Validate memory + agent wiring | `python automation/python/validate_memory.py --project <repo> --agents` |
| Regenerate Claude commands from skills | `python automation/python/sync_agent_adapters.py` (`--check` to detect drift) |
| Run the tests | `python -m unittest discover -s tests` · `python automation/python/smoke_test.py` (temp dir, touches nothing real) |

Windows wrappers: `automation/powershell/Ai-Memory.ps1 {daily|dashboard|archive|sync|doctor|migrate|recall|sync-base|latest|compact|help}`.

### Upgrading a repo from `.ai-memory/` to `.e4-memory/`

The per-project memory folder used to be called `.ai-memory/`. Every script and hook still reads a
repo's `.ai-memory/` when it has no `.e4-memory/` (the SessionStart summary then suggests migrating),
so nothing breaks before you migrate. To migrate:

1. Update the installed hooks first: `python automation/python/e4_doctor.py --project <repo> --fix`.
2. `python automation/python/migrate_memory_dir.py --project <repo>` (`--dry-run` to preview, or
   `Ai-Memory.ps1 migrate <repo>` / `ai-memory.sh migrate <repo>`; with no repo the wrappers migrate
   every repo under `AI_PROJECTS_ROOT`). It `git mv`s the folder (plain rename outside git) and updates
   `.ai-memory` mentions in AGENTS.md, CLAUDE.md, .gitignore, .gitattributes, Copilot/Cursor rules and
   installed pre-rename e4 skills/commands. Session files are left untouched. Nothing is committed.
3. Review `git status`, commit, then rebuild the vault dashboards (`Ai-Memory.ps1 sync`).

### `e4_doctor.py` — health check

Run it after installing or updating e4, or when a hook misbehaves. It checks `~/.claude` and the
project (default: the current directory) and prints one `PASS`/`WARN`/`FAIL` line per finding;
the exit code is 1 if anything FAILs.

| Check | Catches |
|---|---|
| tools | `git`/`python3`/`bash` missing, or `bash` resolving to WSL instead of Git Bash |
| settings | a `settings.json` that isn't valid JSON (Claude Code silently ignores the whole file) |
| hook wiring | the same hook registered more than once (user + project), or a registered script that doesn't exist |
| hook drift | installed hooks that differ from this repo, traced to the commit/branch they came from |
| line endings | CRLF `.sh` hooks (bash fails on them) |
| lsp | an enabled LSP plugin whose server binary (e.g. `csharp-ls`) isn't on PATH |
| env / project | `AI_*` vars pointing to missing paths; a project wiring e4 hooks without `.e4-memory/`; a project still on the legacy `.ai-memory/` folder |

`--fix` converts CRLF hooks to LF and updates installed hooks that are an **older version from this
checkout's history**. A hook that matches an unmerged branch or no commit at all may be newer, so
it is only reported; `--force` overwrites those too. Every overwritten file is backed up to
`~/.claude/hooks/backup-<timestamp>/`. Settings files are never edited.
Tests: `python automation/python/test_e4_doctor.py`, `python automation/python/test_e4_pr.py`.

## Repository layout

| Path | Purpose |
|---|---|
| `User/` `Knowledge/` `Templates/` `DailyLogs/` `Projects/` `Archive/` | the global vault (opened in Obsidian) |
| `automation/` | Python core + Bash/PowerShell wrappers |
| `agents-config/.agents/skills/` | the shared e4 workflows (Agent Skills) — **source of truth** |
| `claude-config/.claude/` | Claude Code adapter: generated `e4` commands, hooks, `settings.json` (install per-project) |
| `claude-config/overlays/` | Claude-only parts merged into the generated commands |
| `copilot-config/.github/` | optional Copilot pointer to `AGENTS.md` |
| `project-template/` | per-project `.e4-memory/` starter + the slim (~300-word) `AGENTS.md` contract + thin `CLAUDE.md`; long-form rules in `docs/WORKFLOW.md` |
| `tests/` | stdlib `unittest` suite |
| `docs/` | `agent-setup.md`, `architecture/`, `WORKFLOW.md`, `OBSIDIAN-INTEGRATION.md`, `COMMANDS-AND-HOOKS.md` |

## Conventions

- **Commit `.e4-memory/` to each repo's git.** Memory travels with the code. Never put secrets in it.
- **Session history is sacred** — one immutable file per session in `sessions/`, never edited; a sharp TL;DR makes the next session instant.
- **Never hand-edit a generated view** — `active-tasks.md` comes from `tasks/*.md`, dashboards come from the repos. Edit the source, regenerate.
- **One ADR per lasting decision** in `decisions.md`; supersede, never silently contradict.
- Notes use `[[wikilinks]]` so the Obsidian graph stays connected.

## Notes for Windows

- Hooks run via **Git Bash** (`bash .claude/hooks/*.sh`) and call **`python3`** — both must be on PATH. Verified on Windows 11 with Python 3.14 + Git Bash.
- `.gitattributes` should pin `*.sh text eol=lf` so the hook scripts survive Windows checkouts.

## Contributing

Contributions welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md). The golden rule: **never commit
personal or work content** (DailyLogs, project dashboards, identity, secrets) — this repo is the
reusable system only. When you extend a command, sign your work in `commands/e4/CONTRIBUTORS.md`.

## License

Licensed under the **Apache License 2.0** — see [`LICENSE`](LICENSE). © 2026 Omar Araby.

---

*`e4` · a persistent-memory system for AI coding agents. Contributions welcome — add yourself to the namespace's `CONTRIBUTORS.md` when you extend the commands.*
