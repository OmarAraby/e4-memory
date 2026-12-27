<#
.SYNOPSIS
  Convenience wrapper around the Python memory automation tools (Windows-friendly).

.EXAMPLE
  .\Ai-Memory.ps1 daily
  .\Ai-Memory.ps1 dashboard C:\code\myapp
  .\Ai-Memory.ps1 archive C:\code\myapp
  .\Ai-Memory.ps1 sync
  .\Ai-Memory.ps1 doctor C:\code\myapp --fix
  .\Ai-Memory.ps1 migrate C:\code\myapp --dry-run
  .\Ai-Memory.ps1 recall jwt refresh
  .\Ai-Memory.ps1 recall --project C:\code\myapp '"refresh token"' '-postgres'
  .\Ai-Memory.ps1 sync-base
  .\Ai-Memory.ps1 sync-base set-base develop
  .\Ai-Memory.ps1 sync-base install-hook
  .\Ai-Memory.ps1 latest --project C:\code\myapp
  .\Ai-Memory.ps1 compact
  .\Ai-Memory.ps1 compact apply --project C:\code\myapp
  .\Ai-Memory.ps1 help
  .\Ai-Memory.ps1 help sync-base

.NOTES
  Set $env:AI_VAULT and $env:AI_PROJECTS_ROOT, or edit defaults below.
#>
param(
  [Parameter(Position=0)][string]$Command = "",
  [Parameter(Position=1)][string]$Project,
  [Parameter(Position=2, ValueFromRemainingArguments=$true)][string[]]$Rest
)

$Vault = if ($env:AI_VAULT) { $env:AI_VAULT } else { Join-Path $HOME "AI-Vault" }
$ProjectsRoot = if ($env:AI_PROJECTS_ROOT) { $env:AI_PROJECTS_ROOT } else { Join-Path $HOME "code" }
$PyDir = Resolve-Path (Join-Path $PSScriptRoot "..\python")

switch ($Command) {
  "daily" {
    python "$PyDir\generate_daily_summary.py" --vault $Vault --projects-root $ProjectsRoot
  }
  "dashboard" {
    if (-not $Project) { throw "usage: Ai-Memory.ps1 dashboard <project>" }
    python "$PyDir\create_dashboard.py" --vault $Vault --project $Project
    python "$PyDir\create_dashboard.py" --vault $Vault --rebuild-index --projects-root $ProjectsRoot
  }
  "archive" {
    if (-not $Project) { throw "usage: Ai-Memory.ps1 archive <project>" }
    python "$PyDir\archive_completed_tasks.py" --project $Project --vault $Vault --infer
  }
  "sync" {
    python "$PyDir\create_dashboard.py" --vault $Vault --rebuild-index --projects-root $ProjectsRoot
  }
  "doctor" {
    # `doctor --fix` binds --fix to $Project, so treat a leading "--" value as a flag.
    $flags = @($Rest | Where-Object { $_ })
    $proj = "."
    if ($Project -like "--*") { $flags = @($Project) + $flags } elseif ($Project) { $proj = $Project }
    python "$PyDir\e4_doctor.py" --project $proj @flags
    exit $LASTEXITCODE
  }
  "migrate" {
    # Rename legacy .ai-memory/ to .e4-memory/. No PROJ = every repo under AI_PROJECTS_ROOT.
    $flags = @($Rest | Where-Object { $_ })
    if (-not $Project -or $Project -like "--*") {
      if ($Project) { $flags = @($Project) + $flags }
      python "$PyDir\migrate_memory_dir.py" --projects-root $ProjectsRoot @flags
    } else {
      python "$PyDir\migrate_memory_dir.py" --project $Project @flags
    }
    exit $LASTEXITCODE
  }
  "recall" {
    # Search .e4-memory/ of the current folder (or --project PROJ). Every word after `recall` is
    # passed through; quote -exclude words ('-postgres') so PowerShell doesn't read them as parameters.
    $words = @(@($Project) + @($Rest) | Where-Object { $_ })
    python "$PyDir\e4_recall.py" @words
    exit $LASTEXITCODE
  }
  "sync-base" {
    # Pull the base branch into the current branch of the current folder (or --project PROJ).
    # Every word after `sync-base` is passed through: status, set-base B, install-hook, --strategy rebase, ...
    $words = @(@($Project) + @($Rest) | Where-Object { $_ })
    python "$PyDir\e4_sync_base.py" @words
    exit $LASTEXITCODE
  }
  "latest" {
    # Pull the vault, then update the e4 files installed in the current folder (or --project PROJ).
    $words = @(@($Project) + @($Rest) | Where-Object { $_ })
    python "$PyDir\e4_latest.py" @words
    exit $LASTEXITCODE
  }
  "compact" {
    # Fold old session files of the current folder (or --project PROJ) into monthly digests:
    # status (default), draft (writes skeletons for /e4:compact to fill), apply (archives the originals).
    $words = @(@($Project) + @($Rest) | Where-Object { $_ })
    python "$PyDir\e4_compact.py" @words
    exit $LASTEXITCODE
  }
  "help" {
    # The e4 reference (commands, hooks, settings, scripts); a name prints one section of it.
    $words = @(@($Project) + @($Rest) | Where-Object { $_ })
    python "$PyDir\e4_help.py" @words
    exit $LASTEXITCODE
  }
  default {
    @"
Ai-Memory.ps1 — memory maintenance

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
                    Search past sessions, ADRs and tasks ("a phrase", '-exclude')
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
  AI_VAULT          = $Vault
  AI_PROJECTS_ROOT  = $ProjectsRoot

Scheduled Task (daily): use Task Scheduler to run:
  powershell -File <path>\Ai-Memory.ps1 daily
"@ | Write-Host
  }
}
