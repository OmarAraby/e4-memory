"""Tests for e4_compact.py (monthly digests of old sessions), its launcher entry, and the places that
read digests and archived sessions: e4_recall.py and the session_start.sh hook."""
from __future__ import annotations
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _util import ROOT, PYDIR, run_script

import e4_compact as compact  # noqa: E402  (PYDIR is put on sys.path by _util)
import e4_recall as recall  # noqa: E402

LAUNCHER = ROOT / "claude-config" / ".claude" / "hooks" / "e4.py"
HOOKS = ROOT / "claude-config" / ".claude" / "hooks"
BASH = shutil.which("bash")
TODAY = "2026-12-05"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

SESSION = """---
type: session
date: {day}
---
## Session - {day}
**Branch**: main
**TL;DR**: Worked on the cache layer on {day}.

**Did**:
- wired the redis client ({day})

**Decisions**: Use Redis for the cache because sessions are shared.

**State**: cache reads work

**Blockers**: None

**Next actions**:
1. Add eviction

**Checkpoint**:
```
last_command: pytest -k cache
```

**Files changed** (from git):
- src/secret_file_list.py
"""

DAYS = ["2026-09-03", "2026-09-20", "2026-10-02", "2026-10-15", "2026-11-01", "2026-11-20", "2026-12-01"]


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, capture_output=True, text=True)


def fill(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r"<!-- e4:fill[^>]*-->", "Filled.", text), encoding="utf-8")


class CompactTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self._tmp.name)
        self.mem = self.proj / ".e4-memory"
        self.sessions = self.mem / "sessions"
        self.sessions.mkdir(parents=True)
        (self.sessions / "README.md").write_text("# sessions\n", encoding="utf-8")
        for day in DAYS:
            (self.sessions / f"{day}-101500-main.md").write_text(SESSION.format(day=day), encoding="utf-8")
        (self.sessions / "2026-09-25-101500-main-auto.md").write_text(
            "**TL;DR**: <!-- e4:fill TL;DR -->\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_compact(self, *args: str) -> subprocess.CompletedProcess:
        return run_script("e4_compact.py", *args, "--project", str(self.proj), "--today", TODAY)

    # --- selection -------------------------------------------------------------------------

    def test_eligibleMonths_skipCurrentMonthAndMonthsHoldingKeptSessions(self):
        files = compact.session_files(self.mem)
        months = compact.eligible_months(files, keep=3, today=dt.date(2026, 12, 5))
        self.assertEqual(list(months), ["2026-09", "2026-10"])  # 2026-11-20 is among the newest 3
        self.assertEqual(len(months["2026-09"]), 3)
        self.assertEqual(compact.eligible_months(files, keep=10, today=dt.date(2026, 12, 5)), {})
        self.assertEqual(list(compact.eligible_months(files, keep=1, today=dt.date(2026, 12, 5))),
                         ["2026-09", "2026-10", "2026-11"])

    def test_status_reportsReadyMonths_andWritesNothing(self):
        r = self.run_compact("status", "--keep", "3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("2026-09 (3), 2026-10 (2)", r.stdout)
        self.assertFalse((self.mem / "digests").exists())
        self.assertTrue(r.stdout.isascii())

    def test_status_defaultKeep_nothingToCompact(self):
        r = self.run_compact()
        self.assertIn("Nothing to compact", r.stdout)

    # --- draft -----------------------------------------------------------------------------

    def test_draft_writesSkeleton_andPrintsCondensedSessions(self):
        r = self.run_compact("draft", "--keep", "3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        digest = (self.mem / "digests" / "2026-09.md").read_text(encoding="utf-8")
        for field in ("**TL;DR**", "**Outcomes**", "**Decisions**", "**Gotchas**", "**Still open**"):
            self.assertIn(field, digest)
        self.assertIn("e4:fill", digest)
        self.assertEqual(compact.digest_sources(digest), [
            "2026-09-03-101500-main.md", "2026-09-20-101500-main.md", "2026-09-25-101500-main-auto.md"])
        self.assertTrue((self.mem / "digests" / "2026-10.md").is_file())
        out = r.stdout
        self.assertIn("Use Redis for the cache", out)
        self.assertIn("Add eviction", out)
        self.assertIn("auto breadcrumb or unfilled draft", out)
        self.assertNotIn("secret_file_list", out, "file lists are play-by-play: leave them out")
        self.assertNotIn("pytest -k cache", out, "the checkpoint block is not digest material")
        self.assertIn("## Current state", out)
        self.assertIn("2026-12-01-101500-main.md", out)
        self.assertTrue(all((self.sessions / f"{d}-101500-main.md").is_file() for d in DAYS),
                        "draft must not move anything")

    def test_draft_maxMonths_andNamedMonth(self):
        r = self.run_compact("draft", "--keep", "3", "--max-months", "1")
        self.assertIn("drafted 1 digest(s): 2026-09", r.stdout)
        self.assertIn("Also ready, for a later run: 2026-10", r.stdout)
        r = self.run_compact("draft", "--keep", "3", "--month", "2026-10")
        self.assertIn("drafted 1 digest(s): 2026-10", r.stdout)

    def test_draft_monthNotReady_isAnError(self):
        r = self.run_compact("draft", "--keep", "3", "--month", "2026-12")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("e4: error: not ready to compact: 2026-12"))
        r = self.run_compact("draft", "--month", "Sept")
        self.assertEqual(r.returncode, 1)
        self.assertIn("YYYY-MM", r.stdout)

    def test_draft_existingDigest_mergesOnlyNewSessions(self):
        self.run_compact("draft", "--keep", "3", "--month", "2026-09")
        fill(self.mem / "digests" / "2026-09.md")
        self.run_compact("apply")
        (self.sessions / "2026-09-28-090000-hotfix.md").write_text(
            SESSION.format(day="2026-09-28"), encoding="utf-8")
        r = self.run_compact("draft", "--keep", "3", "--month", "2026-09")
        self.assertIn("UPDATE: merge 1 new session(s)", r.stdout)
        self.assertIn("2026-09-28-090000-hotfix.md", r.stdout)
        self.assertNotIn("### 2026-09-03-101500-main.md", r.stdout)
        digest = (self.mem / "digests" / "2026-09.md").read_text(encoding="utf-8")
        self.assertIn("e4:fill merge", digest)
        self.assertIn("sessions: 4", digest)
        self.assertEqual(len(compact.digest_sources(digest)), 4)

    # --- apply -----------------------------------------------------------------------------

    def test_apply_refusesUnfilledDigest(self):
        self.run_compact("draft", "--keep", "3")
        r = self.run_compact("apply")
        self.assertEqual(r.returncode, 0)
        self.assertIn("still has e4:fill placeholders; nothing moved", r.stdout)
        self.assertTrue((self.sessions / "2026-09-03-101500-main.md").is_file())
        self.assertFalse((self.mem / "archive").exists())

    def test_apply_archivesListedSessions_withGitMvWhenTracked(self):
        git(self.proj, "init", "-q")
        git(self.proj, "add", "-A")
        self.assertEqual(git(self.proj, "commit", "-qm", "init").returncode, 0)
        untracked = self.sessions / "2026-09-26-101500-main.md"
        self.run_compact("draft", "--keep", "3")
        untracked.write_text(SESSION.format(day="2026-09-26"), encoding="utf-8")
        digest = self.mem / "digests" / "2026-09.md"
        digest.write_text(digest.read_text(encoding="utf-8") + f"- {untracked.name}\n", encoding="utf-8")
        fill(digest)
        r = self.run_compact("apply", "--month", "2026-09")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("archived 4 session file(s)", r.stdout)
        archive = self.mem / "archive" / "sessions" / "2026-09"
        self.assertEqual(sorted(p.name for p in archive.iterdir()), [
            "2026-09-03-101500-main.md", "2026-09-20-101500-main.md", "2026-09-25-101500-main-auto.md",
            untracked.name])
        self.assertFalse((self.sessions / "2026-09-03-101500-main.md").exists())
        self.assertTrue((self.sessions / "2026-10-02-101500-main.md").is_file(), "2026-10 was not applied")
        status = git(self.proj, "status", "--porcelain").stdout
        self.assertIn("R  .e4-memory/sessions/2026-09-03-101500-main.md -> "
                      ".e4-memory/archive/sessions/2026-09/2026-09-03-101500-main.md", status)
        again = self.run_compact("apply", "--month", "2026-09")
        self.assertIn("nothing to apply", again.stdout)

    def test_apply_neverMovesTheNewestSession(self):
        newest = sorted(p.name for p in self.sessions.glob("2026-*.md"))[-1]
        digests = self.mem / "digests"
        digests.mkdir()
        (digests / "2026-12.md").write_text(f"# Digest\n**TL;DR**: x\n\n**Sources**:\n- {newest}\n",
                                            encoding="utf-8")
        r = self.run_compact("apply")
        self.assertIn("it is the newest session", r.stdout)
        self.assertTrue((self.sessions / newest).is_file())

    def test_apply_unknownMonth_isAnError(self):
        r = self.run_compact("apply", "--month", "2026-01")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no digest for 2026-01", r.stdout)

    def test_noMemoryFolder_isAnError(self):
        with tempfile.TemporaryDirectory() as empty:
            r = run_script("e4_compact.py", "--project", empty)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("e4: error: no .e4-memory/"))

    def test_legacyFolder_isUsed(self):
        self.mem.rename(self.proj / ".ai-memory")
        r = self.run_compact("draft", "--keep", "3")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue((self.proj / ".ai-memory" / "digests" / "2026-09.md").is_file())

    # --- launcher (/e4:compact) ------------------------------------------------------------

    def launcher_words(self, text: str) -> str:
        env = {**os.environ, "AI_MEMORY_PYDIR": str(PYDIR)}
        r = subprocess.run([sys.executable, str(LAUNCHER), "compact", "words", "--project", str(self.proj),
                            "--keep", "3", "--today", TODAY, "--", "-"], input=text, env=env,
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0)
        return r.stdout

    def test_launcherWords_routeToStatusOrDraft(self):
        self.assertIn("Ready to compact", self.launcher_words("status please"))
        self.assertFalse((self.mem / "digests").exists())
        self.assertIn("drafted 1 digest(s): 2026-10", self.launcher_words("2026-10"))
        self.assertIn("drafted 2 digest(s)", self.launcher_words(""))

    # --- readers: recall and session_start ---------------------------------------------------

    def compacted(self) -> None:
        self.run_compact("draft", "--keep", "3", "--month", "2026-09")
        digest = self.mem / "digests" / "2026-09.md"
        fill(digest)
        text = digest.read_text(encoding="utf-8").replace(
            "**TL;DR**: Filled.", "**TL;DR**: Built the memcached fallback.").replace(
            "**Still open**:\nFilled.", "**Still open**:\n- eviction policy undecided")
        digest.write_text(text, encoding="utf-8")
        self.run_compact("apply")

    def test_recall_searchesDigestsAndArchivedSessions(self):
        self.compacted()
        code, out = recall.search(self.proj, "memcached")
        self.assertEqual(code, 0)
        self.assertIn("[digest] .e4-memory/digests/2026-09.md", out)
        code, out = recall.search(self.proj, "2026-09-03 redis", kinds=("sessions",))
        self.assertIn(".e4-memory/archive/sessions/2026-09/2026-09-03-101500-main.md", out)
        code, out = recall.search(self.proj, "memcached", kinds=("sessions",))
        self.assertIn("no matches", out)

    @unittest.skipUnless(BASH, "bash not on PATH")
    def test_sessionStart_showsNewestDigest_andNudgesWhenSessionsPileUp(self):
        self.compacted()

        def start(at: str) -> str:
            env = {**os.environ, "AI_MEMORY_PYDIR": str(PYDIR), "E4_COMPACT_AT": at}
            r = subprocess.run([BASH, str(HOOKS / "session_start.sh")], cwd=self.proj, input="{}", env=env,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout

        out = start("3")
        self.assertIn("### Earlier", out)
        self.assertIn("digest 2026-09", out)
        self.assertIn("Built the memcached fallback.", out)
        self.assertIn("eviction policy undecided", out)
        self.assertIn("/e4:compact", out)
        self.assertNotIn("/e4:compact", start("0"))
        self.assertNotIn("/e4:compact", start("50"))


if __name__ == "__main__":
    unittest.main()
