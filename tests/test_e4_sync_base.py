"""e4_sync_base.py: update the current branch from the base branch without ever losing work."""
from __future__ import annotations
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _util import PYDIR, ROOT, run_script
import e4_sync_base as sb

LAUNCHER = ROOT / "claude-config" / ".claude" / "hooks" / "e4.py"


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {r.stderr}")
    return r.stdout.strip()


def commit(repo: Path, name: str, text: str, msg: str) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", msg)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class SyncBaseTest(unittest.TestCase):
    """A bare 'origin' with main, a clone with a feature branch, and a second clone that pushes."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.origin = self.tmp / "origin.git"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.repo = self.clone("work")
        self.other = None
        commit(self.repo, "a.txt", "one\n", "init")
        git(self.repo, "push", "-q", "-u", "origin", "main")
        git(self.repo, "remote", "set-head", "origin", "main")
        git(self.repo, "switch", "-q", "-c", "feature")
        commit(self.repo, "f.txt", "feature\n", "feature work")
        os.environ.pop("E4_BASE_BRANCH", None)

    def clone(self, name: str) -> Path:
        path = self.tmp / name
        git(self.tmp, "clone", "-q", str(self.origin), str(path))
        git(path, "config", "user.name", "Test")
        git(path, "config", "user.email", "test@example.com")
        git(path, "config", "commit.gpgsign", "false")
        return path

    def push_to_base(self, name="b.txt", text="upstream\n", msg="upstream change", branch="main"):
        if self.other is None:
            self.other = self.clone("other")
        git(self.other, "fetch", "-q", "origin")
        start = f"origin/{branch}" if git(self.other, "branch", "-r", "--list", f"origin/{branch}") else "origin/main"
        git(self.other, "switch", "-q", "-C", branch, start)
        commit(self.other, name, text, msg)
        git(self.other, "push", "-q", "origin", branch)

    def sync(self, *args: str):
        return run_script("e4_sync_base.py", *args, "--project", str(self.repo))

    # ------------------------------------------------------------------ happy paths

    def test_run_mergesNewBaseCommitsIntoFeature(self):
        self.push_to_base()
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("merged origin/main into feature", r.stdout)
        self.assertIn("upstream change", r.stdout)
        self.assertTrue((self.repo / "b.txt").exists())
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "feature")

    def test_run_alsoFastForwardsLocalMain(self):
        self.push_to_base()
        self.sync()
        self.assertEqual(git(self.repo, "rev-parse", "main"), git(self.repo, "rev-parse", "origin/main"))

    def test_run_upToDate_isNoop(self):
        before = git(self.repo, "rev-parse", "HEAD")
        r = self.sync()
        self.assertEqual(r.returncode, 0)
        self.assertIn("already has everything", r.stdout)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), before)

    def test_run_onBaseBranch_fastForwards(self):
        git(self.repo, "switch", "-q", "main")
        self.push_to_base()
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("fast-forwarded main", r.stdout)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/main"))

    def test_rebase_unpushedBranch_rebases(self):
        self.push_to_base()
        r = self.sync("--strategy", "rebase")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("rebased onto origin/main", r.stdout)
        self.assertEqual(git(self.repo, "rev-list", "--merges", "--count", "HEAD"), "0")
        self.assertEqual(git(self.repo, "merge-base", "HEAD", "origin/main"), git(self.repo, "rev-parse", "origin/main"))

    def test_rebase_pushedBranch_fallsBackToMerge(self):
        git(self.repo, "push", "-q", "-u", "origin", "feature")
        self.push_to_base()
        r = self.sync("--strategy", "rebase")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("merging instead of rebasing", r.stdout)
        self.assertIn("merged origin/main into feature", r.stdout)

    # ------------------------------------------------------------------ base selection

    def test_baseFromGitConfig(self):
        self.push_to_base(name="d.txt", msg="dev change", branch="develop")
        git(self.repo, "config", "e4.baseBranch", "develop")
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("merged origin/develop into feature", r.stdout)
        self.assertIn("git config e4.baseBranch", r.stdout)

    def test_setBase_writesConfigAndStatusShowsIt(self):
        r = self.sync("set-base", "develop", "--strategy", "rebase")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(git(self.repo, "config", "e4.baseBranch"), "develop")
        self.assertEqual(git(self.repo, "config", "e4.syncStrategy"), "rebase")
        st = self.sync("status")
        self.assertIn("Base:     develop", st.stdout)
        self.assertIn("Strategy: rebase", st.stdout)

    def test_setBase_rejectsBadName(self):
        r = self.sync("set-base", "bad..name")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not a valid branch name", r.stdout)

    def test_defaultsToOriginHead(self):
        g = sb.Git(self.repo)
        self.assertEqual(sb.resolve_base(g, "origin"), ("main", "origin/HEAD"))

    # ------------------------------------------------------------------ never lose work

    def test_dirtyTree_blocksAndChangesNothing(self):
        self.push_to_base()
        (self.repo / "f.txt").write_text("edited\n", encoding="utf-8")
        before = git(self.repo, "rev-parse", "HEAD")
        r = self.sync()
        self.assertEqual(r.returncode, 1)
        self.assertIn("uncommitted changes", r.stdout)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), before)
        self.assertEqual((self.repo / "f.txt").read_text(encoding="utf-8"), "edited\n")

    def test_dirtyTree_autostash_keepsEdits(self):
        self.push_to_base()
        (self.repo / "f.txt").write_text("edited\n", encoding="utf-8")
        r = self.sync("--autostash")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue((self.repo / "b.txt").exists())
        self.assertEqual((self.repo / "f.txt").read_text(encoding="utf-8"), "edited\n")

    def test_conflict_abortsAndListsFiles(self):
        commit(self.repo, "a.txt", "feature side\n", "feature edits a")
        self.push_to_base(name="a.txt", text="main side\n", msg="main edits a")
        before = git(self.repo, "rev-parse", "HEAD")
        r = self.sync()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("conflicts in 1 file(s)", r.stdout)
        self.assertIn("a.txt", r.stdout)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertFalse((self.repo / ".git" / "MERGE_HEAD").exists())

    def test_detachedHead_skips(self):
        git(self.repo, "switch", "-q", "--detach")
        r = self.sync()
        self.assertEqual(r.returncode, 0)
        self.assertIn("detached", r.stdout)

    def test_offline_usesLastFetchedCopy(self):
        git(self.repo, "remote", "set-url", "origin", str(self.tmp / "missing.git"))
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("could not fetch", r.stdout)

    def test_notARepo_errors(self):
        r = run_script("e4_sync_base.py", "--project", str(self.tmp))
        self.assertEqual(r.returncode, 2)
        self.assertIn("not inside a git repository", r.stdout)

    def test_outputIsAscii(self):
        self.push_to_base(msg="upstream café change")
        r = self.sync()
        r.stdout.encode("ascii")

    # ------------------------------------------------------------------ git hook

    @unittest.skipUnless(shutil.which("sh"), "git hooks need sh")
    def test_hook_syncsOnBranchSwitch(self):
        self.assertEqual(self.sync("install-hook").returncode, 0)
        git(self.repo, "switch", "-q", "main")
        self.push_to_base()
        git(self.repo, "switch", "-q", "-c", "other", "main~0")  # new branch from stale local main
        out = subprocess.run(["git", "switch", "feature"], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("merged origin/main into feature", out.stdout + out.stderr)
        self.assertTrue((self.repo / "b.txt").exists())

    @unittest.skipUnless(shutil.which("sh"), "git hooks need sh")
    def test_hook_skipEnvAndConfigOff(self):
        self.sync("install-hook")
        git(self.repo, "switch", "-q", "main")
        self.push_to_base()
        env = dict(os.environ, E4_SYNC_BASE_SKIP="1")
        subprocess.run(["git", "switch", "-q", "feature"], cwd=self.repo, env=env, check=True)
        self.assertFalse((self.repo / "b.txt").exists())
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "config", "e4.syncOnCheckout", "false")
        git(self.repo, "switch", "-q", "feature")
        self.assertFalse((self.repo / "b.txt").exists())

    def test_hook_refusesForeignHookAndUninstallsOnlyOurs(self):
        hook = Path(git(self.repo, "rev-parse", "--git-path", "hooks"))
        hook = (hook if hook.is_absolute() else self.repo / hook) / "post-checkout"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
        r = self.sync("install-hook")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't e4's", r.stdout)
        self.assertEqual(self.sync("uninstall-hook").returncode, 1)
        self.assertTrue(hook.exists())
        self.assertEqual(self.sync("install-hook", "--force").returncode, 0)
        self.assertIn("on - syncs", self.sync("status").stdout)
        self.assertEqual(self.sync("uninstall-hook").returncode, 0)
        self.assertFalse(hook.exists())

    def test_postCheckout_ignoresFileCheckoutsAndClones(self):
        self.push_to_base()
        root = Path(self.repo)
        self.assertEqual(sb.post_checkout(root, "a" * 40, "b" * 40, "0"), (0, []))
        self.assertEqual(sb.post_checkout(root, "0" * 40, "b" * 40, "1"), (0, []))
        self.assertFalse((self.repo / "b.txt").exists())

    # ------------------------------------------------------------------ /e4:sync-base words

    def test_words_parsesBranchStrategyAndActions(self):
        self.push_to_base(name="d.txt", msg="dev change", branch="develop")
        code, lines = sb.words(self.repo, "develop")
        self.assertEqual(code, 0, lines)
        self.assertIn("origin/develop", "\n".join(lines))
        self.assertEqual(sb.words(self.repo, "set develop rebase")[0], 0)
        self.assertEqual(git(self.repo, "config", "e4.syncStrategy"), "rebase")
        self.assertIn("status", sb.words(self.repo, "status")[1][0])
        self.assertEqual(sb.words(self.repo, "a b")[0], 2)

    def test_launcher_routesSyncBase(self):
        self.push_to_base()
        r = subprocess.run([sys.executable, str(LAUNCHER), "sync-base", "words", "--project", str(self.repo),
                            "--", "-"], input="", capture_output=True, text=True,
                           env=dict(os.environ, AI_MEMORY_PYDIR=str(PYDIR)))
        self.assertIn("merged origin/main into feature", r.stdout)


if __name__ == "__main__":
    unittest.main()
