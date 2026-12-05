"""
e4_memdir.py — The one place that names the per-project memory folder.

The folder is `.e4-memory/`. Repos set up before the rename still have `.ai-memory/`; until they
run `migrate_memory_dir.py`, every tool reads and writes the legacy folder instead (read fallback),
so nothing breaks mid-transition. A repo that has both uses `.e4-memory/`.
"""
from __future__ import annotations
from pathlib import Path

MEM_DIR = ".e4-memory"
LEGACY_MEM_DIR = ".ai-memory"
MIGRATE_HINT = "run `python migrate_memory_dir.py --project <repo>` to rename it to .e4-memory/"


def memory_dir(root: Path | str) -> Path:
    """Return <root>/.e4-memory, or <root>/.ai-memory when only the legacy folder exists."""
    root = Path(root)
    new, old = root / MEM_DIR, root / LEGACY_MEM_DIR
    if not new.is_dir() and old.is_dir():
        return old
    return new


def is_legacy(mem: Path) -> bool:
    return mem.name == LEGACY_MEM_DIR


def find_memory_dirs(projects_root: Path) -> list[Path]:
    """Memory folders up to two levels below projects_root, one per project (new name wins)."""
    found: dict[Path, Path] = {}
    for pattern in ("*/{}", "*/*/{}"):
        for name in (LEGACY_MEM_DIR, MEM_DIR):  # new name second, so it overwrites the legacy one
            for memdir in projects_root.glob(pattern.format(name)):
                if memdir.is_dir():
                    found[memdir.parent] = memdir
    return sorted(found.values())
