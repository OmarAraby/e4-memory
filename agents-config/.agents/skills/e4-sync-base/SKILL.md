---
name: e4-sync-base
description: "[e4] Pull the latest base branch (main, master, develop or the project's configured one) into the current branch with e4_sync_base.py: fetch, then merge (or rebase), never losing uncommitted work. Can install a git hook that does it on every branch switch. Use when the user switches branches, asks to update or catch a branch up with main/master/develop, or to change the base branch."
---

# e4-sync-base — Keep the branch up to date with its base branch

User input: <!-- adapter:args -->what the user asked: nothing, a base branch name, `rebase`, `autostash`, `status`, `set <branch> [merge|rebase]`, or `hook on|off`<!-- /adapter:args -->

<!-- adapter:sync -->
Let the script do every git step — never run the fetch, merge or rebase yourself. Pass the user's
words as one quoted argument after `--`:
```
python3 "<scripts dir>/e4_sync_base.py" words --project . -- "<the user's words>"
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
<!-- /adapter:sync -->

What the words mean: nothing → update from the base branch; a branch name → use it as the base
this once; `rebase` / `merge` → strategy this once; `autostash` → stash uncommitted changes around
the update; `status` → show base, strategy, hook and how far behind; `set <branch> [merge|rebase]`
→ remember the base for this clone (`git config e4.baseBranch`); `hook on` / `hook off` → install
or remove the git `post-checkout` hook that runs this after every branch switch.

The base is, first match: the branch given, `$E4_BASE_BRANCH`, `git config e4.baseBranch`, the
remote's default branch (`origin/HEAD`), then `main`, `master`, `develop`. Merge is the default; a
rebase is only done when the branch has no pushed commits.

Your job — relay the result in one or two lines:
- `e4: error` → show it and stop.
- `merged` / `rebased` / `fast-forwarded` / `already has everything` → say so and list the incoming
  commit subjects it printed (at most five).
- `blocked - uncommitted changes` → say so and offer: commit them, or rerun with `autostash`.
- `blocked - ... conflicts` → the script already aborted; the branch is unchanged. List the files
  and offer to run the printed `git merge`/`git rebase` and resolve the conflicts with the user.
  Don't start it unless they say yes.
- `warning: could not fetch` → mention that it used the last fetched copy (offline or no access).

Never push, force-push, reset or delete anything for this workflow.
