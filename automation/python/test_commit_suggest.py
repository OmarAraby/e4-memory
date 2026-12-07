#!/usr/bin/env python3
"""Tests for the commit_suggest.py Stop hook. Stdlib only; each test builds a throwaway repo.

Run: python automation/python/test_commit_suggest.py
"""
from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HOOK = Path(__file__).resolve().parents[2] / "claude-config" / ".claude" / "hooks" / "commit_suggest.py"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "core.autocrlf=false", *args], check=True, capture_output=True)


class CommitSuggestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        git(self.root, "init", "-q", "-b", "main", str(self.repo))
        (self.repo / ".gitignore").write_text("build/\n", encoding="utf-8")
        (self.repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "init")
        # Dirty before the turn, like an uncommitted change the user left behind.
        (self.repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        self.session = uuid.uuid4().hex

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, blocks: list[dict], **payload) -> str:
        transcript = self.root / "transcript.jsonl"
        entries = [{"type": "user", "message": {"content": "do the thing"}},
                   {"type": "assistant", "message": {"content": blocks}}]
        transcript.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
        payload = {"session_id": self.session, "cwd": str(self.repo),
                   "transcript_path": str(transcript), **payload}
        proc = subprocess.run([sys.executable, "-B", str(HOOK)], input=json.dumps(payload),
                              capture_output=True, text=True, cwd=self.repo, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.strip()

    @staticmethod
    def edit(path, tool: str = "Edit") -> dict:
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        return {"type": "tool_use", "name": tool, "input": {key: str(path)}}

    def assertBlocks(self, out: str):
        self.assertEqual(json.loads(out)["decision"], "block")

    def test_edit_inside_repo_asks_for_commit(self):
        self.assertBlocks(self.run_hook([self.edit(self.repo / "app.py")]))

    def test_new_file_inside_repo_asks_for_commit(self):
        (self.repo / "new.py").write_text("y = 1\n", encoding="utf-8")
        self.assertBlocks(self.run_hook([self.edit(self.repo / "new.py", "Write")]))

    def test_edit_outside_repo_is_silent(self):
        outside = self.root / "config" / "statusline.sh"
        outside.parent.mkdir()
        outside.write_text("echo hi\n", encoding="utf-8")
        self.assertEqual(self.run_hook([self.edit(outside)]), "")

    def test_edit_of_ignored_file_is_silent(self):
        (self.repo / "build").mkdir()
        (self.repo / "build" / "out.txt").write_text("z\n", encoding="utf-8")
        self.assertEqual(self.run_hook([self.edit(self.repo / "build" / "out.txt")]), "")

    def test_one_edit_inside_among_outside_edits_asks(self):
        blocks = [self.edit(self.root / "elsewhere.txt"), self.edit(self.repo / "app.py", "MultiEdit")]
        self.assertBlocks(self.run_hook(blocks))

    def test_notebook_edit_inside_repo_asks(self):
        self.assertBlocks(self.run_hook([self.edit(self.repo / "nb.ipynb", "NotebookEdit")]))

    def test_edit_without_path_still_counts(self):
        self.assertBlocks(self.run_hook([{"type": "tool_use", "name": "Edit", "input": {}}]))

    def test_existing_suggestion_is_not_repeated(self):
        blocks = [self.edit(self.repo / "app.py"),
                  {"type": "text", "text": "### Suggested commit (not run)\n`git commit -m \"x\"`"}]
        self.assertEqual(self.run_hook(blocks), "")

    def test_clean_tree_is_silent(self):
        git(self.repo, "checkout", "--", "app.py")
        self.assertEqual(self.run_hook([self.edit(self.repo / "app.py")]), "")

    def test_stop_hook_active_never_loops(self):
        self.assertEqual(self.run_hook([self.edit(self.repo / "app.py")], stop_hook_active=True), "")

    def test_shell_without_tree_change_is_silent(self):
        bash = {"type": "tool_use", "name": "Bash", "input": {"command": "sed -i s/a/b/ ~/x"}}
        self.run_hook([bash])  # first Stop records the tree fingerprint
        self.assertEqual(self.run_hook([bash]), "")

    def test_shell_that_changes_tree_asks(self):
        bash = {"type": "tool_use", "name": "Bash", "input": {"command": "echo"}}
        self.run_hook([bash])
        (self.repo / "app.py").write_text("x = 3\n", encoding="utf-8")
        self.assertBlocks(self.run_hook([bash]))

    def test_not_a_repo_is_silent(self):
        out = self.run_hook([self.edit(self.root / "a.txt")], cwd=str(self.root))
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
