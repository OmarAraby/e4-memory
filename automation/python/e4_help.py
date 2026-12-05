#!/usr/bin/env python3
"""
e4_help.py — Print the e4 reference (every command, hook, setting and script) in a terminal.

The reference is a static, hand-written file: agents-config/.agents/skills/e4-help/SKILL.md, the
same text /e4:help (Claude Code) and the e4-help skill (Copilot, Cursor) show. This script only
prints parts of it; it holds no help text of its own. tests/test_e4_help.py fails CI when a skill,
hook, wrapper command or E4_* switch is missing from that file.

Usage:
    python e4_help.py              # the Commands and Hooks tables
    python e4_help.py sync-base    # one section: a command, a hook, settings, scripts, commands, hooks
    python e4_help.py all          # the whole reference
    python e4_help.py --list       # the names you can look up
Exit 0, or 1 for an unknown name. Stdlib only.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[2] / "agents-config" / ".agents" / "skills" / "e4-help" / "SKILL.md"
MARKER = "<!-- e4-help:reference -->"
OVERVIEW = ("commands", "hooks")
_ADAPTER = re.compile(r"<!-- /?adapter:[\w-]+ -->")


def key(name: str) -> str:
    """Normalise a heading or a user query: `/e4-sync-base [b]`, `e4:sync-base`, `read_guard.py` -> bare name."""
    name = name.strip().split()[0].lower() if name.strip() else ""
    name = re.sub(r"^/?e4[-:]", "", name)
    return re.sub(r"\.(sh|py)$", "", name)


def load(path: Path = REFERENCE) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Return ([(top-level key, section text)], {lookup key: section text}) from the reference."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if MARKER not in text:
        raise ValueError(f"{path}: missing {MARKER}")
    text = _ADAPTER.sub("", text.split(MARKER, 1)[1]).strip("\n")
    tops: list[tuple[str, str]] = []
    lookup: dict[str, str] = {}
    for top in re.split(r"(?m)^(?=## )", text):
        if not top.startswith("## "):
            continue
        tkey = key(top[3:].splitlines()[0])
        tops.append((tkey, top.rstrip()))
        lookup[tkey] = top.rstrip()
        for sub in re.split(r"(?m)^(?=### )", top)[1:]:
            lookup[key(sub[4:].splitlines()[0])] = sub.rstrip()
    return tops, lookup


def render(query: str, path: Path = REFERENCE) -> tuple[int, str]:
    tops, lookup = load(path)
    q = key(query)
    if not q:
        parts = [body for k, body in tops if k in OVERVIEW]
        parts.append("Details: ai-memory.sh help <name>  (a command, a hook, settings, scripts or all)")
        return 0, "\n\n".join(parts)
    if q == "all":
        return 0, "\n\n".join(body for _, body in tops)
    if q in lookup:
        return 0, lookup[q]
    return 1, f"e4: no help for '{query}'. Try one of: {', '.join(sorted(lookup))}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Print the e4 reference (commands, hooks, settings, scripts)")
    ap.add_argument("name", nargs="*", help="a command, hook, settings, scripts or all (default: overview)")
    ap.add_argument("--list", action="store_true", help="list the names you can look up")
    args = ap.parse_args()
    try:
        if args.list:
            code, out = 0, "\n".join(sorted(load()[1]))
        else:
            code, out = render(" ".join(args.name))
    except (OSError, ValueError) as exc:
        code, out = 1, f"e4: error: {exc}"
    # The reference is ASCII (CI checks it); replace anything else rather than crash on cp1252.
    sys.stdout.write(out.encode("ascii", "replace").decode("ascii") + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
