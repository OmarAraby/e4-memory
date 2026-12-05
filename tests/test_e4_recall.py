"""Tests for e4_recall.py (keyword search over sessions, ADRs and tasks) and its launcher entry."""
from __future__ import annotations
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _util import ROOT, PYDIR, run_script

import e4_recall as recall  # noqa: E402  (PYDIR is put on sys.path by _util)

LAUNCHER = ROOT / "claude-config" / ".claude" / "hooks" / "e4.py"

DECISIONS = """---
tags: [decisions]
---
# Architecture Decisions Log

## Index
| ID | Title | Status |
|----|-------|--------|
| ADR-001 | Use PostgreSQL | accepted |

---

## ADR-001: Use PostgreSQL for persistence
**Status**: accepted
**Context**: We need relational storage with JSON columns.
**Decision**: We will use PostgreSQL 16.

---

## ADR-002: JWT authentication for the API
**Status**: accepted
**Decision**: Stateless JWT access tokens; refresh via httpOnly cookie.

---

<!--
## ADR-NNN: template comment that must not become a result
-->
"""

TASK = """---
id: TASK-20261101-100000-add-authentication
title: "Add authentication"
status: in-progress
priority: high
---
# Add authentication
## Goal
Users log in with email and password and get a JWT.
"""


def write(root: Path, rel: str, text: str, newline: str = "\n") -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline=newline)
    return p


class RecallTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self._tmp.name)
        self.mem = self.proj / ".e4-memory"
        write(self.proj, ".e4-memory/decisions.md", DECISIONS)
        write(self.proj, ".e4-memory/tasks/TASK-20261101-100000-add-authentication.md", TASK)
        write(self.proj, ".e4-memory/sessions/README.md", "# Sessions\nauthentication readme\n")
        write(self.proj, ".e4-memory/sessions/2026-11-01-100000-main.md",
              "---\ntype: session\n---\n## Session\n**TL;DR**: Added the login endpoint with JWT.\n"
              "**Did**: wired auth middleware; fixed the set-status bug.\n")
        write(self.proj, ".e4-memory/sessions/2026-11-05-120000-main.md",
              "## Session\n**TL;DR**: <!-- e4:fill TL;DR -->\n**Did**: migrated the database to postgres.\n")

    def tearDown(self):
        self._tmp.cleanup()

    def search(self, query: str, **kw) -> tuple[int, str]:
        return recall.search(self.proj, query, **kw)

    def results(self, out: str) -> list[str]:
        return [line for line in out.splitlines() if line.startswith("[")]

    # --- query parsing ---------------------------------------------------------------------

    def test_parseQuery_splitsTermsPhrasesAndExclusions(self):
        q = recall.parse_query('JWT the Auth "refresh via" -Postgres a')
        self.assertEqual(q.terms, ["jwt", "auth", "refresh", "via"])
        self.assertEqual(q.phrases, ["refresh via"])
        self.assertEqual(q.excluded, ["postgres"])

    def test_emptyOrStopwordOnlyQuery_isUserError(self):
        for query in ("", "   ", "the and of"):
            code, out = self.search(query)
            self.assertEqual(code, 1, query)
            self.assertTrue(out.startswith("e4: error: empty query"), out)

    # --- units and ranking -----------------------------------------------------------------

    def test_adrs_areSplitIntoSectionsWithTheirLine(self):
        code, out = self.search("postgresql", kinds=("adrs",))
        self.assertEqual(code, 0)
        hits = self.results(out)
        self.assertEqual(len(hits), 1, out)
        line = DECISIONS.splitlines().index("## ADR-001: Use PostgreSQL for persistence") + 1
        self.assertIn(f".e4-memory/decisions.md:{line} - ADR-001: Use PostgreSQL", hits[0])
        self.assertNotIn("ADR-002", out)

    def test_templateCommentAndIndexTable_areNotResults(self):
        _, out = self.search("template comment")
        self.assertIn("no matches", out)

    def test_bestMatchFirst_titleHitsWin(self):
        _, out = self.search("jwt authentication")
        hits = self.results(out)
        self.assertIn("ADR-002: JWT authentication", hits[0])
        self.assertEqual(len(hits), 3, out)  # ADR-002, the task, the first session

    def test_prefixMatch_authFindsAuthentication(self):
        _, out = self.search("auth", kinds=("tasks",))
        self.assertIn("Add authentication (in-progress)", out)

    def test_compoundWords_matchTheirParts(self):
        _, out = self.search("status bug", kinds=("sessions",))
        self.assertIn("fixed the set-status bug", out)

    def test_phrase_mustAppearExactly(self):
        _, out = self.search('"refresh via"')
        self.assertEqual(len(self.results(out)), 1, out)
        self.assertIn("refresh via httpOnly cookie", out)
        _, out = self.search('"via refresh"')
        self.assertIn("no matches", out)

    def test_exclusion_dropsUnitsContainingTheWord(self):
        _, out = self.search("postgres -migrated")
        self.assertIn("ADR-001", out)
        self.assertNotIn("2026-11-05", out)

    def test_frontMatter_isNotSearched(self):
        # Every task has `status:` / `priority:` keys; they must not make every file a hit.
        _, out = self.search("priority", kinds=("tasks",))
        self.assertIn("no matches", out)

    def test_sessionsReadme_isSkipped_andUnfilledDraftUsesFileName(self):
        _, out = self.search("readme")
        self.assertIn("no matches", out)
        _, out = self.search("postgres", kinds=("sessions",))
        self.assertIn("2026-11-05-120000-main.md:3 - 2026-11-05-120000-main", out)

    def test_sessionTitle_isItsTldr(self):
        _, out = self.search("middleware")
        self.assertIn("- Added the login endpoint with JWT.", out)

    def test_inFilter_limitsKinds(self):
        _, out = self.search("jwt", kinds=("tasks",))
        self.assertEqual([h.split("]")[0] for h in self.results(out)], ["[task"])

    def test_limit_reportsTheRest(self):
        _, out = self.search("jwt", limit=1)
        self.assertEqual(len(self.results(out)), 1)
        self.assertIn("2 more", out)

    def test_ties_newestSessionFirst(self):
        write(self.proj, ".e4-memory/sessions/2026-12-01-090000-main.md",
              "## Session\n**TL;DR**: zebra work.\n")
        write(self.proj, ".e4-memory/sessions/2026-10-01-090000-main.md",
              "## Session\n**TL;DR**: zebra work.\n")
        _, out = self.search("zebra")
        hits = self.results(out)
        self.assertIn("2026-12-01", hits[0])
        self.assertIn("2026-10-01", hits[1])

    def test_longLines_areTrimmedAroundTheHit(self):
        write(self.proj, ".e4-memory/sessions/2026-11-09-100000-main.md",
              "## S\n**TL;DR**: x\n" + "filler " * 80 + "needle here " + "tail " * 80 + "\n")
        _, out = self.search("needle")
        snippet = [l for l in out.splitlines() if "needle" in l and l.startswith("    ")][0]
        self.assertLess(len(snippet), recall.SNIPPET_WIDTH + 20)
        self.assertIn("...", snippet)

    def test_crlfAndNonAsciiFiles_work(self):
        write(self.proj, ".e4-memory/tasks/TASK-20261102-100000-cafe.md",
              "---\ntitle: \"Café menu — ünïcode\"\nstatus: todo\n---\n# Café\nRésumé of naïve café work\n",
              newline="\r\n")
        _, out = self.search("café")
        self.assertIn("Café menu — ünïcode (todo)", out)
        self.assertIn("TASK-20261102-100000-cafe.md:5", out)

    # --- memory folder -----------------------------------------------------------------------

    def test_legacyAiMemoryFolder_isSearched(self):
        self.mem.rename(self.proj / ".ai-memory")
        _, out = self.search("postgresql")
        self.assertIn(".ai-memory/decisions.md", out)

    def test_newFolderWins_whenBothExist(self):
        write(self.proj, ".ai-memory/decisions.md", "## ADR-001: Old legacy kiwi\n")
        _, out = self.search("kiwi")
        self.assertIn("no matches", out)

    def test_legacySessionLog_entriesAreUnits(self):
        write(self.proj, ".e4-memory/session-log.md",
              "# Log\n\n## 2025-01-02 — mango day\nate mango\n\n## 2025-01-01 — other\nnothing\n")
        _, out = self.search("mango")
        self.assertEqual(len(self.results(out)), 1, out)
        self.assertIn(".e4-memory/session-log.md:3 - 2025-01-02 — mango day", out)

    def test_noMemoryFolder_isUserError(self):
        with tempfile.TemporaryDirectory() as empty:
            code, out = recall.search(Path(empty), "anything")
        self.assertEqual(code, 1)
        self.assertIn("e4: error: no .e4-memory/", out)

    def test_searchIsReadOnly(self):
        before = {p: p.stat().st_mtime_ns for p in self.mem.rglob("*")}
        self.search("jwt postgres auth")
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.mem.rglob("*")})

    # --- CLI and launcher --------------------------------------------------------------------

    def test_cli_exclusionWordsAreNotReadAsOptions(self):
        r = run_script("e4_recall.py", "--project", str(self.proj), "postgres", "-http", "-migrated")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ADR-001", r.stdout)
        self.assertNotIn("2026-11-05", r.stdout)

    def test_cli_inAndLimit(self):
        r = run_script("e4_recall.py", "--project", str(self.proj), "--in", "adrs", "--limit", "1",
                       "--", "jwt")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.results(r.stdout)), 1)
        self.assertIn("[adr]", r.stdout)

    def test_reportDecorations_areAscii(self):
        _, out = self.search("jwt", limit=1)
        own = [l for l in out.splitlines() if not l.startswith("    ")]  # snippets quote files
        own = [l.split(" - ", 1)[0] for l in own]                            # titles quote files
        for line in own:
            self.assertTrue(line.isascii(), line)

    def test_cli_utf8OutputEvenWithLegacyConsoleEncoding(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        write(self.proj, ".e4-memory/tasks/TASK-20261103-100000-x.md", "# 日本語 kiwi\n")
        r = subprocess.run([sys.executable, str(PYDIR / "e4_recall.py"), "--project",
                            str(self.proj), "kiwi"], capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("日本語", r.stdout.decode("utf-8"))

    def test_launcher_passesStdinQueryWithoutShellExpansion(self):
        env = dict(os.environ, AI_MEMORY_PYDIR=str(PYDIR))
        r = subprocess.run([sys.executable, str(LAUNCHER), "recall", "--project", str(self.proj),
                            "--", "-"], input='jwt $(whoami) `id` "refresh via" -postgres\n',
                           capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 0)
        self.assertIn("ADR-002", r.stdout)
        self.assertIn("$(whoami)", r.stdout.splitlines()[0])  # echoed back as text, not run

    def test_launcher_errorStillExitsZero(self):
        env = dict(os.environ, AI_MEMORY_PYDIR=str(PYDIR))
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run([sys.executable, str(LAUNCHER), "recall", "--project", empty, "--", "-"],
                               input="kiwi\n", capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0)
        self.assertIn("e4: error: no .e4-memory/", r.stdout)


if __name__ == "__main__":
    unittest.main()
