"""The /e4:help reference is hand-written, so these tests fail when something e4 ships is missing from it.

Covered: every e4 skill/command, every file in the Claude hooks folder, every script wired in the
shipped settings.json, the git post-checkout hook, every ai-memory.sh / Ai-Memory.ps1 subcommand and
every E4_* environment switch or e4.* git config the hooks and scripts read. Plus e4_help.py itself.
"""
from __future__ import annotations
import json
import re
import unittest

from _util import ROOT, PYDIR, SKILLS, run_script
import e4_help  # noqa: E402  (PYDIR is put on sys.path by _util)

HELP = SKILLS / "e4-help" / "SKILL.md"
HOOKS = ROOT / "claude-config" / ".claude" / "hooks"
SETTINGS = ROOT / "claude-config" / ".claude" / "settings.json"
COMMAND = ROOT / "claude-config" / ".claude" / "commands" / "e4" / "help.md"
BASH = ROOT / "automation" / "bash" / "ai-memory.sh"
PS1 = ROOT / "automation" / "powershell" / "Ai-Memory.ps1"
# An E4_* variable read from the environment: os.environ.get("E4_X"), os.environ["E4_X"], $E4_X / ${E4_X}.
ENV_READ = re.compile(r"""environ(?:\.get\(|\[)\s*["'](E4_[A-Z_]+)["']|\$\{?(E4_[A-Z_]+)""")
ADD_IT ="Add it to agents-config/.agents/skills/e4-help/SKILL.md, then run sync_agent_adapters.py."


def section(text: str, heading: str) -> str:
    """Text of the `## heading` section (up to the next `## `)."""
    m = re.search(rf"(?ms)^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text)
    return m.group(1) if m else ""


class HelpCoversEverything(unittest.TestCase):
    longMessage = False  # show only our "add it to ..." message, not the whole section

    @classmethod
    def setUpClass(cls):
        cls.text = HELP.read_text(encoding="utf-8")
        cls.tops, cls.lookup = e4_help.load(HELP)

    def test_everySkill_hasOverviewRowAndDetailSection(self):
        commands, details = section(self.text, "Commands"), section(self.text, "Command details")
        for skill in sorted(p.name for p in SKILLS.iterdir() if p.is_dir()):
            name = skill.removeprefix("e4-")
            with self.subTest(skill=skill):
                self.assertRegex(commands, rf"(?m)^\| `/e4-{re.escape(name)}[ `]",
                                 f"{skill} has no row in the Commands table. {ADD_IT}")
                self.assertRegex(details, rf"(?m)^### /e4-{re.escape(name)}\b",
                                 f"{skill} has no '### /e4-{name}' section. {ADD_IT}")

    def test_everyHookFile_hasOverviewRowAndDetailSection(self):
        hooks, details = section(self.text, "Hooks"), section(self.text, "Hook details")
        for f in sorted(p.name for p in HOOKS.iterdir() if p.suffix in (".sh", ".py")):
            with self.subTest(hook=f):
                self.assertIn(f"| `{f}` |", hooks, f"{f} has no row in the Hooks table. {ADD_IT}")
                self.assertRegex(details, rf"(?m)^### {re.escape(f)}$", f"{f} has no '### {f}' section. {ADD_IT}")

    def test_everyWiredHook_isDocumentedWithItsEvent(self):
        hooks = section(self.text, "Hooks")
        wired = json.loads(SETTINGS.read_text(encoding="utf-8"))["hooks"]
        for event, entries in wired.items():
            for entry in entries:
                for h in entry["hooks"]:
                    script = re.search(r"[\w-]+\.(?:sh|py)", h["command"]).group(0)
                    with self.subTest(event=event, script=script):
                        row = next((ln for ln in hooks.splitlines() if ln.startswith(f"| `{script}` |")), "")
                        self.assertIn(event, row, f"Hooks table row for {script} should name {event}")
                        self.assertTrue(row.rstrip(" |").endswith("on"), f"{script} is wired by default: mark it 'on'")

    def test_gitPostCheckoutHook_isDocumented(self):
        self.assertIn("post-checkout", self.lookup)
        self.assertIn("git `post-checkout`", section(self.text, "Hooks"))

    def test_everyWrapperSubcommand_isInScripts(self):
        scripts = section(self.text, "Scripts")
        bash = set(re.findall(r"(?m)^  ([a-z][\w-]*)\)", BASH.read_text(encoding="utf-8")))
        ps1 = set(re.findall(r'(?m)^  "([a-z][\w-]*)" \{', PS1.read_text(encoding="utf-8")))
        self.assertEqual(bash, ps1, "ai-memory.sh and Ai-Memory.ps1 offer different subcommands")
        for cmd in sorted(bash):
            with self.subTest(cmd=cmd):
                self.assertRegex(scripts, rf"(?m)^\| `{re.escape(cmd)}[ `]", f"wrapper '{cmd}' missing. {ADD_IT}")

    def test_everySwitch_isInSettings(self):
        settings = section(self.text, "Settings")
        sources = [*HOOKS.iterdir(), *PYDIR.glob("*.py")]
        found_env, found_git = set(), set()
        for f in sources:
            if f.name.startswith("test_") or f.name == "smoke_test.py" or f.suffix not in (".sh", ".py"):
                continue
            src = f.read_text(encoding="utf-8")
            for py_name, sh_name in ENV_READ.findall(src):
                found_env.add(py_name or sh_name)
            found_git |= set(re.findall(r"""["'](e4\.(?!py\b)[a-zA-Z]+)["']""", src))
        self.assertTrue(found_env and found_git, "switch scan found nothing; fix the regexes")
        for name in sorted(found_env | found_git):
            with self.subTest(switch=name):
                self.assertIn(f"`{name}`", settings, f"{name} is read by e4 but not in ## Settings. {ADD_IT}")

    def test_reference_isAscii_forWindowsConsoles(self):
        bad = sorted({c for c in self.text if ord(c) > 127})
        self.assertEqual(bad, [], "keep the help reference ASCII (it is printed to cp1252 consoles)")

    def test_claudeCommand_pinnedToHaikuAndNeedsNoTools(self):
        cmd = COMMAND.read_text(encoding="utf-8")
        self.assertRegex(cmd, r"(?m)^model: haiku$")
        self.assertIn("/e4:sync-base", cmd)
        self.assertNotIn("```!", cmd, "help is static: it must not run a script")


class HelpScript(unittest.TestCase):
    def test_noName_printsOverviewTables(self):
        r = run_script("e4_help.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("## Commands", r.stdout)
        self.assertIn("## Hooks", r.stdout)
        self.assertNotIn("### ", r.stdout)

    def test_name_anySpelling_printsThatSectionOnly(self):
        for q in ("sync-base", "/e4:sync-base", "e4-sync-base"):
            r = run_script("e4_help.py", q)
            self.assertEqual(r.returncode, 0)
            self.assertTrue(r.stdout.startswith("### /e4-sync-base"), r.stdout[:80])
            self.assertNotIn("### /e4-recall", r.stdout)
        r = run_script("e4_help.py", "read_guard.py")
        self.assertTrue(r.stdout.startswith("### read_guard.py"))

    def test_all_printsEverySection(self):
        r = run_script("e4_help.py", "all")
        for heading in ("## Commands", "## Hooks", "## Command details", "## Hook details", "## Settings", "## Scripts"):
            self.assertIn(heading, r.stdout)
        self.assertNotIn("adapter:", r.stdout)

    def test_unknownName_exits1AndListsNames(self):
        r = run_script("e4_help.py", "nope")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sync-base", r.stdout)


if __name__ == "__main__":
    unittest.main()
