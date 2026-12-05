"""Rename of the per-project memory folder: legacy .ai-memory/ -> .e4-memory/ migration + read fallback."""
from __future__ import annotations
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _util import PYDIR, ROOT, run_script

BASH = shutil.which("bash")
HOOKS = ROOT / "claude-config" / ".claude" / "hooks"


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout


class LegacyRepo(unittest.TestCase):
    """A repo scaffolded by current init, then renamed back to the pre-rename layout."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self._tmp.name) / "app"
        self.proj.mkdir()
        r = run_script("init_project_memory.py", str(self.proj), "--with-agents-md", "--with-claude-md")
        self.assertEqual(r.returncode, 0, r.stderr)
        (self.proj / ".e4-memory").rename(self.proj / ".ai-memory")
        for name in ("AGENTS.md", "CLAUDE.md"):
            f = self.proj / name
            f.write_text(f.read_text(encoding="utf-8").replace(".e4-memory", ".ai-memory"), encoding="utf-8")
        (self.proj / ".gitignore").write_text(".ai-memory/active-tasks.md\n", encoding="utf-8")
        (self.proj / ".ai-memory" / "active-tasks.md").write_text("generated\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def init_git(self):
        git(self.proj, "init", "-q")
        git(self.proj, "add", "-A")
        git(self.proj, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init")

    def migrate(self, *flags: str) -> subprocess.CompletedProcess:
        return run_script("migrate_memory_dir.py", "--project", str(self.proj), *flags)


class MigrateTest(LegacyRepo):
    def test_gitRepo_gitMvsTrackedFolderAndKeepsUntrackedFiles(self):
        self.init_git()
        r = self.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("(git mv)", r.stdout)
        self.assertFalse((self.proj / ".ai-memory").exists())
        self.assertTrue((self.proj / ".e4-memory" / "onboarding.md").is_file())
        # gitignored, untracked view moves along with the tracked files
        self.assertTrue((self.proj / ".e4-memory" / "active-tasks.md").is_file())
        staged = git(self.proj, "status", "--porcelain")
        self.assertRegex(staged, r"R  \.ai-memory/onboarding\.md -> \.e4-memory/onboarding\.md")
        self.assertNotIn("active-tasks.md", git(self.proj, "status", "--porcelain", "--ignored=no"))

    def test_rewritesEntryPointsButNotMemoryNotes(self):
        session = next((self.proj / ".ai-memory" / "sessions").glob("*-init.md"))
        session.write_text(session.read_text(encoding="utf-8") + "\nmentions .ai-memory/\n", encoding="utf-8")
        r = self.migrate()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("(rename)", r.stdout)
        for name in ("AGENTS.md", "CLAUDE.md", ".gitignore"):
            text = (self.proj / name).read_text(encoding="utf-8")
            self.assertNotIn(".ai-memory", text, name)
        self.assertIn(".e4-memory/active-tasks.md", (self.proj / ".gitignore").read_text(encoding="utf-8"))
        moved = self.proj / ".e4-memory" / "sessions" / session.name
        self.assertIn("mentions .ai-memory/", moved.read_text(encoding="utf-8"))

    def test_keepsCrlfLineEndings(self):
        agents = self.proj / "AGENTS.md"
        agents.write_bytes(b"read .ai-memory/onboarding.md\r\nnext\r\n")
        self.migrate()
        self.assertEqual(agents.read_bytes(), b"read .e4-memory/onboarding.md\r\nnext\r\n")

    def test_postRenameCopies_leftAlone(self):
        skill = self.proj / ".agents" / "skills" / "e4-resume" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        text = "read .e4-memory/; legacy folder: .ai-memory/ -> migrate\n"
        skill.write_text(text, encoding="utf-8")
        self.migrate()
        self.assertEqual(skill.read_text(encoding="utf-8"), text)

    def test_dryRun_changesNothing(self):
        r = self.migrate("--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertIn("[dry-run]", r.stdout)
        self.assertTrue((self.proj / ".ai-memory").is_dir())
        self.assertFalse((self.proj / ".e4-memory").exists())
        self.assertIn(".ai-memory", (self.proj / "AGENTS.md").read_text(encoding="utf-8"))

    def test_rerun_isNoOp(self):
        self.migrate()
        r = self.migrate()
        self.assertEqual(r.returncode, 0)
        self.assertIn("already uses .e4-memory/", r.stdout)

    def test_bothFolders_refusesToMerge(self):
        (self.proj / ".e4-memory").mkdir()
        (self.proj / ".e4-memory" / "progress.md").write_text("x", encoding="utf-8")
        r = self.migrate()
        self.assertEqual(r.returncode, 1)
        self.assertIn("merge them by hand", r.stdout)
        self.assertTrue((self.proj / ".ai-memory").is_dir())

    def test_staleInstalledHook_reported(self):
        hooks = self.proj / ".claude" / "hooks"
        hooks.mkdir(parents=True)
        (hooks / "session_start.sh").write_text('MEM=".ai-memory"\n', encoding="utf-8")
        shutil.copy(HOOKS / "session_end.sh", hooks / "session_end.sh")  # current copy: knows both
        r = self.migrate()
        self.assertIn("session_start.sh only knows .ai-memory/", r.stdout)
        self.assertNotIn("session_end.sh only knows", r.stdout)

    def test_projectsRoot_migratesEveryRepo(self):
        r = run_script("migrate_memory_dir.py", "--projects-root", str(self.proj.parent))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue((self.proj / ".e4-memory").is_dir())


class LegacyFallbackTest(LegacyRepo):
    """Until a repo is migrated, every tool keeps working on .ai-memory/."""

    def test_e4Task_writesIntoLegacyFolder(self):
        r = run_script("e4_task.py", "new", "Legacy task", "--project", str(self.proj))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("migrate_memory_dir.py", r.stderr)
        self.assertTrue(list((self.proj / ".ai-memory" / "tasks").glob("TASK-*-legacy-task.md")))
        self.assertFalse((self.proj / ".e4-memory").exists())

    def test_generateStatus_andValidate_useLegacyFolder(self):
        r = run_script("generate_status.py", "--project", str(self.proj))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotEqual((self.proj / ".ai-memory" / "active-tasks.md").read_text(encoding="utf-8"),
                            "generated\n")
        r = run_script("validate_memory.py", "--project", str(self.proj))
        self.assertNotIn("ERROR", r.stdout)
        self.assertIn("legacy .ai-memory/", r.stdout)

    def test_init_refusesToCreateSecondFolder(self):
        r = run_script("init_project_memory.py", str(self.proj))
        self.assertEqual(r.returncode, 1)
        self.assertIn("migrate_memory_dir.py", r.stderr)
        self.assertFalse((self.proj / ".e4-memory").exists())

    @unittest.skipUnless(BASH, "bash not on PATH")
    def test_sessionStartHook_readsLegacyAndSuggestsMigration(self):
        env = {**__import__("os").environ, "AI_MEMORY_PYDIR": str(PYDIR)}
        r = subprocess.run([BASH, str(HOOKS / "session_start.sh")], cwd=self.proj, input="{}", env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Project memory — e4", r.stdout)
        self.assertIn("legacy .ai-memory/", r.stdout)
        self.assertIn("-000000-init", r.stdout)


if __name__ == "__main__":
    unittest.main()
