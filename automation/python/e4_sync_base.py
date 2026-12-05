#!/usr/bin/env python3
"""
e4_sync_base.py - Bring the current branch up to date with the project's base branch
(main / master / develop / whatever the project names), safely.

Owns: fetching the base branch, fast-forwarding the local base branch, and merging (default) or
rebasing it into the current branch; installing an opt-in git `post-checkout` hook that does this
on every branch switch. It never discards work: it refuses on uncommitted changes (unless
--autostash), never force-pushes or resets, and on a conflict it aborts the merge/rebase so the
tree is exactly as before, then lists the conflicting files.

Usage:
    python3 e4_sync_base.py [run] [--project PATH] [--base BRANCH] [--remote NAME]
                            [--strategy merge|rebase] [--autostash]
    python3 e4_sync_base.py status      [--project PATH]   # base, strategy, hook, how far behind
    python3 e4_sync_base.py set-base BRANCH [--strategy merge|rebase] [--project PATH]
    python3 e4_sync_base.py install-hook | uninstall-hook [--project PATH] [--force]
    python3 e4_sync_base.py words "<free text>" [--project PATH]  # used by /e4:sync-base
    python3 e4_sync_base.py post-checkout PREV NEW FLAG          # called by the git hook

Base branch, first match wins: --base, $E4_BASE_BRANCH, `git config e4.baseBranch`, the remote's
default branch (origin/HEAD), then main, master, develop. Strategy: --strategy, then
`git config e4.syncStrategy`, else merge. A rebase is refused (merge is used instead) when the
branch already has pushed commits, because rewriting them would need a force-push.

Exit codes: 0 synced / up to date / skipped, 1 blocked (dirty tree, conflict, diverged), 2 error.
Output is ASCII so Windows consoles can print it.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

FALLBACK_BASES = ("main", "master", "develop")
STRATEGIES = ("merge", "rebase")
HOOK_MARKER = "# e4-sync-base hook"
NULL_SHA = re.compile(r"^0+$")
PREFIX = "e4 sync-base:"
MAX_LOG = 5


class Git:
    """Thin runner for git in one repository; never raises on a git failure."""

    def __init__(self, root: Path):
        self.root = root

    def run(self, *args: str, timeout: int = 60) -> subprocess.CompletedProcess:
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_EDITOR="true", LC_ALL="C")
        try:
            return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", env=env, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return subprocess.CompletedProcess(["git", *args], 128, "", str(exc))

    def out(self, *args: str) -> str:
        r = self.run(*args)
        return r.stdout.strip() if r.returncode == 0 else ""

    def ok(self, *args: str) -> bool:
        return self.run(*args).returncode == 0

    def ref_exists(self, ref: str) -> bool:
        return bool(ref) and self.ok("rev-parse", "--verify", "-q", ref + "^{commit}")

    def git_path(self, name: str) -> Path:
        p = Path(self.out("rev-parse", "--git-path", name))
        return p if p.is_absolute() else self.root / p

    def config(self, key: str) -> str:
        return self.out("config", "--get", key)


def find_root(project: str) -> Path | None:
    start = Path(project).resolve()
    r = Git(start).run("rev-parse", "--show-toplevel")
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def valid_branch_name(g: Git, name: str) -> bool:
    return bool(name) and not name.startswith("-") and g.ok("check-ref-format", "--branch", name)


def resolve_remote(g: Git, explicit: str = "") -> str:
    remotes = g.out("remote").split()
    for name in (explicit, os.environ.get("E4_BASE_REMOTE", ""), g.config("e4.baseRemote"), "origin"):
        if name and name in remotes:
            return name
    return remotes[0] if len(remotes) == 1 else ""


def resolve_base(g: Git, remote: str, explicit: str = "") -> tuple[str, str]:
    """Return (base branch name, where it came from); name is '' if nothing fits."""
    for name, source in ((explicit, "--base"), (os.environ.get("E4_BASE_BRANCH", ""), "E4_BASE_BRANCH"),
                         (g.config("e4.baseBranch"), "git config e4.baseBranch")):
        if name.strip():
            return name.strip(), source
    if remote:
        head = g.out("symbolic-ref", "--short", "-q", f"refs/remotes/{remote}/HEAD")
        if head.startswith(remote + "/"):
            return head[len(remote) + 1:], f"{remote}/HEAD"
    for name in FALLBACK_BASES:
        if g.ref_exists(f"{remote}/{name}" if remote else name) or g.ref_exists(name):
            return name, "default (main/master/develop)"
    return "", ""


def resolve_strategy(g: Git, explicit: str = "") -> str:
    s = (explicit or g.config("e4.syncStrategy") or "merge").strip().lower()
    return s if s in STRATEGIES else "merge"


def operation_in_progress(g: Git) -> str:
    checks = (("MERGE_HEAD", "a merge"), ("rebase-merge", "a rebase"), ("rebase-apply", "a rebase/am"),
              ("CHERRY_PICK_HEAD", "a cherry-pick"), ("REVERT_HEAD", "a revert"), ("BISECT_LOG", "a bisect"))
    return next((label for name, label in checks if g.git_path(name).exists()), "")


def is_dirty(g: Git) -> bool:
    return bool(g.out("status", "--porcelain", "--untracked-files=no"))


def conflicted_files(g: Git) -> list[str]:
    return [f for f in g.out("diff", "--name-only", "--diff-filter=U").splitlines() if f]


def count(g: Git, rng: str) -> int:
    try:
        return int(g.out("rev-list", "--count", rng) or 0)
    except ValueError:
        return 0


def has_pushed_commits(g: Git, upstream: str) -> bool:
    """True if the branch's own commits (not in the base) are already on its remote branch."""
    tracking = g.out("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    return bool(tracking) and g.ref_exists(tracking) and bool(g.out("rev-list", "-1", tracking, "--not", upstream))


def fetch_base(g: Git, remote: str, base: str) -> str:
    """Fetch remote/base; return a warning ('' on success)."""
    r = g.run("fetch", "--quiet", "--no-tags", remote, f"+refs/heads/{base}:refs/remotes/{remote}/{base}",
              timeout=90)
    if r.returncode == 0:
        return ""
    reason = (r.stderr.strip().splitlines() or ["unknown error"])[-1]
    return f"could not fetch {remote}/{base} ({reason}); using the last fetched copy"


def fast_forward_local_base(g: Git, remote: str, base: str) -> None:
    """Move the local base branch to remote/base when that is a fast-forward. git itself refuses
    a non-fast-forward or a branch checked out in any worktree, so this can't lose work."""
    if remote and g.ref_exists(f"refs/heads/{base}") and g.ref_exists(f"refs/remotes/{remote}/{base}"):
        g.run("fetch", "--quiet", ".", f"refs/remotes/{remote}/{base}:refs/heads/{base}")


def short_log(g: Git, rng: str) -> list[str]:
    lines = g.out("log", "--no-merges", "--format=%h %s", f"-{MAX_LOG}", rng).splitlines()
    return [f"    {ascii_text(ln)}" for ln in lines]


def ascii_text(text: str) -> str:
    return text.encode("ascii", "replace").decode("ascii")


def sync(root: Path, base_arg: str = "", remote_arg: str = "", strategy_arg: str = "",
         autostash: bool = False, from_hook: bool = False) -> tuple[int, list[str]]:
    """Do the sync; return (exit code, report lines)."""
    g = Git(root)
    busy = operation_in_progress(g)
    if busy:
        return (0 if from_hook else 1), [f"{PREFIX} skipped - {busy} is in progress. Finish or abort it first."]
    branch = g.out("symbolic-ref", "--short", "-q", "HEAD")
    if not branch:
        return 0, [f"{PREFIX} skipped - HEAD is detached (no branch to update)."]
    if base_arg and not valid_branch_name(g, base_arg):
        return 2, [f"e4: error: '{ascii_text(base_arg)}' is not a valid branch name."]
    remote = resolve_remote(g, remote_arg)
    base, source = resolve_base(g, remote, base_arg)
    if not base:
        return 2, [f"e4: error: no base branch found (tried origin/HEAD, {', '.join(FALLBACK_BASES)}). "
                   "Set one: e4_sync_base.py set-base <branch>"]
    lines: list[str] = []
    if remote:
        warning = fetch_base(g, remote, base)
        if warning:
            lines.append(f"{PREFIX} warning: {ascii_text(warning)}")
    upstream = f"{remote}/{base}" if remote and g.ref_exists(f"refs/remotes/{remote}/{base}") else base
    if not g.ref_exists(upstream):
        return 2, lines + [f"e4: error: base branch '{base}' ({source}) not found locally or on "
                           f"{remote or 'any remote'}. Set the right one: e4_sync_base.py set-base <branch>"]

    if branch == base:
        behind = count(g, f"HEAD..{upstream}")
        if upstream == base or behind == 0:
            return 0, lines + [f"{PREFIX} {branch} is up to date with {upstream}."]
        if is_dirty(g) and not autostash:
            return 1, lines + [f"{PREFIX} blocked - uncommitted changes; {branch} is {behind} commit(s) "
                               f"behind {upstream}. Commit or stash, or rerun with --autostash."]
        incoming = short_log(g, f"HEAD..{upstream}")
        r = g.run("merge", "--ff-only", "--quiet", *(["--autostash"] if autostash else []), upstream)
        if r.returncode != 0:
            return 1, lines + [f"{PREFIX} blocked - {branch} has local commits that aren't on {upstream} "
                               "(diverged). Not touching it; push or reconcile it yourself."]
        return 0, lines + [f"{PREFIX} fast-forwarded {branch} to {upstream} ({behind} new commit(s))."] + incoming

    fast_forward_local_base(g, remote, base)
    behind = count(g, f"HEAD..{upstream}")
    if behind == 0:
        return 0, lines + [f"{PREFIX} {branch} already has everything from {upstream}."]
    if is_dirty(g) and not autostash:
        return 1, lines + [f"{PREFIX} blocked - uncommitted changes in {branch}; it is {behind} commit(s) "
                           f"behind {upstream}. Commit or stash them, or rerun with --autostash."]

    strategy = resolve_strategy(g, strategy_arg)
    if strategy == "rebase" and has_pushed_commits(g, upstream):
        lines.append(f"{PREFIX} note: {branch} already has pushed commits; merging instead of rebasing "
                     "(a rebase would need a force-push).")
        strategy = "merge"
    incoming = short_log(g, f"HEAD..{upstream}")
    stash = ["--autostash"] if autostash else []
    if strategy == "rebase":
        r = g.run("rebase", "--quiet", *stash, upstream, timeout=300)
    else:
        r = g.run("merge", "--no-edit", "--quiet", *stash, upstream, timeout=300)
    if r.returncode != 0:
        files = conflicted_files(g)
        if operation_in_progress(g):
            g.run("rebase" if strategy == "rebase" else "merge", "--abort")
        if files:
            return 1, lines + [f"{PREFIX} blocked - {strategy} of {upstream} into {branch} conflicts in "
                               f"{len(files)} file(s); aborted, your branch is unchanged:"] \
                + [f"    {ascii_text(f)}" for f in files[:20]] \
                + [f"  Resolve by hand: git {strategy} {upstream}"]
        reason = ascii_text(" ".join((r.stderr or r.stdout).split())[:300])
        return 1, lines + [f"{PREFIX} blocked - git {strategy} {upstream} failed; branch unchanged: {reason}"]
    verb = "rebased onto" if strategy == "rebase" else "merged"
    head = f"{PREFIX} {verb} {upstream} {'' if strategy == 'rebase' else 'into ' + branch + ' '}" \
           f"({behind} new commit(s), base from {source})."
    return 0, lines + [" ".join(head.split())] + incoming


def status(root: Path) -> tuple[int, list[str]]:
    g = Git(root)
    remote = resolve_remote(g)
    base, source = resolve_base(g, remote)
    branch = g.out("symbolic-ref", "--short", "-q", "HEAD") or "(detached)"
    upstream = f"{remote}/{base}" if remote and g.ref_exists(f"refs/remotes/{remote}/{base}") else base
    lines = [f"{PREFIX} status",
             f"  Branch:   {branch}",
             f"  Base:     {base or '(none found)'}" + (f"  (from {source})" if base else ""),
             f"  Remote:   {remote or '(none - local base only)'}",
             f"  Strategy: {resolve_strategy(g)}",
             f"  Hook:     {hook_state(g)}"]
    if base and g.ref_exists(upstream):
        lines.append(f"  Behind:   {count(g, f'HEAD..{upstream}')} commit(s) vs {upstream} "
                     "(as of the last fetch)")
    return 0, lines


def set_base(root: Path, base: str, strategy: str) -> tuple[int, list[str]]:
    g = Git(root)
    if not valid_branch_name(g, base):
        return 2, [f"e4: error: '{ascii_text(base)}' is not a valid branch name."]
    g.run("config", "e4.baseBranch", base)
    lines = [f"{PREFIX} base branch for this clone set to '{base}' (git config e4.baseBranch)."]
    if strategy:
        g.run("config", "e4.syncStrategy", strategy)
        lines.append(f"{PREFIX} strategy set to {strategy} (git config e4.syncStrategy).")
    remote = resolve_remote(g)
    if remote and not g.ref_exists(f"refs/remotes/{remote}/{base}") and not g.ref_exists(base):
        lines.append(f"{PREFIX} warning: '{base}' doesn't exist yet locally or on {remote}.")
    return 0, lines


# ---------------------------------------------------------------- git hook

def hook_path(g: Git) -> Path:
    return g.git_path("hooks") / "post-checkout"


def hook_state(g: Git) -> str:
    p = hook_path(g)
    if not p.exists():
        return "off (install with: e4_sync_base.py install-hook)"
    text = p.read_text(encoding="utf-8", errors="replace")
    if HOOK_MARKER not in text:
        return f"off (another post-checkout hook exists: {p})"
    disabled = g.config("e4.syncOnCheckout").lower() in ("false", "no", "off", "0")
    return "installed but disabled (git config e4.syncOnCheckout false)" if disabled else \
        "on - syncs after every branch switch"


def hook_script(script: Path) -> str:
    path = script.resolve().as_posix().replace("'", "'\\''")
    return f"""#!/bin/sh
{HOOK_MARKER} - installed by e4_sync_base.py install-hook.
# After a branch switch, merges the latest base branch (main/master/develop/...) into it.
# Skip once: E4_SYNC_BASE_SKIP=1 git switch <branch>.  Pause: git config e4.syncOnCheckout false
# Remove: python3 e4_sync_base.py uninstall-hook
[ "$3" = "1" ] || exit 0
[ -n "$E4_SYNC_BASE_SKIP" ] && exit 0
script='{path}'
[ -f "$script" ] || script="${{AI_MEMORY_PYDIR:-${{AI_VAULT:-$HOME/AI-Vault}}/automation/python}}/e4_sync_base.py"
[ -f "$script" ] || exit 0
for py in python3 python py; do
  if "$py" -c "import sys" >/dev/null 2>&1; then
    "$py" "$script" post-checkout "$1" "$2" "$3"
    exit 0
  fi
done
exit 0
"""


def install_hook(root: Path, force: bool) -> tuple[int, list[str]]:
    g = Git(root)
    p = hook_path(g)
    if p.exists() and HOOK_MARKER not in p.read_text(encoding="utf-8", errors="replace") and not force:
        return 1, [f"{PREFIX} blocked - {p} already exists and isn't e4's. Not overwriting it.",
                   "  Add this line to it instead, or rerun with --force to replace it:",
                   f"  python3 '{Path(__file__).resolve().as_posix()}' post-checkout \"$1\" \"$2\" \"$3\""]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(hook_script(Path(__file__)), encoding="utf-8", newline="\n")
    try:
        p.chmod(0o755)
    except OSError:
        pass
    g.run("config", "--unset", "e4.syncOnCheckout")
    return 0, [f"{PREFIX} installed {p}.",
               "  Every branch switch now pulls the base branch into the new branch (merge by default;",
               "  stops on uncommitted changes or conflicts). This clone only - each clone opts in."]


def uninstall_hook(root: Path) -> tuple[int, list[str]]:
    g = Git(root)
    p = hook_path(g)
    if not p.exists():
        return 0, [f"{PREFIX} no post-checkout hook installed."]
    if HOOK_MARKER not in p.read_text(encoding="utf-8", errors="replace"):
        return 1, [f"{PREFIX} blocked - {p} isn't e4's hook; leaving it alone."]
    p.unlink()
    return 0, [f"{PREFIX} removed {p}."]


def post_checkout(root: Path, prev: str, new: str, flag: str) -> tuple[int, list[str]]:
    """Git hook entry: only real branch switches, never fails the checkout."""
    g = Git(root)
    if flag != "1" or NULL_SHA.match(prev or "0") or os.environ.get("E4_SYNC_BASE_SKIP"):
        return 0, []
    if g.config("e4.syncOnCheckout").lower() in ("false", "no", "off", "0"):
        return 0, []
    autostash = g.config("e4.syncAutostash").lower() in ("true", "yes", "on", "1")
    _, lines = sync(root, autostash=autostash, from_hook=True)
    return 0, lines


# ---------------------------------------------------------------- free-text entry (/e4:sync-base)

def words(root: Path, text: str) -> tuple[int, list[str]]:
    """Interpret the user's words: '', '<branch>', 'rebase', 'merge', 'autostash', 'status',
    'set <branch> [merge|rebase]', 'hook on|off'."""
    try:
        toks = shlex.split(text or "")
    except ValueError:
        toks = (text or "").split()
    low = [t.lower() for t in toks]
    if low[:1] == ["status"]:
        return status(root)
    if low[:1] in (["hook"], ["install-hook"], ["uninstall-hook"]):
        off = low[:1] == ["uninstall-hook"] or (len(low) > 1 and low[1] in ("off", "remove", "uninstall"))
        return uninstall_hook(root) if off else install_hook(root, force=False)
    if low[:1] in (["set"], ["set-base"]):
        if len(toks) < 2:
            return 2, ["e4: error: usage: set <branch> [merge|rebase]"]
        strategy = next((t for t in low[2:] if t in STRATEGIES), "")
        return set_base(root, toks[1], strategy)
    strategy = next((t for t in low if t in STRATEGIES), "")
    autostash = any(t in ("autostash", "--autostash", "stash") for t in low)
    rest = [t for t, lo in zip(toks, low) if lo not in STRATEGIES and lo not in ("autostash", "--autostash", "stash")]
    if len(rest) > 1:
        return 2, [f"e4: error: expected at most one branch name, got: {ascii_text(' '.join(rest))}"]
    return sync(root, base_arg=rest[0] if rest else "", strategy_arg=strategy, autostash=autostash)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = ("run", "status", "set-base", "install-hook", "uninstall-hook", "words", "post-checkout")
    if not argv or argv[0] not in commands:
        argv.insert(0, "run")
    ap = argparse.ArgumentParser(description="Update the current branch from the project's base branch")
    ap.add_argument("command", choices=commands)
    ap.add_argument("values", nargs="*", help="set-base: BRANCH; words: TEXT; post-checkout: PREV NEW FLAG")
    ap.add_argument("--project", default=".", help="project root (default: .)")
    ap.add_argument("--base", default="", help="base branch (default: e4.baseBranch, origin/HEAD, main/master/develop)")
    ap.add_argument("--remote", default="", help="remote to fetch from (default: e4.baseRemote, origin)")
    ap.add_argument("--strategy", choices=STRATEGIES, default="", help="merge (default) or rebase")
    ap.add_argument("--autostash", action="store_true", help="stash uncommitted changes around the update")
    ap.add_argument("--force", action="store_true", help="install-hook: replace a foreign post-checkout hook")
    args = ap.parse_args(argv)

    root = find_root(args.project)
    if root is None:
        if args.command == "post-checkout":
            return 0
        print(f"e4: error: {ascii_text(str(Path(args.project).resolve()))} is not inside a git repository.")
        return 2
    if args.command == "run":
        code, lines = sync(root, args.base, args.remote, args.strategy, args.autostash)
    elif args.command == "status":
        code, lines = status(root)
    elif args.command == "set-base":
        if len(args.values) != 1:
            ap.error("set-base takes exactly one BRANCH")
        code, lines = set_base(root, args.values[0], args.strategy)
    elif args.command == "install-hook":
        code, lines = install_hook(root, args.force)
    elif args.command == "uninstall-hook":
        code, lines = uninstall_hook(root)
    elif args.command == "words":
        code, lines = words(root, " ".join(args.values))
    else:
        vals = (args.values + ["", "", ""])[:3]
        code, lines = post_checkout(root, *vals)
    if lines:
        print("\n".join(lines))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
