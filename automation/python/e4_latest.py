#!/usr/bin/env python3
"""
e4_latest.py - Bring the e4 files installed in a project up to the newest e4 version.

Two steps: (1) fast-forward the e4 vault (the repo this script lives in) to its remote default
branch; (2) refresh the copies of e4's own files in the project and in ~/.claude: the /e4:*
commands, hooks, e4-* skills, AGENTS.md / CLAUDE.md and the hook paths in .claude/settings.json.

Never loses the user's work. An installed file is replaced only when its content is exactly a
version e4 once shipped (looked up in the vault's git history). Anything else has the user's edits:
it is kept and listed, and is replaced only when named with `take`, after a backup. .e4-memory/ is
never opened. The vault is only ever fast-forwarded: on another branch, or if it diverged, this stops.

Usage:
    python3 e4_latest.py [run]  [--project PATH] [--take FILE]... [--no-pull]
    python3 e4_latest.py status [--project PATH] [--no-pull]    # fetch and report, change nothing
    python3 e4_latest.py words  [--project PATH] -- "<free text>"  # used by /e4:latest:
                                # "" | status | take <file>...

Exit codes: 0 done / nothing to do, 1 blocked, 2 error. Output is ASCII for Windows consoles.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from e4_sync_base import Git, ascii_text, count, find_root, short_log

PREFIX = "e4 latest:"
VAULT = Path(__file__).resolve().parents[2]
CLAUDE_SRC = "claude-config/.claude/"
COMMANDS_SRC = CLAUDE_SRC + "commands/e4/"
HOOKS_SRC = CLAUDE_SRC + "hooks/"
SETTINGS_SRC = CLAUDE_SRC + "settings.json"
SKILLS_SRC = "agents-config/.agents/skills/"
CONTRACT_SRC = {"project-template/AGENTS.md": "AGENTS.md",
                "project-template/CLAUDE.md": "CLAUDE.md",
                "copilot-config/.github/copilot-instructions.md": ".github/copilot-instructions.md"}
SOURCES = ("claude-config", "agents-config", "project-template", "copilot-config")
FETCH_TIMEOUT = 40  # the e4.py launcher gives the whole run 60 seconds
# The hook commands e4 used to ship; they break when Claude's working directory is a subfolder.
RELATIVE_HOOK = re.compile(r"(bash|python3|python|py) \.claude/hooks/([\w.-]+\.(?:sh|py))")
SCRIPT_NAME = re.compile(r"\.claude/hooks/([\w.-]+\.(?:sh|py))")


class Blocked(Exception):
    """The run can't go on safely; the message says why and what to do."""


# ---------------------------------------------------------------- the vault

def update_vault(g: Git, pull: bool, dry: bool) -> tuple[str, bool, list[str]]:
    """Fast-forward the vault. Return (git ref to install from, whether HEAD moved, report lines)."""
    if not g.ref_exists("HEAD"):
        raise Blocked(f"{g.root} is not a git clone of e4, so there is nothing to update from.")
    if not pull:
        return "HEAD", False, []
    if "origin" not in g.out("remote").split():
        return "HEAD", False, [f"{PREFIX} the vault has no 'origin' remote; using it as it is."]
    r = g.run("fetch", "--quiet", "origin", timeout=FETCH_TIMEOUT)
    lines = []
    if r.returncode != 0:
        reason = (r.stderr.strip().splitlines() or ["unknown error"])[-1]
        lines.append(f"{PREFIX} warning: could not fetch the vault ({ascii_text(reason)}); "
                     "using the last fetched copy.")
    head = g.out("symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD").removeprefix("origin/")
    base = next((b for b in (head, "main", "master") if b and g.ref_exists(f"refs/remotes/origin/{b}")), "")
    if not base:
        return "HEAD", False, lines + [f"{PREFIX} no origin/main found; using the vault as it is."]
    upstream = f"origin/{base}"
    behind = count(g, f"HEAD..{upstream}")
    if dry:
        state = f"{behind} commit(s) behind {upstream}" if behind else f"up to date with {upstream}"
        return upstream, False, lines + [f"{PREFIX} vault is {state}."] + short_log(g, f"HEAD..{upstream}")

    branch = g.out("symbolic-ref", "--short", "-q", "HEAD")
    if branch != base:
        raise Blocked(f"the vault is on {branch or 'a detached HEAD'}, not {base}. Nothing was changed. "
                      f"Switch it first: git -C \"{g.root.as_posix()}\" switch {base}")
    if not behind:
        return "HEAD", False, lines + [f"{PREFIX} vault is up to date with {upstream}."]
    incoming = short_log(g, f"HEAD..{upstream}")
    r = g.run("merge", "--ff-only", "--quiet", upstream)
    if r.returncode != 0:
        why = (f"its {base} has local commits that are not on {upstream}" if count(g, f"{upstream}..HEAD")
               else " ".join((r.stderr or r.stdout).split())[:300])
        raise Blocked(f"could not fast-forward the vault at {g.root.as_posix()}: {why}. Nothing was changed.")
    return "HEAD", True, lines + [f"{PREFIX} vault updated to {upstream} ({behind} new commit(s))."] + incoming


def git_bytes(root: Path, *args: str) -> bytes:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=60)
    if r.returncode != 0:
        raise OSError(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Shipped:
    """The files e4 ships at one git ref, and every version of them it shipped before."""

    def __init__(self, root: Path, ref: str):
        self.root = root
        self.current: dict[str, str] = {}
        for entry in git_bytes(root, "ls-tree", "-r", "-z", ref, "--", *SOURCES).split(b"\0"):
            if entry:
                meta, path = entry.split(b"\t", 1)
                self.current[path.decode("utf-8")] = meta.split()[2].decode()
        # --full-history and -m: a version that only existed on a merged side branch counts too.
        self.past: dict[str, set[str]] = {}
        log = git_bytes(root, "-c", "core.quotepath=off", "log", "--full-history", "-m", "--raw", "--no-abbrev",
                        "--no-renames", "--format=", ref, "--", *SOURCES).decode("utf-8", "replace")
        for line in log.splitlines():
            if line.startswith(":"):
                meta, path = line.split("\t", 1)
                self.past.setdefault(path, set()).add(meta.split()[3])

    def read(self, src: str) -> bytes:
        return git_bytes(self.root, "cat-file", "blob", self.current[src])

    def under(self, prefix: str) -> list[str]:
        return sorted(p for p in self.current if p.startswith(prefix))

    def state(self, src: str, installed: Path) -> str:
        """missing | current | outdated (an older shipped version) | edited (never shipped like this)."""
        if not installed.is_file():
            return "missing"
        lf = installed.read_bytes().replace(b"\r\n", b"\n")
        ids = {blob_id(lf), blob_id(lf.replace(b"\n", b"\r\n"))}
        if self.current[src] in ids:
            return "current"
        return "outdated" if ids & self.past.get(src, set()) else "edited"


# ---------------------------------------------------------------- the installed copies

class Updater:
    def __init__(self, shipped: Shipped, project: Path, home: Path, take: list[str], dry: bool):
        self.shipped, self.project, self.home = shipped, project, home
        self.take, self.dry = take, dry
        self.taken: set[str] = set()
        self.report: list[tuple[str, str]] = []
        self.kept: list[tuple[str, str]] = []
        self.added_hooks: set[str] = set()
        self.found = 0  # e4 files seen in the project
        self.backup_dir: Path | None = None
        self.settings = json.loads(shipped.read(SETTINGS_SRC))
        self.default_hooks = {"e4.py"} | set(SCRIPT_NAME.findall(json.dumps(self.settings["hooks"])))

    def show(self, path: Path) -> str:
        for root, label in ((self.project, ""), (self.home, "~/.claude/")):
            if path.is_relative_to(root):
                return label + path.relative_to(root).as_posix()
        return path.as_posix()

    def backup(self, path: Path) -> None:
        if self.backup_dir is None:
            stamp = dt.datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")
            self.backup_dir = self.home / "e4-backups" / stamp
        root = self.project if path.is_relative_to(self.project) else self.home
        dest = self.backup_dir / ("project" if root == self.project else "home") / path.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)

    def install(self, src: str, dest: Path) -> None:
        if self.dry:
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        is_new = not dest.exists()
        dest.write_bytes(self.shipped.read(src))
        if is_new and dest.suffix == ".sh":
            dest.chmod(0o755)

    def wants(self, shown: str) -> bool:
        hits = [t for t in self.take if shown == t or shown.endswith("/" + t)]
        self.taken.update(hits)
        return bool(hits)

    def refresh(self, src: str, dest: Path, add: bool = False) -> None:
        """Update one installed file; a missing one is created only with `add`."""
        if dest.resolve().is_relative_to(self.shipped.root.resolve()):
            return  # linked to the vault: always current
        state, shown = self.shipped.state(src, dest), self.show(dest)
        if state == "missing":
            if add:
                self.install(src, dest)
                self.report.append(("added", shown))
                if dest.parent == self.project / ".claude" / "hooks":
                    self.added_hooks.add(dest.name)
            return
        if dest.is_relative_to(self.project):
            self.found += 1
        if state == "outdated":
            self.install(src, dest)
            self.report.append(("updated", shown))
        elif state == "edited":
            if self.wants(shown):
                if not self.dry:
                    self.backup(dest)
                self.install(src, dest)
                self.report.append(("replaced", shown))
            else:
                self.kept.append((shown, src))

    def refresh_claude_dir(self, root: Path, is_project: bool) -> None:
        """Commands, hooks and the optional extras in one .claude folder."""
        commands, hooks = self.shipped.under(COMMANDS_SRC), self.shipped.under(HOOKS_SRC)
        targets = {src: root / src.removeprefix(CLAUDE_SRC) for src in self.shipped.under(CLAUDE_SRC)}
        has_commands = any(targets[s].is_file() for s in commands)
        has_hooks = any(targets[s].is_file() for s in hooks)
        for src, dest in targets.items():
            if src == SETTINGS_SRC:
                continue
            add = (src in commands and has_commands) or \
                  (src in hooks and has_hooks and is_project and dest.name in self.default_hooks)
            self.refresh(src, dest, add)

    def refresh_skills(self) -> None:
        root = self.project / ".agents" / "skills"
        has_skills = root.is_dir() and any(root.glob("e4-*/SKILL.md"))
        for src in self.shipped.under(SKILLS_SRC):
            self.refresh(src, root / src.removeprefix(SKILLS_SRC), add=has_skills)

    def refresh_contract(self) -> None:
        if (self.project / ".ai-memory").is_dir() and not (self.project / ".e4-memory").is_dir():
            self.report.append(("note", "memory is still in .ai-memory/, so AGENTS.md and CLAUDE.md were left "
                                        "alone; run migrate_memory_dir.py, then this again"))
            return
        for src, name in CONTRACT_SRC.items():
            dest = self.project / name
            if src not in self.shipped.current or not dest.is_file():
                continue
            text = dest.read_text(encoding="utf-8", errors="replace")
            if not re.search(r"\.(e4|ai)-memory|/e4[:-]", text):
                continue  # the user's own file, not e4's
            if name == "CLAUDE.md" and not (self.project / "AGENTS.md").is_file():
                continue  # today's template only imports AGENTS.md; without it the contract would vanish
            self.refresh(src, dest)

    def refresh_settings(self) -> None:
        """Make e4's relative hook commands work from subfolders, and wire hooks added by this run."""
        path = self.project / ".claude" / "settings.json"
        if not path.is_file():
            if self.added_hooks:
                self.report.append(("note", "no .claude/settings.json, so the hooks are not wired; run /e4:init"))
            return
        raw = path.read_bytes().decode("utf-8-sig", errors="surrogateescape")
        try:
            data = json.loads(raw)
            commands = list(hook_commands(data))
        except (ValueError, AttributeError, TypeError):
            self.report.append(("note", ".claude/settings.json is not a valid hooks file; left alone"))
            return
        shipped_hooks = {Path(s).name for s in self.shipped.under(HOOKS_SRC)}
        text, rewired = raw, 0
        # Replace the command strings in the text, so the user's formatting stays as it was.
        for old in dict.fromkeys(commands):
            m = RELATIVE_HOOK.fullmatch(old)
            if m and m.group(2) in shipped_hooks:
                new = text.replace(json.dumps(old), json.dumps(rooted(*m.groups())))
                rewired += new != text
                text = new
        wired = self.wire_added(json.loads(text))
        if wired:
            text = json.dumps(wired[0], indent=2, ensure_ascii=False) + "\n"
        if text == raw:
            return
        if not self.dry:
            self.backup(path)
            path.write_bytes(text.encode("utf-8", errors="surrogateescape"))
        if rewired:
            self.report.append(("rewired", f".claude/settings.json: {rewired} hook command(s) now work "
                                           "from subfolders too"))
        if wired:
            self.report.append(("wired", f".claude/settings.json: {', '.join(wired[1])}"))

    def wire_added(self, data: dict) -> tuple[dict, list[str]] | None:
        """Add shipped entries for hooks this run added. A hook that was already installed but is
        not wired was unwired by the user, so it stays that way."""
        others = ""
        for p in (self.project / ".claude" / "settings.local.json", self.home / "settings.json"):
            if p.is_file():
                others += p.read_text(encoding="utf-8", errors="replace")
        known = set(SCRIPT_NAME.findall(json.dumps(data) + others))
        names = []
        for event, groups in self.settings["hooks"].items():
            for group in groups:
                new = [h for h in group["hooks"] for n in SCRIPT_NAME.findall(h["command"])
                       if n in self.added_hooks and n not in known]
                if new:
                    data.setdefault("hooks", {}).setdefault(event, []).append({**group, "hooks": new})
                    names += [n for h in new for n in SCRIPT_NAME.findall(h["command"])]
        return (data, names) if names else None

    def run(self) -> None:
        if self.project.resolve() != self.shipped.root.resolve():
            self.refresh_claude_dir(self.project / ".claude", is_project=True)
            self.refresh_skills()
            self.refresh_contract()
            self.refresh_settings()
        if self.home.resolve() != (self.project / ".claude").resolve():
            self.refresh_claude_dir(self.home, is_project=False)


def hook_commands(data: dict):
    for groups in (data.get("hooks") or {}).values():
        for group in groups or []:
            for hook in group.get("hooks") or []:
                if isinstance(hook.get("command"), str):
                    yield hook["command"]


def rooted(interpreter: str, script: str) -> str:
    """The shipped form of a hook command, independent of the working directory."""
    if script.endswith(".sh"):  # the shell hooks read .e4-memory/ relative to the project root
        return f'cd "$CLAUDE_PROJECT_DIR" && {interpreter} .claude/hooks/{script}'
    return f'{interpreter} "$CLAUDE_PROJECT_DIR/.claude/hooks/{script}"'


# ---------------------------------------------------------------- entry points

def summary(u: Updater) -> list[str]:
    lines = []
    if u.report:
        lines.append(f"{PREFIX} {'would change' if u.dry else 'changed'}:")
        lines += [f"  {kind:<9}{ascii_text(what)}" for kind, what in u.report]
    elif u.found:
        lines.append(f"{PREFIX} installed e4 files need no update.")
    if u.project.resolve() == u.shipped.root.resolve():
        lines.append(f"{PREFIX} this folder is the vault itself; run it inside a project to update that project.")
    elif not u.found:
        lines.append(f"{PREFIX} no e4 files found in {ascii_text(u.project.as_posix())}; /e4:init sets a project up.")
    if u.kept:
        lines.append(f"{PREFIX} kept, because they have your edits (new version not applied):")
        lines += [f"  kept     {ascii_text(shown)}  (new: {src})" for shown, src in u.kept]
        lines.append("  To replace one with the new version (your copy is backed up): take <file>")
        if Git(u.shipped.root).out("rev-parse", "--is-shallow-repository") == "true":
            lines.append("  The vault is a shallow clone, so older e4 versions can look like edits here. "
                         "Fix: git fetch --unshallow")
    for name in u.take:
        if name not in u.taken:
            lines.append(f"{PREFIX} take: '{ascii_text(name)}' is not one of the kept files.")
    if u.backup_dir:
        lines.append(f"{PREFIX} backups: {ascii_text(u.backup_dir.as_posix())}")
    return lines


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("run", "status", "words"):
        argv.insert(0, "run")
    ap = argparse.ArgumentParser(description="Update the vault and the e4 files installed in a project")
    ap.add_argument("command", choices=("run", "status", "words"))
    ap.add_argument("text", nargs="*", help="words: the user's text")
    ap.add_argument("--project", default=".", help="project root (default: .)")
    ap.add_argument("--claude-home", default=os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude"),
                    help="default: $CLAUDE_CONFIG_DIR, else ~/.claude")
    ap.add_argument("--take", action="append", default=[], metavar="FILE",
                    help="replace this edited file with the new version (backs it up)")
    ap.add_argument("--no-pull", action="store_true", help="use the vault as it is")
    args = ap.parse_args(argv)

    dry, take = args.command == "status", list(args.take)
    if args.command == "words":
        try:  # posix=False would keep the quotes; protect Windows backslashes instead
            words = shlex.split(" ".join(args.text).replace("\\", "/"))
        except ValueError:
            words = " ".join(args.text).split()
        if [w.lower() for w in words] == ["status"]:
            dry = True
        elif words and words[0].lower() == "take" and len(words) > 1:
            take += words[1:]
        elif words:
            print("e4: error: usage: /e4:latest [status | take <file>...]")
            return 2
    elif args.text:
        ap.error("unexpected arguments: " + " ".join(args.text))
    take = [t.replace("\\", "/").removeprefix("./") for t in take]

    project = Path(args.project).resolve()
    if not project.is_dir():
        print(f"e4: error: {ascii_text(str(project))} is not a folder.")
        return 2
    if not (project / ".claude").is_dir() and not (project / ".e4-memory").is_dir():
        project = (find_root(str(project)) or project).resolve()
    try:
        ref, moved, lines = update_vault(Git(VAULT), pull=not args.no_pull, dry=dry)
        if lines:
            print("\n".join(lines), flush=True)
        if moved:  # finish with the script that was just pulled, not this older one
            cmd = [sys.executable, str(Path(__file__).resolve()), "run", "--no-pull",
                   "--project", str(project), "--claude-home", args.claude_home]
            return subprocess.run(cmd + [f"--take={t}" for t in take]).returncode
        updater = Updater(Shipped(VAULT, ref), project, Path(args.claude_home).expanduser().resolve(), take, dry)
        updater.run()
    except Blocked as exc:
        print(f"{PREFIX} blocked - {ascii_text(str(exc))}")
        return 1
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"e4: error: {ascii_text(str(exc))}. Files already updated are fine; run it again.")
        return 2
    print("\n".join(summary(updater)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
