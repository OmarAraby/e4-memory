#!/usr/bin/env python3
"""
migrate_memory_dir.py — Rename a repo's legacy .ai-memory/ folder to .e4-memory/.

For each project it:
  1. moves .ai-memory/ to .e4-memory/ — with `git mv` when the folder has tracked files (history
     follows the rename, and the rename is staged), else a plain rename;
  2. rewrites `.ai-memory` to `.e4-memory` in the repo's agent entry points and git config files
     (AGENTS.md, CLAUDE.md, .gitignore, .gitattributes, Copilot/Cursor instructions, installed e4
     skills and /e4:* commands). Files that already mention .e4-memory are current copies and
     are left alone, as are the memory notes themselves (session files are immutable);
  3. reports installed hooks that still only know .ai-memory/ (refresh them with
     `e4_doctor.py --fix`). Hooks from this version read either folder.

Nothing is committed: review `git status` and commit the rename yourself.
Idempotent: a repo that already has .e4-memory/ (and no .ai-memory/) is reported and skipped.

Usage:
    python migrate_memory_dir.py --project C:\\code\\myapp [--dry-run]
    python migrate_memory_dir.py --projects-root C:\\code [--dry-run]   # every repo 1-2 levels down

Exit code: 1 if any project could not be migrated, else 0.
"""
from __future__ import annotations
import argparse
import io
import shutil
import subprocess
import sys
from pathlib import Path

from e4_memdir import LEGACY_MEM_DIR, MEM_DIR

# Files (relative to the repo root, globs allowed) whose `.ai-memory` mentions are rewritten.
REWRITE_GLOBS = ["AGENTS.md", "CLAUDE.md", ".gitignore", ".gitattributes",
                 ".github/copilot-instructions.md", ".github/instructions/*.md",
                 ".cursor/rules/*.mdc", ".cursorrules",
                 ".agents/skills/e4-*/SKILL.md", ".claude/commands/e4/*.md"]


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def tracked(root: Path, rel: str) -> bool:
    r = git(root, "ls-files", "--", rel)
    return r.returncode == 0 and bool(r.stdout.strip())


def rewrite_refs(root: Path, dry_run: bool) -> list[str]:
    changed = []
    seen = set()
    for pattern in REWRITE_GLOBS:
        for f in sorted(root.glob(pattern)):
            if f in seen or not f.is_file():
                continue
            seen.add(f)
            data = f.read_bytes()
            if MEM_DIR.encode() in data:
                continue  # already a post-rename copy (its .ai-memory mentions are deliberate)
            new = data.replace(LEGACY_MEM_DIR.encode(), MEM_DIR.encode())
            if new != data:
                changed.append(f.relative_to(root).as_posix())
                if not dry_run:
                    f.write_bytes(new)  # bytes in, bytes out: keeps CRLF/LF and encoding as-is
    return changed


def stale_hooks(root: Path, home: Path) -> list[Path]:
    """Installed hook scripts that mention .ai-memory but not .e4-memory (pre-rename copies)."""
    out = []
    for d in dict.fromkeys([root / ".claude" / "hooks", home / ".claude" / "hooks"]):
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if f.suffix in (".sh", ".py") and f.is_file():
                text = f.read_text(encoding="utf-8", errors="replace")
                if LEGACY_MEM_DIR in text and MEM_DIR not in text:
                    out.append(f)
    return out


def migrate(root: Path, dry_run: bool, home: Path) -> bool:
    old, new = root / LEGACY_MEM_DIR, root / MEM_DIR
    tag = "[dry-run] " if dry_run else ""
    if not old.is_dir():
        state = "already uses .e4-memory/" if new.is_dir() else "has no e4 memory folder"
        print(f"{root}: {state} - nothing to migrate")
        return True
    if new.exists():
        if new.is_dir() and not any(new.iterdir()):
            if not dry_run:
                new.rmdir()
        else:
            print(f"{root}: ERROR both {LEGACY_MEM_DIR}/ and {MEM_DIR}/ exist - merge them by hand, "
                  f"then delete {LEGACY_MEM_DIR}/")
            return False

    in_git = git(root, "rev-parse", "--is-inside-work-tree").stdout.strip() == "true"
    if in_git and tracked(root, LEGACY_MEM_DIR):
        how = "git mv"
        if not dry_run:
            # git mv renames the whole directory on disk, so untracked files inside (the
            # gitignored active-tasks.md) move along with the tracked ones.
            r = git(root, "mv", LEGACY_MEM_DIR, MEM_DIR)
            if r.returncode != 0:
                print(f"{root}: ERROR git mv failed: {(r.stderr or r.stdout).strip()}")
                return False
    else:
        how = "rename"
        if not dry_run:
            shutil.move(str(old), str(new))
    print(f"{root}: {tag}moved {LEGACY_MEM_DIR}/ -> {MEM_DIR}/ ({how})")

    for rel in rewrite_refs(root, dry_run):
        print(f"  {tag}updated references in {rel}")

    for f in stale_hooks(root, home):
        print(f"  WARN {f} only knows {LEGACY_MEM_DIR}/ - refresh installed hooks with "
              f"`python e4_doctor.py --project {root} --fix`")
    print("  Review `git status`, then commit the rename. Rebuild vault dashboards "
          "(`Ai-Memory.ps1 sync` / `ai-memory.sh sync`) so their links point at .e4-memory/.")
    return True


def find_projects(projects_root: Path) -> list[Path]:
    hits = list(projects_root.glob(f"*/{LEGACY_MEM_DIR}")) + list(projects_root.glob(f"*/*/{LEGACY_MEM_DIR}"))
    return sorted({p.parent for p in hits if p.is_dir()})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rename legacy .ai-memory/ to .e4-memory/")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--project", help="project root (default: current directory)")
    group.add_argument("--projects-root", help="migrate every repo one or two levels below this folder")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    args = ap.parse_args(argv)

    home = Path.home()
    if args.projects_root:
        roots = find_projects(Path(args.projects_root).expanduser().resolve())
        if not roots:
            print(f"No {LEGACY_MEM_DIR}/ folders under {args.projects_root} - nothing to migrate")
            return 0
    else:
        roots = [Path(args.project or ".").expanduser().resolve()]
    ok = True
    for root in roots:
        ok = migrate(root, args.dry_run, home) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
