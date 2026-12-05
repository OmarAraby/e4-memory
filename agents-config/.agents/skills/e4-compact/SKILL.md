---
name: e4-compact
description: "[e4] Fold old .e4-memory/sessions/ files into one short digest per month with e4_compact.py, keeping decisions, open threads and gotchas, then archive the originals so memory stays small. Use when the user asks to compact, digest or shrink project memory, or when the session-start summary says sessions are piling up."
---

# e4-compact — Fold old sessions into monthly digests

User input: <!-- adapter:args -->what the user asked: nothing, `status`, or one or more months as `YYYY-MM`<!-- /adapter:args -->

Not the agent's own conversation compaction: this shrinks the **saved** memory on disk. The script
picks the months, writes the digest skeletons, prints the sessions and moves files. You only write
the summaries. Never delete a session file, and never move one yourself.

<!-- adapter:draft -->
If the user asked only for `status`, run `python3 "<scripts dir>/e4_compact.py" status --project .`.
Otherwise draft (add `--month YYYY-MM` for each month the user named):
```
python3 "<scripts dir>/e4_compact.py" draft --project .
```
where `<scripts dir>` is
<!-- adapter:scripts-dir -->`$AI_MEMORY_PYDIR` if set, else `$AI_VAULT/automation/python` if `AI_VAULT` is set, else `~/AI-Vault/automation/python` (read the variables with `echo "$AI_MEMORY_PYDIR" "$AI_VAULT"`; PowerShell: `$env:AI_MEMORY_PYDIR`, `$env:AI_VAULT`)<!-- /adapter:scripts-dir -->.
Quote the path (it may contain spaces); on Windows try `python` if `python3` is missing. If the
script isn't found, tell the user to set `AI_MEMORY_PYDIR` to `<e4 vault>/automation/python` and stop.
<!-- /adapter:draft -->

If the output starts with `e4: error`, or is a status report (`e4 compact: <N> session files ...`),
relay it in one or two lines and stop.

## 1. Write each digest from the printed sessions
The output has the project's current state, then one `# YYYY-MM: <digest path>` block per month
with that month's sessions already condensed. Work from that output only: do not open the session
files. For each digest path, replace every `<!-- e4:fill ... -->` placeholder in one edit:
- **TL;DR**: 2–3 lines on what the month achieved. Resume and recall read it first.
- **Outcomes**: what shipped or changed and still matters, one bullet each.
- **Decisions**: lasting choices and the reason, with `ADR-NNN` when one exists. Skip choices a
  later session reversed, or say "(later reversed)".
- **Gotchas**: traps, workarounds, environment quirks, lessons. These are the easiest to lose.
- **Still open**: threads unfinished at month end **and** not settled in the current state shown.
- Drop play-by-play, file lists, test runs, bugs fixed later the same month and plans that changed.
- Aim for 30 lines or fewer per month. Write `None` for an empty section.
- `[UPDATE]` block: fold only the new sessions into the existing text and delete the `merge` line.
Keep the front matter and the **Sources** list exactly as written.

## 2. Archive the originals — via the script
<!-- adapter:apply -->
```
python3 "<scripts dir>/e4_compact.py" apply --project .
```
<!-- /adapter:apply -->
It refuses a digest that still has a placeholder and moves the listed sessions to
`.e4-memory/archive/sessions/YYYY-MM/` (`git mv` when tracked). `e4-recall` still searches them.

## 3. Reply in two lines
`🗜️ Compacted <N> sessions into <digest paths> · originals in archive/sessions/`
then any months still ready for a later run, and remind the user to review and commit
`.e4-memory/digests/` and `.e4-memory/archive/`. Never commit, push or delete for this workflow.
