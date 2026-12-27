# e4 — contributors

The `/e4:*` command namespace is the persistent-memory tooling for this project.
The namespace itself is the signature: when you type `/e4:` you know whose system you're using.

If you extend or fix these commands, **sign your work** — add a line below.

| Handle | Name | Role | Since |
|--------|------|------|-------|
| e4 | Omar Araby | Creator / maintainer | 2026-06 |

## Commands in this namespace
- `/e4:init` — scaffold `.e4-memory/` + CLAUDE.md for a project
- `/e4:resume` — re-read memory and post a Resume Summary
- `/e4:new-task` — create a tracked task file
- `/e4:end-session` — persist the session to memory (the workhorse)
- `/e4:pr` — write (and optionally open) the PR description from commits + memory
- `/e4:recall` — keyword search over past sessions, ADRs and tasks
- `/e4:sync-base` — pull the latest base branch into the current branch (optional hook on every switch)
- `/e4:latest` — update e4 itself in a project: pull the vault, refresh installed files, keep local edits
- `/e4:compact` — fold older months of session files into short digests and archive the originals
- `/e4:help` — the reference for every command, hook, setting and script (`/e4:help <name>` for one)

## How to add yourself
1. Add a row to the table above with your handle, name, role, and the month you joined.
2. Keep the command behavior consistent with the existing files; update this list if you add a command.
3. Document a new command, hook, setting or wrapper subcommand in `agents-config/.agents/skills/e4-help/SKILL.md`
   (`tests/test_e4_help.py` fails until you do).
