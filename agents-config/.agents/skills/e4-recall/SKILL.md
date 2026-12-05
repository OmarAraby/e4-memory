---
name: e4-recall
description: "[e4] Search past sessions, ADRs and tasks in .e4-memory/ by keyword with e4_recall.py and read only the matching lines. Use when the user asks what was done, decided or tried before, or before re-deciding something memory may already cover."
---

# e4-recall — Search project memory instead of loading it

User input: <!-- adapter:args -->the keywords the user gave with this request<!-- /adapter:args -->

<!-- adapter:search -->
Search with the script — never by opening every session, ADR or task file. `e4_recall.py` ranks
one result per session file, ADR section of `decisions.md` and task file, and prints each with
`path:line` and its best matching lines. Run, passing the keywords as one quoted argument after `--`:
```
python3 "<scripts dir>/e4_recall.py" --project . -- "<keywords>"
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
Add `--in sessions`, `--in digests`, `--in adrs` or `--in tasks` to narrow it, `--limit N` for more
results. Sessions include the ones `e4-compact` archived under `archive/sessions/`; `digests` are
its monthly summaries.
<!-- /adapter:search -->

Query syntax: plain words (a word also matches longer words it starts, so `auth` finds
`authentication`), `"exact phrase"`, and `-word` to drop results containing it.

Your job:
- If the output starts with `e4: error`, show it to the user and stop.
- If it says `no matches`, say so in one line and suggest shorter or different keywords. Do **not**
  fall back to reading the whole memory folder.
- Otherwise the snippets are usually enough. Open a file only when a snippet doesn't answer the
  question, and then read only around the reported `path:line` (an ADR section or ~40 lines), not
  the whole file. Read at most three results.

Reply with the answer, citing each source as `path:line`. Never present a memory note as current
fact without saying when it was written (the session file name or ADR date gives it).
