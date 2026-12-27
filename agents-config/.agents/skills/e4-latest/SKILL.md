---
name: e4-latest
description: "[e4] Update e4 itself in this project with e4_latest.py: pull the e4 vault's main, then refresh the installed e4 commands, hooks, skills and contract files, keeping any the user edited and never touching .e4-memory/. Use when the user asks to update e4, get the latest e4 version, or an e4 command is missing or old here. Not for updating the project's own branch (that is e4-sync-base)."
---

# e4-latest — Update e4 in this project

User input: <!-- adapter:args -->what the user asked: nothing, `status`, or `take <file>...`<!-- /adapter:args -->

<!-- adapter:latest -->
Let the script do everything — never pull the vault or copy e4 files yourself. Pass the user's
words as one quoted argument after `--`:
```
python3 "<scripts dir>/e4_latest.py" words --project . -- "<the user's words>"
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
<!-- /adapter:latest -->

What the words mean: nothing → pull the vault and update; `status` → only report what would change;
`take <file>...` → also replace these files the user had edited (each is backed up first).

Your job — relay the result briefly:
- `e4: error` or `blocked` → show it with the fix it prints, and stop. Don't run the fix unasked.
- `changed` → say what was updated or added, and list the new e4 commits it printed (at most five).
  Suggest reviewing and committing the changes in the project. If the settings file changed,
  say it takes effect in the next session.
- `kept` → name these files: they have the user's own edits, so the new version was not applied.
  Offer `take <file>`, or to merge the new version into theirs. Do neither unless they say yes.
- `warning: could not fetch` → mention that it used the last fetched copy (offline or no access).
- Nothing changed → say e4 is already the latest here.

Never commit, push or edit `.e4-memory/` for this workflow.
