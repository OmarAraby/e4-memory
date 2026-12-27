---
name: e4-help
description: "[e4] Show the e4 reference: every e4 command, hook, setting and script, what it does and when to use it, with usage and examples for one of them. Use when the user asks what e4 can do, which e4 command or hook to use, or how one works."
---

# e4-help - The e4 reference

User input: <!-- adapter:args -->the name the user asked about, `all`, or nothing<!-- /adapter:args -->

How to answer (this file is the whole answer; run no tools and read no other files):
- Nothing asked: print the `## Commands` and `## Hooks` sections below exactly as written, then the
  line `Details: /e4-help <name>  (a command, a hook, settings, scripts or all)`.
- `all`: print everything from `## Commands` to the end exactly as written.
- A name: print only the matching section exactly as written. A command matches with or without
  its prefix (`sync-base`, `e4-sync-base`, `/e4-sync-base`), a hook with or without its extension
  (`read_guard`, `read_guard.py`), and `commands`, `hooks`, `settings`, `scripts` print those
  whole sections. No match: say so in one line and list the command and hook names.
Do not summarise, reword or add advice: the reference is already formatted.

<!-- e4-help:reference -->
## Commands

<!-- adapter:how-to-run -->Run a command as the `e4-<name>` skill (Copilot, Cursor) or just ask for it by name.<!-- /adapter:how-to-run -->

| Command | What it does | Reach for it when |
|---|---|---|
| `/e4-init [name]` | Sets up `.e4-memory/`, `AGENTS.md`, the e4 skills, hooks and git attributes. Top-up only. | A project has no `.e4-memory/` yet, or a piece is missing |
| `/e4-resume [full]` | Posts a short Resume Summary of where work left off | Starting a session without the injected summary, or after a context reset |
| `/e4-new-task <title> [-- detail]` | Creates `tasks/TASK-<timestamp>-<slug>.md`, fills in its goal, criteria and plan, and refreshes `active-tasks.md` | You start a piece of work you want tracked |
| `/e4-end-session [note]` | Writes a new `sessions/` file and updates task status, progress and ADRs | Wrapping up, before `/clear`, or before switching tasks |
| `/e4-pr [create] [note]` | Writes the PR description from commits and memory; `create` pushes and opens it | The branch is ready for review |
| `/e4-recall <keywords>` | Keyword search over past sessions, ADRs and tasks | "Why did we...?", "did we ever...?", before re-deciding something |
| `/e4-sync-base [branch]` | Merges the latest base branch (main/master/develop) into this branch | Your branch is behind main, or you just switched branches |
| `/e4-latest [status]` | Updates e4 itself here: pulls the vault, refreshes commands, hooks and skills, keeps your edits | e4 got a new version, or a command is missing or old in this project |
| `/e4-compact [status] [YYYY-MM]` | Folds old session files into one short digest per month and archives them | `sessions/` has piled up, or the session start suggests it |
| `/e4-help [name]` | Shows this reference, or one section of it | You forgot a command, an option or what a hook does |

## Hooks

Claude Code hooks run by themselves; you never call them. `/e4-init` installs and wires the ones
marked "on"; check the wiring with `ai-memory.sh doctor` (Windows: `Ai-Memory.ps1 doctor`).

| Hook | Fires on | What it does | Default |
|---|---|---|---|
| `session_start.sh` | SessionStart (startup, resume, clear) | Injects the memory summary into context | on |
| `session_end.sh` | SessionEnd | Leaves a breadcrumb if you skipped `/e4-end-session`; archives done tasks, daily roll-up | on |
| `stop_reminder.sh` | Stop (end of each reply) | Once per session, nudges `/e4-end-session` when there are unlogged changes | on |
| `adr_nudge.py` | Stop | Offers an ADR when a change adds a new dependency (version bumps ignored) | on |
| `context_nudge.py` | UserPromptSubmit | Suggests `/e4-end-session` then `/clear` on big contexts or task switches | on |
| `read_guard.py` | PreToolUse on Read, Grep, Glob | Denies reads that waste context: lockfiles, build dirs, old sessions, files over 200 KB | on |
| `guard-destructive-git.py` | PreToolUse on Bash | Blocks force-push, `reset --hard`, `rm -rf` and committing secret files | off, wire by hand |
| `commit_suggest.py` | Stop | After Claude edits files, ends the reply with a suggested commit message (never commits) | off, wire by hand |
| `e4.py` | (called by the commands) | Launcher the Claude Code e4 commands use to run the e4 scripts | installed |
| git `post-checkout` | Every branch switch (any tool) | Runs the base-branch sync from `/e4-sync-base` | off, `/e4-sync-base hook on` |

## Command details

### /e4-init [name]
Sets up e4 in the current project. It only adds what is missing and never overwrites memory,
skills, `AGENTS.md`, hooks or an existing `CLAUDE.md` (it appends an `@AGENTS.md` import instead).
- Creates `.e4-memory/` (onboarding, context, architecture, decisions, progress, `sessions/`, `tasks/`).
- Copies the `e4-*` skills to `.agents/skills/`, adds `.gitattributes` (`merge=union` for
  `decisions.md`) and ignores the generated `active-tasks.md`.
- Claude Code: also installs the hooks and wires them in the project's Claude settings file.
- A legacy `.ai-memory/` folder is not touched: rename it first with `ai-memory.sh migrate`.
Examples: `/e4-init`, `/e4-init "Billing API"`. The hooks take effect from the next session.

### /e4-resume [full]
Posts a Resume Summary (at most 8 lines): phase, current task, last session, next action.
- With the summary the SessionStart hook injected, it reads no files.
- `full`, or no injected summary: reads onboarding, context, architecture, active tasks, progress,
  the newest session file and the ADR index, in that order.
Examples: `/e4-resume`, `/e4-resume full`.

### /e4-new-task <title> [-- detail]
Creates `.e4-memory/tasks/TASK-<YYYYMMDD-HHMMSS>-<slug>.md` with `status: todo` and regenerates
`active-tasks.md`. IDs are timestamps, so two branches never collide.
- The agent then fills in Goal, Context, Acceptance Criteria, Implementation Plan and Files Likely
  Affected, and asks one question only if the title is too vague. Text after ` -- ` is extra detail.
- Runs on your session model, not a cheaper one.
- Change status later with `e4_task.py set-status <id> <todo|in-progress|blocked|in-review|done>`
  (`/e4-end-session` does it for you). Never edit `active-tasks.md`: it is generated.
Examples: `/e4-new-task Add health endpoint`, `/e4-new-task Rate limiting -- 100 req/min per key, 429 with Retry-After`.

### /e4-end-session [note]
The workhorse. `e4_session.py` drafts `.e4-memory/sessions/YYYY-MM-DD-HHMMSS-<branch>.md` with the
git facts (branch, changed files, commits); the agent fills TL;DR, Did, Decisions, State, Blockers,
Next actions and test status from the conversation.
- Updates task status through `e4_task.py`, and `progress.md` / `decisions.md` only when something
  really changed. Session files are never edited afterwards; each session writes a new one.
- Skipped it? The SessionEnd hook leaves an `-auto` breadcrumb so the session is not lost.
Examples: `/e4-end-session`, `/e4-end-session paused before the migration`.

### /e4-pr [create] [note]
Writes the PR description. `e4_pr.py facts` collects base branch, commits, size (generated files
excluded, flagged over ~400 lines), files by kind, new ADRs, breaking markers, tasks and session
TL;DRs; the agent writes What / Why / Testing / Docs to `.git/e4/PR_BODY.md`.
- Default: drafts only and shows the text.
- `create`: pushes the branch if needed and runs `gh pr create` (or `gh pr edit` if a PR is open).
  Never force-pushes or merges. Never invents test results.
Examples: `/e4-pr`, `/e4-pr create`, `/e4-pr create closes #42`.

### /e4-recall <keywords>
Searches memory instead of loading it: ranks session files (archived ones too), monthly digests,
ADR sections and task files and prints
the top results with `path:line` and their best lines. Read-only.
- `word` also matches longer words it starts (`auth` finds `authentication`).
- `"exact phrase"` must appear; `-word` drops results that contain it.
- Script options: `--in sessions|digests|adrs|tasks`, `--limit N`.
Examples: `/e4-recall postgres migration`, `/e4-recall "refresh token" -cookie`,
`ai-memory.sh recall --in adrs cache`.

### /e4-sync-base [branch] [rebase|autostash] | status | set <branch> [merge|rebase] | hook on|off
Fetches the base branch and merges it into the current branch. Never loses work: uncommitted
changes block it (unless `autostash`), conflicts are aborted at once with the files listed.
- Base, first match: the branch given, `E4_BASE_BRANCH`, `git config e4.baseBranch`,
  `origin/HEAD`, then main, master, develop.
- `rebase` only rebases while the branch has no pushed commits; otherwise it merges.
- `status` shows base, strategy, hook state and how far behind you are.
- `set <branch> [merge|rebase]` remembers the base (and strategy) for this clone.
- `hook on|off` installs or removes the git `post-checkout` hook that syncs on every branch switch.
Examples: `/e4-sync-base`, `/e4-sync-base develop`, `/e4-sync-base autostash`, `/e4-sync-base hook on`.

### /e4-latest [status | take <file>...]
Updates e4 in this project. (To update the project's own branch from main, use `/e4-sync-base`.)
- Fast-forwards the vault to its `origin/main`, then refreshes the installed e4 commands, hooks,
  skills, `AGENTS.md` and `CLAUDE.md`, and adds new ones. Also `~/.claude` if e4 is installed there.
- Replaces a file only if it is exactly a version e4 once shipped. Files you edited are kept and
  listed; `take <file>` replaces one after backing it up to `e4-backups/` in the Claude home folder.
- Fixes old hook commands in the Claude settings file that failed when working in a subfolder.
- Stops, changing nothing, if the vault is not on main or has local commits that diverged.
- Never touches `.e4-memory/` and never commits. `status` only reports.
- Project older than this command? Once, in a terminal: `ai-memory.sh latest --project <project>`.
Examples: `/e4-latest`, `/e4-latest status`, `/e4-latest take new-task.md`.

### /e4-compact [status] [YYYY-MM ...]
Shrinks saved memory (not the conversation: that is the agent's own compact). Folds every session
file of an older month into `digests/YYYY-MM.md`: TL;DR, outcomes, decisions, gotchas, still open.
Play-by-play and items settled later are dropped.
- A month is ready when it is before this month and holds none of the newest 10 sessions.
- The script drafts the digest and prints the sessions condensed; the agent fills it; `apply`
  moves the originals to `archive/sessions/YYYY-MM/` (never deletes). Recall still searches them.
- At most 3 months per run. `status` only reports. Name months to pick them.
- Script options: `status|draft|apply`, `--keep N`, `--month YYYY-MM`, `--max-months N`.
- Commit `digests/` and `archive/` afterwards. Session start suggests it at `E4_COMPACT_AT` files.
Examples: `/e4-compact`, `/e4-compact status`, `/e4-compact 2026-03 2026-04`,
`ai-memory.sh compact apply`.

### /e4-help [name]
Shows this reference. No name: the Commands and Hooks tables. A name: that section only.
`all`: everything. Terminal: `ai-memory.sh help [name]` (Windows: `Ai-Memory.ps1 help [name]`).
Examples: `/e4-help`, `/e4-help sync-base`, `/e4-help read_guard`, `/e4-help settings`.

## Hook details

### session_start.sh
SessionStart on startup, resume and clear. Regenerates `active-tasks.md`, then prints a compact
resume (~250 tokens): phase, health, task counts, the current task, and the TL;DR and next actions
of the newest saved session, plus the TL;DR and Still open of the newest digest. That output is
the resume, so the agent does not re-read memory. Suggests `/e4-compact` once `sessions/` holds
`E4_COMPACT_AT` files.
Flags a newest session that is only an auto-breadcrumb or an unfilled draft.

### session_end.sh
SessionEnd. If no session file was written, leaves `sessions/<date>-<time>-<branch>-auto.md` as a
breadcrumb. Then, in the background, archives completed tasks and refreshes the daily note in the
vault. Uses `AI_VAULT`, `AI_PROJECTS_ROOT`, `AI_MEMORY_PYDIR`.

### stop_reminder.sh
Stop. At most once per session, when there are uncommitted changes and no session file today, adds
a one-line nudge to run `/e4-end-session`. Soft by default; the script has a commented block that
makes it block instead.

### adr_nudge.py
Stop. Reads dependency names from changed manifests (package.json, *.csproj, go.mod,
requirements*.txt, pyproject.toml, Cargo.toml, pom.xml, docker-compose image lines and more). A
new name, with `decisions.md` unchanged, makes the agent offer to record an ADR (it never writes
one unasked). Once per dependency per session. Off: `E4_ADR_NUDGE=off`.

### context_nudge.py
UserPromptSubmit. Once per 80k-token band of context, suggests `/e4-end-session` then `/clear`;
when the prompt names a different `TASK-...` than the one in progress, suggests a checkpoint first.
Never blocks a prompt. Band size: `E4_CONTEXT_NUDGE_TOKENS`.

### read_guard.py
PreToolUse on Read, Grep and Glob. Denies lockfiles, minified files, `node_modules/`, `dist/`,
`build/`, `bin/`, `obj/`, `.git/`, the vault `Archive/`, session files other than the newest, and
files over 200 KB without `offset`/`limit`, and tells the agent what to do instead. Per project,
`e4-read-guard.txt` in the Claude settings folder adds globs, or re-allows with `!glob`.
Off: `E4_READ_GUARD=off`.

### guard-destructive-git.py
PreToolUse on Bash. Not wired by default: add the one line given in the `$comment` of the shipped
settings file. Blocks force-push, `reset --hard`, `clean -f`, `branch -D`, `rm -rf`, `git add` of a
secret file (`.env`, keys, certificates) and a commit whose staged files include one.

### commit_suggest.py
Stop. Not wired by default: add `python3 <hooks dir>/commit_suggest.py` to the Stop hooks. When
Claude changed files in this turn and they are uncommitted, it asks for one suggested Conventional
Commits message at the end of the reply. It never commits.

### e4.py
Not an event hook: the launcher every e4 slash command in Claude Code calls to run the e4 scripts. It finds them in
`AI_MEMORY_PYDIR`, then `AI_VAULT/automation/python`, then `~/AI-Vault/automation/python`, and
always exits 0, printing `e4: error: ...` on failure. A command answering
`e4: error: usage: e4.py <...>` without its name has an old copy: run `ai-memory.sh latest`.

### post-checkout
A git hook, so it works with any agent or none. Installed per clone by `/e4-sync-base hook on`
(respects `core.hooksPath`; never overwrites a hook that is not e4's). Syncs the base branch after
each branch switch; ignores file checkouts, clones and new worktrees; never fails the checkout.
Skip once: `E4_SYNC_BASE_SKIP=1 git switch <branch>`. Pause: `git config e4.syncOnCheckout false`.

## Settings

Environment variables (set in your shell profile):

| Variable | Default | Effect |
|---|---|---|
| `AI_VAULT` | `~/AI-Vault` | Where the e4 vault (this repo) lives |
| `AI_MEMORY_PYDIR` | `$AI_VAULT/automation/python` | Where the e4 scripts live |
| `AI_PROJECTS_ROOT` | `~/code` (wrappers) | Folder holding your repos (daily roll-up, dashboards, migrate) |
| `E4_READ_GUARD` | on | `off` disables `read_guard.py` |
| `E4_ADR_NUDGE` | on | `off` disables `adr_nudge.py` |
| `E4_CONTEXT_NUDGE_TOKENS` | 80000 | Context size per `context_nudge.py` nudge |
| `E4_BASE_BRANCH` | (auto) | Base branch for `/e4-sync-base` |
| `E4_BASE_REMOTE` | origin | Remote `/e4-sync-base` fetches from |
| `E4_SYNC_BASE_SKIP` | (unset) | `1` skips the post-checkout sync once |
| `E4_COMPACT_AT` | 40 | Session files before session start suggests `/e4-compact`; `0` = never |

Per-clone git config (`git config <key> <value>`):

| Key | Effect |
|---|---|
| `e4.baseBranch` | Base branch for `/e4-sync-base` (set with `/e4-sync-base set <branch>`) |
| `e4.baseRemote` | Remote to fetch the base from |
| `e4.syncStrategy` | `merge` (default) or `rebase` |
| `e4.syncOnCheckout` | `false` pauses the post-checkout hook |
| `e4.syncAutostash` | `true` lets the hook stash uncommitted changes around the sync |

## Scripts

Terminal entry points: `automation/bash/ai-memory.sh <cmd>` or
`automation/powershell/Ai-Memory.ps1 <cmd>` (Windows). Scripts are in `automation/python/`.

| Wrapper command | What it does |
|---|---|
| `daily` | Rolls today's session files into the vault's daily note |
| `dashboard <project>` | Rebuilds a project dashboard and the Projects index |
| `archive <project>` | Moves completed tasks to the vault `Archive/` |
| `sync` | Rebuilds the Projects index for every repo under `AI_PROJECTS_ROOT` |
| `doctor [project] [--fix\|--force]` | Health check: hook wiring and drift, settings JSON, CRLF hooks, LSP binaries |
| `migrate [project] [--dry-run]` | Renames a legacy `.ai-memory/` to `.e4-memory/` (no project: every repo) |
| `recall [--project P] <keywords>` | Same search as `/e4-recall` |
| `sync-base [status\|set-base B\|install-hook\|uninstall-hook]` | Same as `/e4-sync-base` |
| `latest [status] [--project P] [--take FILE] [--no-pull]` | Same as `/e4-latest` |
| `compact [status\|draft\|apply]` | Same bookkeeping as `/e4-compact` (the digests themselves need an agent) |
| `help [name]` | Prints this reference |

Other scripts: `init_project_memory.py <project> --name N` (what `/e4-init` runs),
`validate_memory.py --project <project> --agents` (read-only check of memory and agent wiring),
`generate_status.py --project <project>` (rebuild `active-tasks.md`),
`sync_agent_adapters.py [--check]` (regenerate the Claude commands from the skills).
