"""/e4:new-task must have the model write the task's content, not leave the script's empty template."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "claude-config/.claude/commands/e4/new-task.md"
SKILL = ROOT / "agents-config/.agents/skills/e4-new-task/SKILL.md"
SECTIONS = ("Goal", "Context", "Acceptance Criteria", "Implementation Plan", "Files Likely Affected")


class NewTaskCommandTests(unittest.TestCase):
    def test_command_and_skill_fill_every_section(self):
        for path in (COMMAND, SKILL):
            text = path.read_text(encoding="utf-8")
            for section in SECTIONS:
                self.assertIn(f"**{section}**", text, f"{path.name} no longer fills {section}")

    def test_command_runs_on_the_session_model(self):
        self.assertNotRegex(COMMAND.read_text(encoding="utf-8"), r"(?m)^model:")


if __name__ == "__main__":
    unittest.main()
