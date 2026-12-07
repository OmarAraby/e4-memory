#!/usr/bin/env python3
"""
e4_recall.py — Keyword search over a project's memory, so an agent reads only what matches instead
of loading every session, ADR and task.

Owns: splitting .e4-memory/ into searchable units (one per session file, archived ones under
archive/sessions/ included, one per monthly digest in digests/, one per ADR section of
decisions.md, one per task file, one per entry of a legacy session-log.md), ranking them for the
query, and printing short snippets with `path:line` so the agent can open just those lines.
Read-only: it never writes to the memory folder. Respects the legacy .ai-memory/ fallback.

Usage:
    python3 e4_recall.py [--project PATH] [--in sessions|digests|adrs|tasks]... [--limit N] [--] <query...>

Query: words (case-insensitive; a word also matches longer words it starts, so `auth` finds
`authentication`), "quoted phrases", and -word to exclude units containing it.
Ranking: BM25-style term weighting, a bonus for hits in titles/headings and for matching every
term, then newest first on ties.
Exit status: 0 with results or "no matches", 1 on a user error (empty query, no memory folder) with
the reason on stdout prefixed `e4: error`.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e4_memdir import memory_dir  # noqa: E402  (sibling module, path set above)

KINDS = ("sessions", "digests", "adrs", "tasks")
DEFAULT_LIMIT = 8
SNIPPETS_PER_HIT = 2
SNIPPET_WIDTH = 160
MIN_TERM_LEN = 2
STOPWORDS = frozenset("""
a an and are as at be but by did do does for from had has have how i if in into is it its of on or
our so than that the their then there these they this to was we were what when where which who why
will with you your
""".split())

_WORD = re.compile(r"[\w][\w.+#-]*", re.UNICODE)
_ADR_HEAD = re.compile(r"^#{2,3}\s+(ADR-\d+\b.*)$", re.MULTILINE)
_LOG_HEAD = re.compile(r"^##\s+(.+)$", re.MULTILINE)
_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_TITLE_FM = re.compile(r"^title\s*:\s*(.+)$", re.MULTILINE)
_STATUS_FM = re.compile(r"^status\s*:\s*([^#\n]+)", re.MULTILINE)
_HEADING = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)


@dataclass
class Unit:
    kind: str           # sessions | digests | adrs | tasks
    path: Path
    line: int           # 1-based line of the unit's first line in its file
    title: str
    text: str
    order: str          # sort key for recency (newer = larger)
    words: list[str] = field(default_factory=list)


@dataclass
class Query:
    terms: list[str]
    phrases: list[str]
    excluded: list[str]
    label: str = ""

    @property
    def empty(self) -> bool:
        return not (self.terms or self.phrases)


def parse_query(raw: str) -> Query:
    """Split into terms, "quoted phrases" and -excluded words (all lowercased)."""
    phrases = [p.lower().strip() for p in re.findall(r'"([^"]+)"', raw) if p.strip()]
    rest = re.sub(r'"[^"]*"', " ", raw)
    terms, excluded = [], []
    label = " ".join([*rest.split(), *(f'"{p}"' for p in phrases)])
    for tok in rest.split():
        neg = tok.startswith("-") and len(tok) > 1
        for w in _WORD.findall(tok.lower()):
            w = w.strip(".-")
            if len(w) < MIN_TERM_LEN:
                continue
            if neg:
                excluded.append(w)
            elif w not in STOPWORDS and w not in terms:
                terms.append(w)
    # A phrase's words also count as terms, so phrase-only queries still rank by term weight.
    for p in phrases:
        for w in _WORD.findall(p):
            w = w.strip(".-")
            if len(w) >= MIN_TERM_LEN and w not in STOPWORDS and w not in terms:
                terms.append(w)
    return Query(terms, phrases, excluded, label)


def words_of(text: str) -> list[str]:
    """Lowercased words; a compound such as `set-status` or `e4_task.py` also yields its parts."""
    out = []
    for w in _WORD.findall(text.lower()):
        w = w.strip(".-")
        if not w:
            continue
        out.append(w)
        parts = [x for x in re.split(r"[._+#-]+", w) if x]
        if len(parts) > 1:
            out += parts
    return out


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    except OSError:
        return ""


def _blank_frontmatter(text: str) -> str:
    """Replace the YAML front matter with empty lines: its keys would match every file, and the
    title it carries is indexed separately. Line numbers stay the same."""
    m = _FRONTMATTER.match(text)
    return "\n" * m.group(0).count("\n") + text[m.end():] if m else text


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _first_heading(text: str, fallback: str) -> str:
    m = _HEADING.search(text)
    return m.group(1).strip() if m else fallback


def _tldr_unit(kind: str, p: Path) -> Unit:
    text = _read(p)
    tldr = re.search(r"(?im)^\**\s*TL;?DR\**\s*:?\**\s*(.*)$", text)
    title = tldr.group(1).strip() if tldr else ""
    if not title or title.startswith("<!--"):  # unfilled draft or auto-breadcrumb
        title = p.stem
    return Unit(kind, p, 1, title, _blank_frontmatter(text), p.name)


def session_units(mem: Path) -> list[Unit]:
    """Live sessions/ files plus the ones /e4:compact archived under archive/sessions/<month>/."""
    units = []
    files = []
    if (mem / "sessions").is_dir():
        files += (mem / "sessions").glob("*.md")
    if (mem / "archive" / "sessions").is_dir():
        files += (mem / "archive" / "sessions").rglob("*.md")
    for p in sorted(files, key=lambda f: f.name):
        if p.name.lower() == "readme.md":
            continue
        units.append(_tldr_unit("sessions", p))
    legacy = mem / "session-log.md"
    if legacy.is_file():  # pre-Tier-2 repos: one file, one `## ` entry per session (newest last)
        text = _read(legacy)
        heads = list(_LOG_HEAD.finditer(text))
        for i, m in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            units.append(Unit("sessions", legacy, _line_of(text, m.start()), m.group(1).strip(),
                              text[m.start():end], f"0-log-{i:05d}"))
    return units


def digest_units(mem: Path) -> list[Unit]:
    """One unit per monthly digest written by /e4:compact (digests/YYYY-MM.md)."""
    d = mem / "digests"
    if not d.is_dir():
        return []
    return [_tldr_unit("digests", p) for p in sorted(d.glob("*.md")) if p.name.lower() != "readme.md"]


def adr_units(mem: Path) -> list[Unit]:
    path = mem / "decisions.md"
    if not path.is_file():
        return []
    text = _read(path)
    heads = list(_ADR_HEAD.finditer(text))
    units = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[m.start():end]
        body = body.split("\n<!--", 1)[0]  # trailing template comments are not part of the ADR
        num = re.match(r"ADR-(\d+)", m.group(1))
        units.append(Unit("adrs", path, _line_of(text, m.start()), m.group(1).strip(), body,
                          f"{int(num.group(1)):06d}" if num else ""))
    return units


def task_units(mem: Path) -> list[Unit]:
    tasks = mem / "tasks"
    if not tasks.is_dir():
        return []
    units = []
    for p in sorted(tasks.glob("*.md")):
        text = _read(p)
        fm = _FRONTMATTER.match(text)
        fm_text = fm.group(1) if fm else ""
        tm = _TITLE_FM.search(fm_text)
        title = tm.group(1).strip().strip("\"'") if tm else _first_heading(text, p.stem)
        sm = _STATUS_FM.search(fm_text)
        if sm:
            title += f" ({sm.group(1).strip().strip(chr(34) + chr(39))})"
        units.append(Unit("tasks", p, 1, title, _blank_frontmatter(text), p.stem))
    return units


COLLECTORS = {"sessions": session_units, "digests": digest_units, "adrs": adr_units, "tasks": task_units}


def _matches(word: str, term: str) -> bool:
    return word.startswith(term)


def rank(units: list[Unit], q: Query) -> list[tuple[float, Unit]]:
    """Return (score, unit) for units that match, best first."""
    for u in units:
        u.words = words_of(u.text)
    n = len(units) or 1
    avg_len = sum(len(u.words) for u in units) / n or 1.0
    df = {t: sum(1 for u in units if any(_matches(w, t) for w in u.words)) for t in q.terms}
    k1, b = 1.2, 0.75
    scored = []
    for u in units:
        low = u.text.lower()
        if any(any(_matches(w, x) for w in u.words) for x in q.excluded):
            continue
        if q.phrases and not all(p in low for p in q.phrases):
            continue
        title_words = words_of(u.title)
        score, hit_terms = 0.0, 0
        for t in q.terms:
            tf = sum(1 for w in u.words if _matches(w, t))
            if not tf:
                continue
            hit_terms += 1
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(u.words) / avg_len))
            if any(_matches(w, t) for w in title_words):
                score += idf  # a hit in the TL;DR / ADR title / task title is a strong signal
        if not hit_terms and not q.phrases:
            continue
        if q.terms:
            score *= 0.5 + 0.5 * hit_terms / len(q.terms)  # favour units covering every term
            if hit_terms == len(q.terms) and len(q.terms) > 1:
                score += 1.0
        score += 2.0 * len(q.phrases)
        scored.append((score, u))
    scored.sort(key=lambda su: (-round(su[0], 6), _neg(su[1].order)))
    return scored


def _neg(order: str) -> tuple:
    # Newest first on ties: invert the order string character-wise.
    return tuple(-ord(c) for c in order)


def snippets(u: Unit, q: Query, limit: int = SNIPPETS_PER_HIT) -> list[tuple[int, str]]:
    """Best-matching lines of a unit as (absolute line number, trimmed text)."""
    needles = q.terms
    best = []
    for i, line in enumerate(u.text.split("\n")):
        low = line.lower()
        lw = words_of(line)
        hits = sum(1 for t in needles if any(_matches(w, t) for w in lw))
        hits += sum(2 for p in q.phrases if p in low)
        if hits and line.strip() and not line.lstrip().startswith("<!--"):
            best.append((hits, i, line.strip()))
    best.sort(key=lambda h: (-h[0], h[1]))
    picked = sorted(best[:limit], key=lambda h: h[1])
    return [(u.line + i, _trim(text, q)) for _, i, text in picked]


def _trim(text: str, q: Query) -> str:
    text = " ".join(text.split())
    if len(text) <= SNIPPET_WIDTH:
        return text
    low = text.lower()
    pos = min((low.find(t) for t in [*q.phrases, *q.terms] if t in low), default=0)
    start = max(0, min(pos - SNIPPET_WIDTH // 3, len(text) - SNIPPET_WIDTH))
    out = text[start:start + SNIPPET_WIDTH]
    return ("..." if start else "") + out + ("..." if start + SNIPPET_WIDTH < len(text) else "")


def rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def search(root: Path, raw_query: str, kinds: tuple[str, ...] = KINDS,
           limit: int = DEFAULT_LIMIT) -> tuple[int, str]:
    """Return (exit code, report text)."""
    q = parse_query(raw_query)
    if q.empty:
        return 1, ('e4: error: empty query. Usage: e4-recall <keywords> '
                   '(words, "a phrase", -exclude)')
    mem = memory_dir(root)
    if not mem.is_dir():
        return 1, f"e4: error: no {mem.name}/ in {root}; run e4-init first."
    units = [u for k in kinds for u in COLLECTORS[k](mem)]
    hits = rank(units, q)
    shown = hits[:limit]
    label = q.label
    if not shown:
        return 0, (f"e4 recall: no matches for {label} in {rel(mem, root)}/ "
                   f"({len(units)} {'/'.join(kinds)} searched). Try fewer or shorter words.")
    lines = [f"e4 recall: {len(hits)} match{'es' if len(hits) != 1 else ''} for {label} in "
             f"{rel(mem, root)}/ ({len(units)} searched; showing {len(shown)}, best first)"]
    for score, u in shown:
        snips = snippets(u, q)
        at = snips[0][0] if snips else u.line
        lines.append(f"\n[{u.kind[:-1] if u.kind != 'adrs' else 'adr'}] {rel(u.path, root)}:{at}"
                     f" - {_trim(u.title, q)}  (score {score:.1f})")
        lines += [f"    {n}: {s}" for n, s in snips]
    if len(hits) > len(shown):
        lines.append(f"\n... {len(hits) - len(shown)} more; narrow the query or raise --limit.")
    return 0, "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    # The report's own text is ASCII; snippets quote memory files, which may not be, so stdout is
    # UTF-8 (the e4.py launcher decodes UTF-8) instead of a Windows console's legacy code page.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    # add_help/allow_abbrev off and parse_known_args: a query word such as `-http` (exclude) or
    # `--li` must stay query text instead of being read as -h or an abbreviated --limit.
    ap = argparse.ArgumentParser(description="Keyword search over sessions, ADRs and tasks",
                                 add_help=False, allow_abbrev=False)
    ap.add_argument("--help", action="help", help="show this help and exit")
    ap.add_argument("query", nargs="*", help="keywords, \"phrases\", -exclude")
    ap.add_argument("--project", default=".", help="project root (default: .)")
    ap.add_argument("--in", dest="kinds", action="append", choices=KINDS,
                    help="limit to sessions, digests, adrs or tasks (repeatable; default: all)")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"max results (default {DEFAULT_LIMIT})")
    args, extra = ap.parse_known_args(argv)
    args.query += extra
    kinds = tuple(dict.fromkeys(args.kinds)) if args.kinds else KINDS
    code, report = search(Path(args.project).resolve(), " ".join(args.query), kinds,
                          max(1, args.limit))
    print(report)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
