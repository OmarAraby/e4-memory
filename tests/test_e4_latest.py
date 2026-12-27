"""e4_latest.py: update the e4 files installed in a project without ever losing the user's edits.

Each test builds a small e4 vault (with the real scripts in it) cloned from a bare origin, installs
version 1 into a project, publishes version 2 from another clone, and runs the vault's own script.
"""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _util import PYDIR, ROOT

LAUNCHER = ROOT / "claude-config" / ".claude" / "hooks" / "e4.py"
OLD_START = "bash .claude/hooks/session_start.sh"
NEW_START = 'cd "$CLAUDE_PROJECT_DIR" && bash .claude/hooks/session_start.sh'
CMD, HOOK, SKILL = ".claude/commands/e4/", ".claude/hooks/", ".agents/skills/"


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {r.stderr}")
    return r.stdout.strip()


def put(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def settings(**events: str) -> str:
    hooks = {e: [{"hooks": [{"type": "command", "command": c, "timeout": 5}]}] for e, c in events.items()}
    return json.dumps({"hooks": hooks}, indent=4)


V1 = {
    "claude-config/" + CMD + "pr.md": "pr v1\n",
    "claude-config/" + CMD + "recall.md": "recall v1\n",
    "claude-config/" + HOOK + "e4.py": "# launcher v1\n",
    "claude-config/" + HOOK + "session_start.sh": "echo v1\n",
    "claude-config/" + HOOK + "guard-destructive-git.py": "# guard v1\n",
    "claude-config/.claude/settings.json": settings(SessionStart=OLD_START),
    "claude-config/.claude/agents/bug-fixer.md": "agent v1\n",
    "agents-config/" + SKILL + "e4-pr/SKILL.md": "skill v1\n",
    "project-template/AGENTS.md": "read .e4-memory/ v1\n",
    "project-template/CLAUDE.md": "@AGENTS.md .e4-memory v1\n",
}
V2 = {
    "claude-config/" + CMD + "pr.md": "pr v2\n",
    "claude-config/" + CMD + "recall.md": "recall v2\n",
    "claude-config/" + CMD + "latest.md": "latest v2\n",
    "claude-config/" + HOOK + "e4.py": "# launcher v2\n",
    "claude-config/" + HOOK + "session_start.sh": "echo v2\n",
    "claude-config/" + HOOK + "adr_nudge.py": "# nudge v2\n",
    "claude-config/" + HOOK + "commit_suggest.py": "# optional v2\n",
    "claude-config/.claude/settings.json": settings(
        SessionStart=NEW_START, Stop='python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/adr_nudge.py"'),
    "agents-config/" + SKILL + "e4-pr/SKILL.md": "skill v2\n",
    "agents-config/" + SKILL + "e4-latest/SKILL.md": "new skill\n",
    "project-template/AGENTS.md": "read .e4-memory/ v2\n",
    "project-template/CLAUDE.md": "@AGENTS.md .e4-memory v2\n",
}


@unittest.skipUnless(shutil.which("git"), "git not installed")
class LatestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        git(self.tmp, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.publisher = self.clone("publisher")
        for script in ("e4_latest.py", "e4_sync_base.py"):
            put(self.publisher, {f"automation/python/{script}": (PYDIR / script).read_text(encoding="utf-8")})
        self.publish(V1, "version 1")
        self.vault = self.clone("my vault")
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.proj = self.tmp / "proj"
        self.install(V1)
        put(self.proj, {".e4-memory/context.md": "pr v1\n"})
        self.publish(V2, "version 2")

    def clone(self, name: str) -> Path:
        path = self.tmp / name
        git(self.tmp, "clone", "-q", "origin.git", str(path))
        for key, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"),
                           ("core.autocrlf", "false")):
            git(path, "config", key, value)
        return path

    def publish(self, files: dict[str, str], msg: str) -> None:
        git(self.publisher, "checkout", "-q", "-B", "main")
        put(self.publisher, files)
        git(self.publisher, "add", "-A")
        git(self.publisher, "commit", "-q", "-m", msg)
        git(self.publisher, "push", "-q", "origin", "main")

    def install(self, files: dict[str, str]) -> None:
        put(self.proj, {name.split("/", 1)[1]: text for name, text in files.items()})

    def latest(self, *args: str, code: int = 0) -> str:
        r = subprocess.run([sys.executable, str(self.vault / "automation" / "python" / "e4_latest.py"), *args,
                            "--project", str(self.proj), "--claude-home", str(self.home)],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        self.assertTrue(r.stdout.isascii())
        return r.stdout

    def text(self, name: str) -> str:
        return (self.proj / name).read_bytes().decode("utf-8")

    def snapshot(self) -> dict[str, bytes]:
        return {str(p): p.read_bytes() for root in (self.proj, self.home) for p in root.rglob("*") if p.is_file()}

    # ------------------------------------------------------------------ the normal update

    def test_run_pullsVaultAndUpdatesUnmodifiedFiles(self):
        out = self.latest()
        self.assertIn("vault updated to origin/main (1 new commit(s))", out)
        self.assertIn("version 2", out)
        self.assertEqual(self.text(CMD + "pr.md"), "pr v2\n")
        self.assertEqual(self.text(HOOK + "session_start.sh"), "echo v2\n")
        self.assertEqual(self.text(SKILL + "e4-pr/SKILL.md"), "skill v2\n")
        self.assertEqual(self.text("AGENTS.md"), "read .e4-memory/ v2\n")
        self.assertEqual(self.text("CLAUDE.md"), "@AGENTS.md .e4-memory v2\n")
        self.assertEqual(self.text(".e4-memory/context.md"), "pr v1\n")
        self.assertNotIn("kept", out)

    def test_run_addsNewCommandsSkillsAndDefaultHooks_notOptionalOnes(self):
        self.latest()
        self.assertEqual(self.text(CMD + "latest.md"), "latest v2\n")
        self.assertEqual(self.text(SKILL + "e4-latest/SKILL.md"), "new skill\n")
        self.assertEqual(self.text(HOOK + "adr_nudge.py"), "# nudge v2\n")
        self.assertFalse((self.proj / HOOK / "commit_suggest.py").exists())

    def test_secondRun_changesNothing(self):
        self.latest()
        before = self.snapshot()
        out = self.latest()
        self.assertIn("vault is up to date", out)
        self.assertIn("need no update", out)
        self.assertEqual(self.snapshot(), before)

    def test_status_reportsButWritesNothing(self):
        before, head = self.snapshot(), git(self.vault, "rev-parse", "HEAD")
        out = self.latest("status")
        self.assertIn("1 commit(s) behind origin/main", out)
        self.assertRegex(out, r"would change:\n(  .*\n)*  updated  \.claude/commands/e4/pr\.md")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(git(self.vault, "rev-parse", "HEAD"), head)

    def test_versionFromMergedSideBranch_isRecognised(self):
        git(self.publisher, "checkout", "-q", "-b", "side")
        put(self.publisher, {"claude-config/" + CMD + "pr.md": "pr side\n"})
        git(self.publisher, "commit", "-qam", "side version")
        put(self.publisher, {"claude-config/" + CMD + "pr.md": "pr v2\n"})
        git(self.publisher, "commit", "-qam", "side back to v2")
        git(self.publisher, "checkout", "-q", "main")
        git(self.publisher, "merge", "-q", "--no-ff", "-m", "merge side", "side")
        git(self.publisher, "push", "-q", "origin", "main")
        put(self.proj, {CMD + "pr.md": "pr side\n"})
        self.latest()
        self.assertEqual(self.text(CMD + "pr.md"), "pr v2\n")

    def test_crlfCopy_isNotMistakenForAnEdit(self):
        put(self.proj, {CMD + "pr.md": "pr v1\r\n"})
        self.assertNotIn("kept", self.latest())
        self.assertEqual(self.text(CMD + "pr.md"), "pr v2\n")

    def test_userLevelCommands_areUpdatedToo(self):
        put(self.home, {"commands/e4/pr.md": "pr v1\n"})
        self.assertIn("~/.claude/commands/e4/pr.md", self.latest())
        self.assertEqual((self.home / "commands/e4/pr.md").read_text(), "pr v2\n")
        self.assertTrue((self.home / "commands/e4/latest.md").is_file())
        self.assertFalse((self.home / "hooks").exists())

    # ------------------------------------------------------------------ the user's edits

    def test_editedFile_isKeptAndListed(self):
        put(self.proj, {CMD + "pr.md": "pr v1\nmy rule\n"})
        out = self.latest()
        self.assertEqual(self.text(CMD + "pr.md"), "pr v1\nmy rule\n")
        self.assertIn("kept     .claude/commands/e4/pr.md", out)
        self.assertEqual(self.text(CMD + "recall.md"), "recall v2\n")

    def test_take_replacesOnlyTheNamedFileAndBacksItUp(self):
        put(self.proj, {CMD + "pr.md": "mine\n", CMD + "recall.md": "mine too\n"})
        self.latest("--take", "pr.md")  # also proves --take survives the restart after a pull
        self.assertEqual(self.text(CMD + "pr.md"), "pr v2\n")
        self.assertEqual(self.text(CMD + "recall.md"), "mine too\n")
        backups = [p for p in (self.home / "e4-backups").rglob("pr.md")]
        self.assertEqual([p.read_text() for p in backups], ["mine\n"])

    def test_take_unknownFile_saysSo(self):
        self.assertIn("'nope.md' is not one of the kept files", self.latest("words", "--", "take nope.md"))

    def test_foreignClaudeMd_isIgnored(self):
        put(self.proj, {"CLAUDE.md": "my own project rules\n"})
        self.assertNotIn("CLAUDE.md", self.latest())

    def test_claudeMdWithoutAgentsMd_isLeftAlone(self):
        (self.proj / "AGENTS.md").unlink()
        self.latest()
        self.assertEqual(self.text("CLAUDE.md"), "@AGENTS.md .e4-memory v1\n")

    def test_legacyMemoryFolder_keepsContractFiles(self):
        (self.proj / ".e4-memory").rename(self.proj / ".ai-memory")
        self.assertIn("migrate_memory_dir.py", self.latest())
        self.assertEqual(self.text("AGENTS.md"), "read .e4-memory/ v1\n")

    # ------------------------------------------------------------------ settings.json

    def test_settings_relativeHookIsRewired_restKept(self):
        mine = json.loads(settings(SessionStart=OLD_START, SessionEnd="bash .claude/hooks/my_own.sh"))
        mine["permissions"] = {"allow": ["Bash(ls:*)"]}
        put(self.proj, {".claude/settings.json": json.dumps(mine)})
        self.latest()
        data = json.loads(self.text(".claude/settings.json"))
        self.assertEqual(data["hooks"]["SessionStart"][0]["hooks"][0]["command"], NEW_START)
        self.assertEqual(data["hooks"]["SessionEnd"], mine["hooks"]["SessionEnd"])
        self.assertEqual(data["permissions"], mine["permissions"])
        self.assertIn("adr_nudge.py", data["hooks"]["Stop"][0]["hooks"][0]["command"])
        self.assertTrue(list((self.home / "e4-backups").rglob("settings.json")))

    def test_settings_hookTheUserUnwired_staysUnwired(self):
        put(self.proj, {HOOK + "adr_nudge.py": "# nudge v2\n"})
        self.latest()
        self.assertNotIn("Stop", json.loads(self.text(".claude/settings.json"))["hooks"])

    def test_settings_invalidJson_isLeftAlone(self):
        put(self.proj, {".claude/settings.json": "{ oops"})
        self.assertIn("left alone", self.latest())
        self.assertEqual(self.text(".claude/settings.json"), "{ oops")

    # ------------------------------------------------------------------ the vault

    def test_vaultOnAnotherBranch_blocksAndChangesNothing(self):
        git(self.vault, "switch", "-q", "-c", "feature")
        before = self.snapshot()
        self.assertIn("blocked - the vault is on feature, not main", self.latest(code=1))
        self.assertEqual(self.snapshot(), before)

    def test_vaultDiverged_blocksAndChangesNothing(self):
        put(self.vault, {"note.md": "local\n"})
        git(self.vault, "add", "-A")
        git(self.vault, "commit", "-qm", "local commit")
        before = self.snapshot()
        self.assertIn("local commits that are not on origin/main", self.latest(code=1))
        self.assertEqual(self.snapshot(), before)

    def test_offline_warnsAndUsesTheVaultAsItIs(self):
        git(self.vault, "remote", "set-url", "origin", str(self.tmp / "gone.git"))
        out = self.latest()
        self.assertIn("warning: could not fetch", out)
        self.assertEqual(self.text(CMD + "pr.md"), "pr v1\n")

    # ------------------------------------------------------------------ other entry points

    def test_projectWithoutE4_isNotTouched(self):
        shutil.rmtree(self.proj)
        put(self.proj, {"src/a.txt": "x"})
        before = self.snapshot()
        self.assertIn("/e4:init", self.latest())
        self.assertEqual(self.snapshot(), before)

    def test_words_unknown_isAnErrorAndDoesNotUpdate(self):
        self.assertIn("e4: error: usage", self.latest("words", "--", "stauts", code=2))
        self.assertEqual(self.text(CMD + "pr.md"), "pr v1\n")

    def test_launcher_runsStatusFromStdin(self):
        env = dict(os.environ, AI_MEMORY_PYDIR=str(self.vault / "automation" / "python"),
                   CLAUDE_CONFIG_DIR=str(self.home))
        r = subprocess.run([sys.executable, str(LAUNCHER), "latest", "words", "--project", ".", "--", "-"],
                           input="status\n", cwd=self.proj, env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertIn("would change:", r.stdout)
        self.assertEqual(self.text(CMD + "pr.md"), "pr v1\n")


class ShippedSettingsTest(unittest.TestCase):
    def test_everyShippedHook_worksFromASubfolder(self):
        data = json.loads((ROOT / "claude-config" / ".claude" / "settings.json").read_text(encoding="utf-8"))
        for groups in data["hooks"].values():
            for hook in (h for g in groups for h in g["hooks"]):
                self.assertIn("$CLAUDE_PROJECT_DIR", hook["command"])


if __name__ == "__main__":
    unittest.main()
