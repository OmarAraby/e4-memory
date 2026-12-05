# CLAUDE.md

@AGENTS.md

> If the `AGENTS.md` contract is not in your context, read `AGENTS.md` at the repository root
> before doing anything else (Claude Code skips the import above when launched from a subdirectory).

## Claude Code specifics
- The `e4-*` skills are the `/e4:*` commands here: `/e4:resume [full]`, `/e4:new-task`,
  `/e4:end-session`, `/e4:pr [create]`, `/e4:recall <keywords>`, `/e4:help`.
- The SessionStart hook injects the memory summary (Section 1's "injected summary").
- Context nudge, or switching tasks → `/e4:end-session`, then `/clear`.
