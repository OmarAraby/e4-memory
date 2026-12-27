# Implementing Custom Commands & Hooks

How to wire `/e4:init`, `/e4:end-session`, and automatic session hooks into Claude Code. Verified against the current Claude Code docs (slash commands + hooks reference).

> The `/e4:*` command files are **generated** from the agent-neutral skills in
> `agents-config/.agents/skills/` plus `claude-config/overlays/` — edit those and run
> `python automation/python/sync_agent_adapters.py`. Other agents (Copilot, Cursor) use the skills
> directly; see [`agent-setup.md`](agent-setup.md).

---

## The key concept: commands vs hooks

Your goal — *"instead of relying on Claude to remember, it just does it"* — is solved by **two different mechanisms** working together. Understanding the split is the whole game:

| | **Slash command** (`.claude/commands/*.md`) | **Hook** (`settings.json`) |
|---|---|---|
| Trigger | You **type** `/e4:end-session` | Fires **automatically** on a lifecycle event |
| What runs | Instructions sent to **Claude** (the model acts) | A **script** you provide |
| Can write an intelligent summary? | ✅ Yes — Claude has the session context | ❌ No — it's just a script; at SessionEnd the model is already done |
| Best for | Producing **content** (the summary, the updates) | **Mechanical** guarantees + auto-loading context |

**The honest limitation:** a `SessionEnd` hook *cannot* make Claude write a session summary, because the session is ending and the model won't generate anything more. So:

- **Content that needs intelligence** → a command (`/e4:end-session`). The model writes the summary.
- **Guarantees that don't need intelligence** → hooks. Auto-load memory at start; drop a breadcrumb if you forgot to log; archive done tasks; refresh the daily roll-up.
- **The "remembering" itself** → the **SessionStart hook** (auto-injects memory every session, zero reliance on the model) plus an optional **Stop hook** (nudges Claude to run `/e4:end-session` when work happened but wasn't logged).

This combination is why you stop depending on Claude's discretion: memory is loaded mechanically, and the one human step left (`/e4:end-session`) is both reminded automatically *and* backstopped by a breadcrumb if skipped.

---

## How custom slash commands work

A command is just a markdown file. **The filename becomes the command name**, and a subdirectory becomes a namespace — `commands/e4/init.md` → `/e4:init`. (e4 namespaces its commands so they can't collide with Claude Code's own `/resume`.) The file's body becomes a prompt sent to Claude when you invoke it.

**Locations:**
- `.claude/commands/` — project-scoped, commit to git, shared with the team.
- `~/.claude/commands/` — personal, available in every project.

**Optional YAML frontmatter** (between `---` fences at the top):
- `description:` — shown in the `/` picker and `/help`.
- `argument-hint:` — placeholder text showing expected input.
- `allowed-tools:` — restricts which tools the command may use, e.g. `Bash(git diff:*), Read, Edit`. Narrow = safer.
- `model:` — the model for the rest of that turn: an alias (`sonnet`, `haiku`, `opus`), a full model ID, or `inherit`.

**Which model each e4 command uses.** The bookkeeping now happens in scripts, so most commands pin
cheaper models: `/e4:end-session`, `/e4:resume` and `/e4:pr` → `sonnet` (they summarise),
`/e4:recall`, `/e4:sync-base`, `/e4:latest`, `/e4:help` and `/e4:init` → `haiku` (mechanical). `/e4:new-task` has no pin: it writes the goal and plan, so it runs on your session model. The pin lasts only for that turn; your next prompt is back on the
session model. To override:
- per command: edit its `model:` line — another alias, a full ID such as `claude-opus-5-5`, or
  `inherit` to always use the session model;
- globally: `ANTHROPIC_DEFAULT_SONNET_MODEL` / `ANTHROPIC_DEFAULT_HAIKU_MODEL` remap what the aliases resolve to;
- an organisation `availableModels` allowlist that excludes the pinned model makes Claude Code ignore
  the pin and stay on the session model.

> Verified on Claude Code 2.1.312: in headless `claude -p` runs the command is invoked through the
> Skill tool and the pin is **not** applied (the session model answers). The docs say it applies in
> interactive sessions; check with your transcript's `message.model` after running a command.
- `disable-model-invocation:` — if `true`, only you can trigger it (Claude won't auto-run it).

**Body placeholders:**
- `$ARGUMENTS` — everything you type after the command.
- `$1`, `$2`, … — positional arguments.
- `@path/to/file` — injects that file's contents.
- `` !`some command` `` — runs the shell command at invocation time and embeds its output (the command must be permitted by `allowed-tools`). This is how `/e4:end-session` pulls live `git status`/`git diff` before writing.

### Commands that run scripts: `.claude/hooks/e4.py`

The bookkeeping commands embed a script's output with a fenced `` ```! `` block. Three behaviours of
Claude Code (checked on 2.1.312) shape how that block is written — keep them in mind when adding one:

1. **`$ARGUMENTS` is pasted into the shell text before bash parses it.** `"$ARGUMENTS"` in a `!` line
   lets quotes, backticks and `$(...)` in user input execute. e4 passes arguments through a quoted
   heredoc instead (`<<'E4_ARGS'`), and the launcher substitutes that stdin text for a `-` argument.
2. **Shell variables are rejected by the permission check** (`$AI_MEMORY_PYDIR/...`, `${X:-y}`), so
   commands call the fixed project-relative launcher `.claude/hooks/e4.py`, which finds the scripts
   (`$AI_MEMORY_PYDIR` → `$AI_VAULT/automation/python` → `~/AI-Vault/automation/python` → `./scripts`).
3. **A non-zero exit aborts the whole command.** The launcher always exits 0 and prints failures as
   `e4: error: ...` on stdout, which the command tells the model to relay.

`/e4:init` installs `e4.py` with the other hook files. If a command fails with "Shell command failed",
the project is missing `.claude/hooks/e4.py` — run `/e4:init` (it only adds missing files).
`/e4:init` never overwrites an existing `e4.py`, so a project set up before `/e4:pr`, `/e4:recall` or `/e4:sync-base` existed answers
`e4: error: usage: e4.py <task|session|status...>` without the new name. Update everything
e4 installed there with `python automation/python/e4_latest.py --project <repo>` (what `/e4:latest` runs;
use it from a terminal the first time, because an old launcher doesn't know that name either).

> Note: older guides show a `/project:command` prefix. Current Claude Code uses the bare `/command` form (filename → name). Subdirectories namespace commands (e.g. `commands/mem/save.md` → `/mem:save`).

---

## How hooks work

Hooks live in **`settings.json`** under a top-level `hooks` key — at `.claude/settings.json` (project) or `~/.claude/settings.json` (global). Each event maps to handlers; a command handler receives event JSON on **stdin** and can return output.

The events this system uses:

- **`SessionStart`** — fires on `startup`, `resume`, and `clear`. **Its stdout is injected into Claude's context.** This is the auto-load mechanism. Keep it fast.
- **`SessionEnd`** — fires when the session closes (`clear|resume|logout|prompt_input_exit`). Receives `session_id`, `reason`, `transcript_path`. Runs a script only — *cannot* prompt the model. Used as a mechanical safety net.
- **`Stop`** — fires when Claude finishes a response (once per turn). Can inject `additionalContext` (a nudge) or even block to force continuation. Used for the optional gentle reminder.

- **`UserPromptSubmit`** — fires on every prompt (no matcher). Input adds `prompt`; plain stdout or `hookSpecificOutput.additionalContext` is added to context; exit 2 would block the prompt (e4 never does). Used by `context_nudge.py`.
- **`PreToolUse`** — fires before a tool call; matcher is the tool name (`Read|Grep|Glob`). Input has `tool_name` and `tool_input` (Read: `file_path`, `offset`, `limit`; Grep/Glob: `pattern`, `path`). Printing `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "..."}}` blocks the call and shows Claude the reason. Used by `read_guard.py`.

Hook output added to context is capped at 10,000 characters; `timeout` is in seconds.

Config shape:
```json
{
  "hooks": {
    "SessionStart": [
      { "matcher": "startup|resume|clear",
        "hooks": [ { "type": "command", "command": "cd \"$CLAUDE_PROJECT_DIR\" && bash .claude/hooks/session_start.sh", "timeout": 30 } ] }
    ],
    "SessionEnd": [
      { "hooks": [ { "type": "command", "command": "cd \"$CLAUDE_PROJECT_DIR\" && bash .claude/hooks/session_end.sh", "timeout": 60 } ] }
    ],
    "Stop": [
      { "hooks": [ { "type": "command", "command": "cd \"$CLAUDE_PROJECT_DIR\" && bash .claude/hooks/stop_reminder.sh", "timeout": 15 },
                   { "type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/adr_nudge.py\"", "timeout": 15 } ] }
    ]
  }
}
```

**Paths:** hooks run in Claude's current working directory, which can be a subfolder. `$CLAUDE_PROJECT_DIR` keeps them working there; a plain `.claude/hooks/...` path does not (`/e4:latest` rewrites old ones).

**Critical gotcha — timeouts:** if a hook runs longer than its timeout you get `Hook cancelled`. Keep hooks quick; push slow work into a backgrounded subshell that returns immediately:
```bash
( slow_command ) >/dev/null 2>&1 &
exit 0
```
The provided `session_end.sh` does exactly this for archiving and the daily roll-up.

---

## Installation (step by step)

Assuming the package is unzipped and your global vault is at `~/AI-Vault`:

```bash
# 1. Per project: copy the .claude config into the repo
cp -r ai-memory-system/claude-config/.claude  /path/to/your/project/.claude

# 2. Make the hook scripts executable
chmod +x /path/to/your/project/.claude/hooks/*.sh

# 3. Point the hooks at your Python automation (used by session_end.sh).
#    Either export these in your shell profile, or edit the script defaults:
export AI_VAULT="$HOME/AI-Vault"
export AI_MEMORY_PYDIR="$HOME/AI-Vault/automation/python"
export AI_PROJECTS_ROOT="$HOME/code"

# 4. (Optional) make the commands available in ALL projects instead of one:
cp -r ai-memory-system/claude-config/.claude/commands/e4  ~/.claude/commands/e4

# 5. Open the project in Claude Code.
#    - SessionStart hook auto-injects memory (you'll see it summarize on open).
#    - Type /e4:init once if .e4-memory/ doesn't exist yet.
#    - Work normally.
#    - Type /e4:end-session to save (or get nudged by the Stop hook).
```

**Windows:** either install Git Bash and keep the `bash .claude/hooks/*.sh` commands, or translate the hooks to PowerShell and change the `command` fields to `powershell -File .claude/hooks/SessionStart.ps1`. The `/e4:*` commands call `python3 .claude/hooks/e4.py`, so `python3` must be on PATH for them too.

---

## What each piece does in practice

**`/e4:init [name]`** — checks for existing `.e4-memory/` (won't clobber), runs the bundled initializer if present or scaffolds the files itself, installs `CLAUDE.md`, and prints next steps. One command, full setup.

**`/e4:end-session [note]`** — the workhorse, split so the model only does judgment. `e4_session.py draft` collects the facts (time, branch, `git status`, changed file *names* — never diff contents — and commits since the last session file) and writes a **new file** `.e4-memory/sessions/YYYY-MM-DD-HHMMSS-<branch>.md` with `<!-- e4:fill ... -->` placeholders for TL;DR, Did, Decisions, State, Blockers, Next actions and two checkpoint fields. The model fills that one contiguous block in a single edit, runs `e4_task.py set-status` for tasks whose state changed, and touches `progress.md` / `decisions.md` only if Phase/Health/a Milestone changed or a lasting decision was made. It replies with one line: the file path and the first next action. An unfilled draft is still "incomplete" to the hooks (they ignore a TL;DR that is the `e4:fill TL;DR` placeholder), and re-running the draft refreshes it in place.

**`/e4:resume [full]`** — posts a Resume Summary. If the SessionStart summary is already in context it reads **no files** and summarises from that; it reads the memory files in order only when the injected summary is missing (hooks not installed) or you pass `full`.

**`/e4:new-task <title> [-- detail]`** — `e4_task.py` allocates a timestamp-based ID (`TASK-<YYYYMMDD-HHMMSS>-<slug>`, never a sequential counter, so parallel branches can't collide), writes the task file, and regenerates `active-tasks.md` — no model tokens. The model then fills in Goal, Context, Acceptance Criteria, Implementation Plan and Files Likely Affected from the title, the optional ` -- detail` and the conversation, and asks one question only if the title is too vague. Status changes go through `e4_task.py set-status <id> <status> [--note]`, which also logs a dated checkpoint line.

**`/e4:pr [create] [note]`** — writes the pull-request description from git and memory. `e4_pr.py facts` collects everything mechanical: the base branch (`origin/HEAD`, then `main`/`master`), commits since the branch point (trailers stripped), the size with generated files (lockfiles, migrations, snapshots) excluded and flagged if over the ~400-line guideline, files grouped by kind, ADRs added to `decisions.md`, `BREAKING` markers, tasks referenced by branch name, commits or session files (with their acceptance criteria), the TL;DR and `test_status` of session files on the branch, uncommitted changes, push state and any existing PR. The model writes only What / Why / Testing / Docs (plus Size, Breaking changes and Tasks when they apply) to `.git/e4/PR_BODY.md`, never invents test results, and flags gaps such as code without test changes. By default it only **drafts** and shows the text; `/e4:pr create` pushes the branch if needed and runs `gh pr create`, or `gh pr edit` when an open PR already exists. It never force-pushes or merges. Works in repos without `.e4-memory/` (memory sections are omitted).

**`/e4:recall <keywords>`** — searches memory instead of loading it. `e4_recall.py` splits `.e4-memory/` (or a legacy `.ai-memory/`) into one unit per session file (including those `/e4:compact` archived under `archive/sessions/`), per monthly digest in `digests/`, per `## ADR-…` section of `decisions.md`, per task file and per entry of a legacy `session-log.md`, ranks them (BM25-style term weighting, a bonus for hits in the TL;DR / ADR title / task title and for matching every term, newest first on ties) and prints the top 8 with `path:line` and their two best lines. A word also matches longer words it starts (`auth` → `authentication`); `"exact phrase"` must appear, `-word` drops results containing it; `--in sessions|adrs|tasks` and `--limit N` narrow it. YAML front matter is not searched, so `status:` or `id:` keys don't match every file. The model answers from the snippets and opens at most three results around the reported line. Read-only; never writes to memory.

**`/e4:sync-base [branch] [rebase|autostash] | status | set <branch> [merge|rebase] | hook on|off`** — keeps the current branch up to date with the project's base branch. `e4_sync_base.py` picks the base (first match: the branch given, `$E4_BASE_BRANCH`, `git config e4.baseBranch`, the remote's default branch `origin/HEAD`, then `main` / `master` / `develop`), fetches it, fast-forwards the local base branch when git allows it, and **merges** it into the current branch (on the base branch itself: fast-forward only). `rebase` (or `git config e4.syncStrategy rebase`) rebases instead, but only while the branch has no pushed commits; otherwise it merges, so nothing ever needs a force-push. It never loses work: uncommitted changes block it unless you pass `autostash`, a conflict is aborted at once so the branch is exactly as before (the conflicting files are listed and the model offers to merge and resolve with you), a detached HEAD or a merge/rebase in progress is skipped, and an offline fetch falls back to the last fetched copy. `set <branch>` stores the base for this clone (`git config e4.baseBranch`).

**Auto-sync on branch switch (opt-in, per clone).** `/e4:sync-base hook on` (or `e4_sync_base.py install-hook`) writes a git `post-checkout` hook (respects `core.hooksPath`) that runs the same sync after every branch switch, including `git switch`, `git checkout <branch>` and IDE branch pickers, so it works with any agent or none. It ignores file checkouts, clones and new worktrees, never fails the checkout, and refuses to overwrite a `post-checkout` hook that isn't e4's (it prints the line to add instead). Skip once with `E4_SYNC_BASE_SKIP=1 git switch <branch>`, pause with `git config e4.syncOnCheckout false`, let it stash uncommitted changes with `git config e4.syncAutostash true`, remove with `hook off`. It is a git hook rather than a Claude Code hook because Claude Code has no branch-switch event, and git's runs no matter who switches.

**`/e4:latest [status | take <file>...]`** — updates e4 itself in the current project (for the project's own base branch use `/e4:sync-base`). `e4_latest.py` fast-forwards the vault to `origin/main` (it stops if the vault is on another branch or has diverged; offline it uses the last fetched copy), then refreshes the installed copies: `/e4:*` commands and hooks (in the project, and in `~/.claude` if you installed them there), `.agents/skills/e4-*`, `AGENTS.md`, `CLAUDE.md` and the Copilot pointer. New commands, skills and default hooks are added next to the ones already installed, and a newly added hook is wired in `.claude/settings.json`; one you unwired yourself stays unwired. Old relative hook commands in that file are rewritten to use `$CLAUDE_PROJECT_DIR`. **Your edits are safe:** a file is replaced only if its content is exactly a version found in the vault's git history. Any other file is kept and listed; `take <file>` replaces it after backing it up to `~/.claude/e4-backups/`. `.e4-memory/` is never touched. `status` only reports. Nothing is committed: review the diff in the project and commit it.

**`/e4:compact [status] [YYYY-MM ...]`** — keeps saved memory small as a project grows (this is not Claude's own `/compact`, which shrinks the current conversation). `sessions/` gets one file per session forever; compaction folds whole older months into one short digest each, `digests/YYYY-MM.md`, keeping the TL;DR, outcomes, decisions, gotchas and what was still open, and dropping play-by-play, file lists and items a later session settled. `e4_compact.py` does the bookkeeping: a month is ready when it is before the current month and holds none of the newest 10 session files (`--keep N`), so the files resume and the hooks read are never touched. `draft` writes the digest skeletons with `<!-- e4:fill -->` placeholders and prints the month's sessions already condensed (plus the current tasks and newest session, to judge what is outdated), so the model summarises from one output instead of opening every file; at most 3 months per run (`--max-months`). The model (pinned to `sonnet`) fills the placeholders, then `apply` moves the sessions each finished digest lists to `archive/sessions/YYYY-MM/` (`git mv` when tracked). It refuses a digest that still has a placeholder and never moves the newest session. Originals are archived, never deleted, so `/e4:recall` still finds the details. Runs on demand; `session_start.sh` suggests it once `sessions/` holds 40 files (`E4_COMPACT_AT`, `0` = off). Review and commit `digests/` and `archive/` afterwards.

**`/e4:help [name | settings | scripts | all]`** — the reference for everything e4 ships: a table of the commands (what each does, when to reach for it), a table of the hooks (event, what it does, on or off by default, including the git `post-checkout` hook), then per-command usage with options and examples, per-hook details, the `E4_*` / `AI_*` environment variables and `e4.*` git config keys, and the wrapper subcommands. With no name it shows only the two tables; a name (`sync-base`, `/e4:pr`, `read_guard.py`, `settings`) shows that section. The text is static and hand-written in `agents-config/.agents/skills/e4-help/SKILL.md` (so Copilot and Cursor get it as the `e4-help` skill); the command runs no script and is pinned to `haiku`. In a terminal, `ai-memory.sh help [name]` / `Ai-Memory.ps1 help [name]` prints the same file through `e4_help.py`. `tests/test_e4_help.py` fails CI when a skill, a hook file, a wired hook, a wrapper subcommand or an `E4_*` / `e4.*` switch is missing from it, so a new feature can't ship undocumented.

**`session_start.sh`** (hook) — every session, regenerates `active-tasks.md` from `tasks/*.md`, then prints a compact resume (~250 tokens on a typical project): Phase/Health/task counts (≤4 lines), the current task (≤5 lines), and only the **TL;DR + Next actions** of the newest *saved* session, plus the TL;DR and Still open of the newest `/e4:compact` digest when there is one. This output **is** the resume — the contract tells Claude to open individual memory files only when the task needs them. If the newest session is an auto-breadcrumb or an unfilled draft, it adds one line saying so; Claude backfills it only if you ask (no unprompted git archaeology).

**`session_end.sh`** (hook) — if you forgot `/e4:end-session`, writes a dated breadcrumb file to `sessions/` so the session is never *completely* unrecorded, then (backgrounded) archives completed tasks and regenerates the daily summary.

**`context_nudge.py`** (hook, `UserPromptSubmit`) — long sessions that drift across tasks were most of the token bill, because every turn re-sends all earlier context. On each prompt this reads the **tail** of the transcript (the latest main-thread assistant `usage`: input + cache-read + cache-creation tokens; falls back to file size ÷ 4) and, once per 80k-token band (`E4_CONTEXT_NUDGE_TOKENS` to change), adds one line suggesting `/e4:end-session` then `/clear`. If the prompt names a `TASK-YYYYMMDD-HHMMSS` that isn't the in-progress task, it adds one line suggesting a checkpoint + `/clear` before switching (once per task per session). State lives in the OS temp dir keyed by session id. It never blocks a prompt: any error exits 0 silently. `UserPromptSubmit` takes no matcher, so it runs on every prompt (~0.1 s).

**`read_guard.py`** (hook, `PreToolUse` on `Read|Grep|Glob`) — denies reads that burn context for nothing, with a reason that tells the model how to proceed: lockfiles (Grep them instead), minified files, `node_modules/`, `dist/`, `build/`, `bin/`, `obj/`, `.git/`, the vault `Archive/`, `.e4-memory/sessions/` files other than the newest, and any file over 200 KB unless `offset`/`limit` is given. Grep/Glob are denied only when aimed at one of those directories. Patterns are an editable list at the top of the script; per project, `.claude/e4-read-guard.txt` adds globs (one per line) or re-allows with `!glob` (e.g. `!bin/**`). `E4_READ_GUARD=off` disables it; any error allows the read.

The `PreToolUse` block in `settings.json` keeps one entry per line, so enabling `guard-destructive-git.py` later is a one-line addition (the exact line is in the file's `$comment`).

**`stop_reminder.sh`** (hook, optional) — once per session, if there are uncommitted changes and no session file logged today, injects a one-line nudge to run `/e4:end-session`. Soft by default; a commented block shows how to make it hard-block instead (subject to the Stop-hook block cap that prevents loops).

**`adr_nudge.py`** (hook, `Stop`) — the coding standards require an ADR when a change introduces a new library, datastore or project reference, and nothing checked that. At the end of a reply it diffs the working tree against `HEAD` and reads dependency *names* from the changed manifests: `package.json`, `composer.json`, `*.csproj` / `*.fsproj` (`PackageReference` and `ProjectReference`), `Directory.Packages.props`, `packages.config`, `go.mod` (`// indirect` ignored), `requirements*.txt`, `pyproject.toml`, `Cargo.toml`, `Gemfile`, `build.gradle*`, `pom.xml`, and `image:` lines in `docker-compose*.yml` / `compose*.yml`. A name counts as new only if it was added and not removed, so **version bumps stay silent**. If something new appears and `.e4-memory/decisions.md` is unchanged, it blocks the stop once and asks Claude to end with one line offering to record an ADR — Claude must not write it unless you agree. Each dependency is mentioned once per session. Silent without `.e4-memory/`, when `decisions.md` is already modified, or with `E4_ADR_NUDGE=off`; any error exits 0. Several Stop hooks may block on the same reply (e.g. with a commit-suggestion hook); Claude answers them together. Tests: `python automation/python/test_adr_nudge.py`.

---

## Recommended workflow with all of this on

1. **Open project** → SessionStart hook loads memory; Claude greets you with where you left off.
2. **Work** → normal coding. (PostToolUse formatting/lint hooks can be added if you like.)
3. **Wrap up** → type `/e4:end-session`. If you forget and just close, the Stop hook reminds you mid-session, and the SessionEnd hook leaves a breadcrumb as last resort.
4. **Next session** → instant resume, because step 2/3 of the previous one populated memory.

The result: the *mechanical* parts never depend on Claude remembering (hooks handle them), and the *intelligent* part (`/e4:end-session`) is reminded and backstopped — so in practice it always gets done.
