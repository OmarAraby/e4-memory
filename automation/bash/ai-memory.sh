#!/usr/bin/env bash
# ai-memory.sh — Convenience wrapper around the Python automation tools.
# Keeps one entry point for daily/maintenance tasks (cron-friendly).
#
# Usage:
#   ./ai-memory.sh daily          # generate today's daily summary
#   ./ai-memory.sh dashboard PROJ # rebuild a project dashboard + index
#   ./ai-memory.sh archive PROJ   # archive completed tasks for a project
#   ./ai-memory.sh sync           # rebuild master index across all projects
#   ./ai-memory.sh doctor [PROJ] [--fix|--force]  # health-check the e4 install
#   ./ai-memory.sh migrate [PROJ] [--dry-run]     # rename legacy .ai-memory/ to .e4-memory/
#   ./ai-memory.sh recall [--project PROJ] KEYWORDS # search sessions, ADRs, tasks (PROJ defaults to .)
#   ./ai-memory.sh sync-base [status|set-base B|install-hook|uninstall-hook] [--project PROJ]
#                                                   # pull the base branch (main/master/develop) into this branch
#   ./ai-memory.sh latest [status] [--project PROJ] # pull the vault, update the e4 files installed in PROJ
#   ./ai-memory.sh compact [status|draft|apply] [--project PROJ] # fold old sessions into monthly digests
#   ./ai-memory.sh help [NAME|all]                  # the e4 reference: commands, hooks, settings, scripts
#
# Configure these or set as env vars:
VAULT="${AI_VAULT:-$HOME/AI-Vault}"
PROJECTS_ROOT="${AI_PROJECTS_ROOT:-$HOME/code}"
PYDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../python" && pwd)"

set -euo pipefail
cmd="${1:-}"; shift || true

case "$cmd" in
  daily)
    python3 "$PYDIR/generate_daily_summary.py" --vault "$VAULT" --projects-root "$PROJECTS_ROOT"
    ;;
  dashboard)
    proj="${1:?usage: ai-memory.sh dashboard /path/to/project}"
    python3 "$PYDIR/create_dashboard.py" --vault "$VAULT" --project "$proj"
    python3 "$PYDIR/create_dashboard.py" --vault "$VAULT" --rebuild-index --projects-root "$PROJECTS_ROOT"
    ;;
  archive)
    proj="${1:?usage: ai-memory.sh archive /path/to/project}"
    python3 "$PYDIR/archive_completed_tasks.py" --project "$proj" --vault "$VAULT" --infer
    ;;
  sync)
    python3 "$PYDIR/create_dashboard.py" --vault "$VAULT" --rebuild-index --projects-root "$PROJECTS_ROOT"
    ;;
  doctor)
    proj="."
    if [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; then proj="$1"; shift; fi
    python3 "$PYDIR/e4_doctor.py" --project "$proj" "$@"
    ;;
  migrate)
    if [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; then
      proj="$1"; shift
      python3 "$PYDIR/migrate_memory_dir.py" --project "$proj" "$@"
    else
      python3 "$PYDIR/migrate_memory_dir.py" --projects-root "$PROJECTS_ROOT" "$@"
    fi
    ;;
  recall)
    python3 "$PYDIR/e4_recall.py" "$@"
    ;;
  sync-base)
    python3 "$PYDIR/e4_sync_base.py" "$@"
    ;;
  latest)
    python3 "$PYDIR/e4_latest.py" "$@"
    ;;
  compact)
    python3 "$PYDIR/e4_compact.py" "$@"
    ;;
  help)
    python3 "$PYDIR/e4_help.py" "$@"
    ;;
  *)
    cat <<USAGE
ai-memory.sh — memory maintenance

Commands:
  daily             Generate today's global daily summary
  dashboard PROJ    Rebuild project dashboard + master index
  archive PROJ      Archive completed tasks for PROJ
  sync              Rebuild master index across all projects
  doctor [PROJ] [--fix|--force]
                    Health-check hooks, settings, LSP binaries (PROJ defaults to .)
  migrate [PROJ] [--dry-run]
                    Rename legacy .ai-memory/ to .e4-memory/ (no PROJ = all repos
                    under AI_PROJECTS_ROOT)
  recall [--project PROJ] [--in sessions|digests|adrs|tasks] KEYWORDS
                    Search past sessions, ADRs and tasks ("a phrase", -exclude)
  sync-base [status|set-base BRANCH|install-hook|uninstall-hook] [--project PROJ]
            [--base B] [--strategy merge|rebase] [--autostash]
                    Pull the latest base branch into the current branch (no work lost);
                    install-hook does it after every branch switch
  latest [status] [--project PROJ] [--take FILE] [--no-pull]
                    Pull the vault, then update the e4 files installed in PROJ
                    (default .); files you edited are kept
  compact [status|draft|apply] [--project PROJ] [--keep N] [--month YYYY-MM]
                    Fold old session files into monthly digests (/e4:compact writes them);
                    apply archives the originals to archive/sessions/
  help [NAME|all]   The e4 reference: every command, hook, setting and script;
                    NAME (e.g. sync-base, read_guard) prints its usage and examples

Env:
  AI_VAULT=$VAULT
  AI_PROJECTS_ROOT=$PROJECTS_ROOT

Cron example (daily at 23:50):
  50 23 * * * AI_VAULT=$HOME/AI-Vault AI_PROJECTS_ROOT=$HOME/code $PYDIR/../bash/ai-memory.sh daily
USAGE
    ;;
esac
