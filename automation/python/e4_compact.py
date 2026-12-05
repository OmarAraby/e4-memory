#!/usr/bin/env python3
"""
e4_compact.py - Fold old session files into one short digest per month, so memory stays small as a
project grows. The summarising is the agent's job (e4-compact skill / /e4:compact); this script
does only the bookkeeping around it.

Owns:
  * selection: which months of .e4-memory/sessions/ are old enough to digest. A month qualifies
    when it is before the current month and holds none of the newest --keep session files
    (default 10), so the files resume and the hooks read are never touched;
  * `draft`: writing digests/YYYY-MM.md with `<!-- e4:fill ... -->` placeholders and a Sources
    list, and printing a condensed bundle of those sessions (TL;DR, decisions, state, blockers,
    next actions; no file lists or commit logs) plus the project's current state, so the agent
    summarises from one output instead of opening every file;
  * `apply`: once a digest has no placeholders left, moving the sessions it lists to
    archive/sessions/YYYY-MM/ (`git mv` when tracked). Originals are archived, never deleted, and
    e4_recall.py still searches them.
Respects the legacy .ai-memory/ fallback. Pre-Tier-2 session-log.md files are left alone.

Usage:
    python3 e4_compact.py [status] [--project PATH] [--keep N]
    python3 e4_compact.py draft [--project PATH] [--keep N] [--month YYYY-MM]... [--max-months N]
    python3 e4_compact.py apply [--project PATH] [--month YYYY-MM]...
    python3 e4_compact.py words [--project PATH] -- "<free text>"   # used by /e4:compact:
        `status` -> status; any YYYY-MM -> draft those months; anything else -> draft

Exit 0 on success or "nothing to compact"; 1 on a user error, reported on stdout as `e4: error`.
Output is ASCII apart from text quoted from memory files (printed as UTF-8).
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e4_memdir import memory_dir  # noqa: E402  (sibling module, path set above)
from generate_status import parse_task  # noqa: E402

SESSION_NAME = re.compile(r"^(\d{4})-(\d{2})-\d{2}-\d{6}-.+\.md$")
MONTH = re.compile(r"^\d{4}-\d{2}$")
DEFAULT_KEEP = 10
DEFAULT_MAX_MONTHS = 3
FILL = "e4:fill"
FIELDS = ("User note", "TL;DR", "Did", "Decisions", "State", "Blockers", "Next actions")
FIELD_CAP = {"Did": 700}
DEFAULT_CAP = 400
_FIELD = re.compile(r"^\*\*([^*]+?)\*\*\s*(?:\([^)]*\))?\s*:?\s*(.*)$")
_SOURCE = re.compile(r"^- `?(\d{4}-\d{2}-\d{2}-\d{6}-[^`\s]+\.md)`?\s*$", re.MULTILINE)
_SECTION_SOURCES = re.compile(r"^\*\*Sources\*\*", re.MULTILINE)

DIGEST = """---
type: digest
period: {month}
sessions: {count}
first: {first}
last: {last}
tags: [digest, memory]
---
# Digest - {month}

**TL;DR**: <!-- e4:fill TL;DR: 2-3 lines, what this month achieved -->

**Outcomes**:
<!-- e4:fill Outcomes: what shipped or changed and still matters, one bullet each -->

**Decisions**:
<!-- e4:fill Decisions: choices made and why (link ADR-NNN when there is one) -->

**Gotchas**:
<!-- e4:fill Gotchas: traps, workarounds and lessons worth remembering -->

**Still open**:
<!-- e4:fill Still open: threads not finished by the end of the month and not done since -->

**Sources** (archived in `{archive}/`):
{sources}
"""
MERGE_NOTE = ("<!-- e4:fill merge: fold the sessions added to Sources below into the sections above, "
              "then delete this line -->")


class UserError(Exception):
    pass


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    except OSError:
        return ""


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def session_files(mem: Path) -> list[Path]:
    d = mem / "sessions"
    return sorted(p for p in d.glob("*.md") if SESSION_NAME.match(p.name)) if d.is_dir() else []


def month_of(path: Path) -> str:
    m = SESSION_NAME.match(path.name)
    return f"{m.group(1)}-{m.group(2)}"


def eligible_months(files: list[Path], keep: int, today: dt.date) -> dict[str, list[Path]]:
    """{month: files} for every month before today's that holds none of the newest `keep` files."""
    kept = {p.name for p in files[-keep:]} if keep > 0 else set()
    by_month: dict[str, list[Path]] = {}
    for p in files:
        by_month.setdefault(month_of(p), []).append(p)
    current = f"{today:%Y-%m}"
    return {m: ps for m, ps in sorted(by_month.items())
            if m < current and not any(p.name in kept for p in ps)}


def digest_path(mem: Path, month: str) -> Path:
    return mem / "digests" / f"{month}.md"


def archive_dir(mem: Path, month: str) -> Path:
    return mem / "archive" / "sessions" / month


def fields(text: str) -> dict[str, str]:
    """`**Field**: value` blocks of a session file (value runs to the next field or heading)."""
    out: dict[str, list[str]] = {}
    cur = None
    in_fence = False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
            cur = None if in_fence else cur
            continue
        if in_fence:
            continue
        m = _FIELD.match(line)
        if m:
            cur = m.group(1).strip()
            out[cur] = [m.group(2)] if m.group(2).strip() else []
            continue
        if line.startswith("#"):
            cur = None
            continue
        if cur is not None and line.strip():
            out[cur].append(line.rstrip())
    return {k: "\n".join(v).strip() for k, v in out.items()}


def _clean(value: str, cap: int) -> str:
    value = re.sub(r"<!--.*?-->", "", value, flags=re.DOTALL).strip()
    if len(value) > cap:
        value = value[:cap].rsplit(" ", 1)[0] + " ...[cut]"
    return value


def condense(path: Path) -> str:
    """The parts of a session worth digesting, a few lines long."""
    text = _read(path)
    lines = [f"### {path.name}"]
    if path.name.endswith("-auto.md") or f"{FILL} TL;DR" in text:
        lines.append("(auto breadcrumb or unfilled draft: no summary was saved)")
        return "\n".join(lines)
    f = fields(text)
    got = False
    for name in FIELDS:
        value = _clean(f.get(name, ""), FIELD_CAP.get(name, DEFAULT_CAP))
        if value and value.lower() not in ("none", "none.", "-", "n/a"):
            lines.append(f"**{name}**: {value}" if "\n" not in value else f"**{name}**:\n{value}")
            got = True
    if not got:  # not in the e4 format: fall back to the start of the body
        body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.DOTALL).strip()
        lines.append(_clean(body, 800))
    return "\n".join(lines)


def current_state(mem: Path, files: list[Path]) -> str:
    """What is true now, so the agent can drop items that were settled later."""
    out = ["## Current state (to judge what is outdated; do not copy it into the digest)"]
    tasks = mem / "tasks"
    rows = [parse_task(p) for p in sorted(tasks.glob("TASK-*.md"))] if tasks.is_dir() else []
    if rows:
        out.append("Tasks: " + "; ".join(f"{t['id']} {t['title']} ({t['status']})" for t in rows[-25:]))
    if files:
        f = fields(_read(files[-1]))
        out.append(f"Newest session {files[-1].name}: {_clean(f.get('TL;DR', ''), 300) or '(no TL;DR)'}")
        nxt = _clean(f.get("Next actions", ""), 400)
        if nxt:
            out.append(f"Its next actions:\n{nxt}")
    return "\n".join(out)


def digest_sources(text: str) -> list[str]:
    m = _SECTION_SOURCES.search(text)
    return _SOURCE.findall(text[m.end():]) if m else []


def _months_arg(months: list[str] | None) -> list[str]:
    for m in months or []:
        if not MONTH.match(m):
            raise UserError(f"--month wants YYYY-MM, got {m!r}")
    return list(dict.fromkeys(months or []))


def _mem(root: Path) -> Path:
    mem = memory_dir(root)
    if not mem.is_dir():
        raise UserError(f"no {mem.name}/ in {root}; run e4-init first.")
    return mem


# --------------------------------------------------------------------------- status
def cmd_status(root: Path, keep: int, today: dt.date) -> str:
    mem = _mem(root)
    files = session_files(mem)
    months = eligible_months(files, keep, today)
    digests = sorted((mem / "digests").glob("*.md")) if (mem / "digests").is_dir() else []
    archived = list((mem / "archive" / "sessions").rglob("*.md")) if (mem / "archive" / "sessions").is_dir() else []
    pending = [d for d in digests if FILL in _read(d)]
    out = [f"e4 compact: {len(files)} session files in {_rel(mem / 'sessions', root)}/, "
           f"{len(digests)} digests, {len(archived)} archived sessions (keeping the newest {keep})."]
    for d in pending:
        out.append(f"Unfinished digest: {_rel(d, root)} still has e4:fill placeholders. "
                   "Fill it, then run `apply`.")
    if months:
        total = sum(len(v) for v in months.values())
        out.append(f"Ready to compact: {total} files in {len(months)} month(s): "
                   + ", ".join(f"{m} ({len(v)})" for m, v in months.items()) + ".")
        out.append("Next: run `draft`, fill each digest, then `apply`.")
    elif not pending:
        out.append("Nothing to compact: every older month is digested, or its files are among the newest kept.")
    return "\n".join(out)


# --------------------------------------------------------------------------- draft
def cmd_draft(root: Path, keep: int, months_arg: list[str], max_months: int, today: dt.date) -> str:
    mem = _mem(root)
    files = session_files(mem)
    ready = eligible_months(files, keep, today)
    if months_arg:
        missing = [m for m in months_arg if m not in ready]
        if missing:
            raise UserError(f"not ready to compact: {', '.join(missing)} (current month, holds one of the "
                            f"newest {keep} sessions, or has no session files). Ready: "
                            f"{', '.join(ready) or 'none'}.")
        chosen = months_arg
    else:
        chosen = list(ready)[:max(1, max_months)]
    if not chosen:
        return cmd_status(root, keep, today)

    out = []
    for month in chosen:
        ps = ready[month]
        dpath = digest_path(mem, month)
        arch = _rel(archive_dir(mem, month), mem)
        names = [p.name for p in ps]
        if dpath.is_file():
            text = _read(dpath)
            have = set(digest_sources(text))
            new = [n for n in names if n not in have]
            if new:
                if not _SECTION_SOURCES.search(text):
                    raise UserError(f"{_rel(dpath, root)} has no **Sources** list; add one or remove the file.")
                if MERGE_NOTE not in text:
                    text = re.sub(r"(?m)^(# .*\n)", lambda mm: mm.group(1) + "\n" + MERGE_NOTE + "\n", text, count=1)
                text = re.sub(r"(?m)^sessions: \d+$", f"sessions: {len(have) + len(new)}", text, count=1)
                text = text.rstrip("\n") + "\n" + "\n".join(f"- {n}" for n in new) + "\n"
                dpath.write_text(text, encoding="utf-8", newline="\n")
                action = f"UPDATE: merge {len(new)} new session(s) into the existing digest"
                shown = [p for p in ps if p.name in new]
            else:
                action = "EXISTS: drafted earlier, not applied yet; finish it"
                shown = ps
        else:
            dpath.parent.mkdir(parents=True, exist_ok=True)
            dpath.write_text(DIGEST.format(
                month=month, count=len(ps), first=ps[0].name[:10], last=ps[-1].name[:10], archive=arch,
                sources="\n".join(f"- {n}" for n in names)), encoding="utf-8", newline="\n")
            action = "NEW"
            shown = ps
        out.append(f"# {month}: {_rel(dpath, root)} [{action}], {len(ps)} sessions")
        out.append("")
        out += [condense(p) + "\n" for p in shown]
    rest = [m for m in ready if m not in chosen]
    head = [f"e4 compact: drafted {len(chosen)} digest(s): {', '.join(chosen)}.",
            "Fill every e4:fill placeholder from the sessions below, then run `apply`."]
    if rest:
        head.append(f"Also ready, for a later run: {', '.join(rest)}.")
    return "\n".join(head + ["", current_state(mem, files), ""] + out).rstrip()


# --------------------------------------------------------------------------- apply
def _tracked(root: Path, path: Path) -> bool:
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", "--", str(path)],
                           capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def _move(root: Path, src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if _tracked(root, src):
        r = subprocess.run(["git", "-C", str(root), "mv", "--", str(src), str(dst)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        if r.returncode == 0:
            return
    shutil.move(str(src), str(dst))


def cmd_apply(root: Path, months_arg: list[str]) -> str:
    mem = _mem(root)
    ddir = mem / "digests"
    digests = sorted(ddir.glob("*.md")) if ddir.is_dir() else []
    if months_arg:
        digests = [d for d in digests if d.stem in months_arg]
        missing = sorted(set(months_arg) - {d.stem for d in digests})
        if missing:
            raise UserError(f"no digest for {', '.join(missing)}; run `draft` first.")
    files = session_files(mem)
    newest = files[-1].name if files else None
    out, moved_total, blocked = [], 0, 0
    for d in digests:
        if not MONTH.match(d.stem):
            continue
        text = _read(d)
        sources = digest_sources(text)
        live = [mem / "sessions" / n for n in sources if (mem / "sessions" / n).is_file()]
        if not live:
            continue
        if FILL in text:
            blocked += 1
            out.append(f"{_rel(d, root)}: still has e4:fill placeholders; nothing moved. Fill it, then re-run.")
            continue
        moved = 0
        for src in live:
            if src.name == newest:
                out.append(f"{_rel(d, root)}: kept {src.name} (it is the newest session).")
                continue
            _move(root, src, archive_dir(mem, d.stem) / src.name)
            moved += 1
        moved_total += moved
        out.append(f"{_rel(d, root)}: archived {moved} session(s) to {_rel(archive_dir(mem, d.stem), root)}/.")
    if not out:
        return "e4 compact: nothing to apply (no digest lists a session still in sessions/)."
    head = f"e4 compact: archived {moved_total} session file(s)."
    if moved_total:
        head += f" Review and commit {_rel(mem, root)}/digests/ and {_rel(mem, root)}/archive/."
    if blocked:
        head += f" {blocked} digest(s) not finished."
    return "\n".join([head, *out])


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Fold old session files into monthly digests")
    ap.add_argument("action", nargs="?", default="status", choices=("status", "draft", "apply", "words"))
    ap.add_argument("text", nargs="*", help="words: the user's request")
    ap.add_argument("--project", default=".", help="project root (default: .)")
    ap.add_argument("--keep", type=int, default=DEFAULT_KEEP,
                    help=f"never digest a month holding one of the newest N sessions (default {DEFAULT_KEEP})")
    ap.add_argument("--month", action="append", help="only this month, YYYY-MM (repeatable)")
    ap.add_argument("--max-months", type=int, default=DEFAULT_MAX_MONTHS,
                    help=f"draft at most N months per run, oldest first (default {DEFAULT_MAX_MONTHS})")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # tests
    args = ap.parse_args(argv)
    root = Path(args.project).resolve()
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    keep = max(1, args.keep)
    try:
        if args.action == "words":
            text = " ".join(args.text)
            if re.search(r"\bstatus\b", text, re.IGNORECASE):
                args.action = "status"
            else:
                args.action = "draft"
                args.month = (args.month or []) + re.findall(r"\b\d{4}-\d{2}\b", text)
        elif args.text:
            raise UserError(f"unexpected argument(s): {' '.join(args.text)}")
        months = _months_arg(args.month)
        if args.action == "draft":
            report = cmd_draft(root, keep, months, args.max_months, today)
        elif args.action == "apply":
            report = cmd_apply(root, months)
        else:
            report = cmd_status(root, keep, today)
    except UserError as e:
        print(f"e4: error: {e}")
        return 1
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
