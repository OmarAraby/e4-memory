---
name: e4-pr
description: "[e4] Write a pull-request description from the branch's commits and .e4-memory/ (tasks, ADRs, session TL;DRs) with e4_pr.py; with create, push and open or update the PR. Use when the user asks to write, draft, open or update a PR."
---

# e4-pr — Pull-request description from memory

<!-- adapter:facts -->
First let the script collect every fact (base, size, commits, files by kind, ADRs, tasks, session
TL;DRs, push and PR state) — never assemble those yourself:
```
python3 "<scripts dir>/e4_pr.py" facts --note "<the user's note; a leading word create selects create mode>"
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
<!-- /adapter:facts -->

If that output starts with `e4: error`, show it to the user and stop.

## 1. Write the description to the `Body file:` path — one Write
Use **only** those facts and this conversation. Never invent test results, numbers, or tickets.

```markdown
## What
- 2–5 bullets: the change as a reviewer sees it, grouped by theme (not one bullet per commit).

## Why
1–3 sentences: the problem this solves (task Goal, commit bodies, session TL;DRs, user note).

## Size                      ← only when the facts say OVER the guideline
+A / −D across N files. Why it isn't split; suggest reviewing commit by commit.

## Testing
What was actually run and its result (session `test_status`, commit bodies, this conversation).
"Not run" if there is no evidence. Name the test files added or changed.

## Docs
README / CHANGELOG / ADR / API-doc changes from the facts, or "None needed".

## Breaking changes          ← only if any; each line starts with `BREAKING:`

## Tasks                     ← only if any
- TASK-id — title (status). Mark an acceptance criterion met only with evidence.
```

**Title**: Conventional Commits, `type(scope): subject`, ≤ 72 characters, no backticks or `$`.
A single-commit branch reuses that commit's subject.

**Flag, don't fix** (one line each, at the end of your reply): code changed but `Tests changed: NO`;
a new dependency file changed with no ADR added; setup or env-var changes with `README changed: no`;
the uncommitted-changes warning.

## 2. Act on `Mode:`
- **draft** (default): reply with the title and the body exactly as written, then
  `Run /e4-pr create to push and open it.` Do nothing else.
- **create** — the user asked for this, so:
  1. If `Pushed:` says `no upstream yet` or local commits are not pushed:
     `git push -u origin <branch>`.
  2. `Existing PR: none` → `gh pr create --base <base without origin/> --head <branch> --title "<title>" --body-file "<body file>"`.
     An **open** PR → `gh pr edit <number> --title "<title>" --body-file "<body file>"` (update; never open a duplicate).
     A merged or closed PR → stop and tell the user.
  3. Reply with one line: `✅ PR #<n> → <url>`, then the flags.

Never force-push, merge, or push to the base branch.
