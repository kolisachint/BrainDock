#Requires -RunAsAdministrator
<#
.SYNOPSIS
    BrainDock - Windows Development Environment Setup Script
.DESCRIPTION
    One-shot PowerShell script that installs all prerequisites, clones the repo,
    builds every workspace, configures the .env, and validates the setup.
    Run from an elevated (Admin) PowerShell 5.1+ or PowerShell 7+ terminal.
.NOTES
    Project : https://github.com/kolisachint/BrainDock
    Stack   : TypeScript (Obsidian plugin) + Python (FastAPI service)
    License : MIT
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# ── Colours & helpers ────────────────────────────────────────────────────────
function Write-Step  { param([string]$msg) Write-Host "`n>>> $msg" -ForegroundColor Cyan }
function Write-OK    { param([string]$msg) Write-Host "  [OK] $msg" -ForegroundColor Green }
function Write-Warn  { param([string]$msg) Write-Host "  [WARN] $msg" -ForegroundColor Yellow }
function Write-Err   { param([string]$msg) Write-Host "  [ERR] $msg" -ForegroundColor Red }

function Test-Command { param([string]$cmd) return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Refresh-Path {
    $env:Path = [System.Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [System.Environment]::GetEnvironmentVariable('Path', 'User')
}

# ── Banner ───────────────────────────────────────────────────────────────────
Write-Host @"

  ____            _       ____             _
 | __ ) _ __ __ _(_)_ __ |  _ \  ___   ___| | __
 |  _ \| '__/ _` | | '_ \| | | |/ _ \ / __| |/ /
 | |_) | | | (_| | | | | | |_| | (_) | (__|   <
 |____/|_|  \__,_|_|_| |_|____/ \___/ \___|_|\_\

  Windows Dev Environment Setup
"@ -ForegroundColor Magenta

# ── 1. Install winget (should ship with Windows 10 1709+ / 11) ──────────────
Write-Step "Checking winget..."
if (Test-Command winget) {
    Write-OK "winget already installed"
} else {
    Write-Err "winget not found. Install 'App Installer' from the Microsoft Store first."
    Write-Host "  https://aka.ms/getwinget"
    exit 1
}

# ── 2. Install Git ──────────────────────────────────────────────────────────
Write-Step "Checking Git..."
if (Test-Command git) {
    Write-OK "git $(git --version)"
} else {
    Write-Host "  Installing Git via winget..."
    winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
    Refresh-Path
    if (-not (Test-Command git)) { Write-Err "Git install failed"; exit 1 }
    Write-OK "git installed"
}

# ── 3. Install Node.js 20 LTS ──────────────────────────────────────────────
Write-Step "Checking Node.js (>=20)..."
$needNode = $true
if (Test-Command node) {
    $nodeVer = (node -v) -replace 'v',''
    if ([version]$nodeVer -ge [version]'20.0.0') {
        Write-OK "node v$nodeVer"
        $needNode = $false
    } else {
        Write-Warn "node v$nodeVer found but >=20 required - upgrading..."
    }
}
if ($needNode) {
    winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
    Refresh-Path
    Write-OK "node $(node -v) installed"
}

# ── 4. Install pnpm 9+ ─────────────────────────────────────────────────────
Write-Step "Checking pnpm (>=9)..."
$needPnpm = $true
if (Test-Command pnpm) {
    $pnpmVer = (pnpm -v).Trim()
    if ([version]$pnpmVer -ge [version]'9.0.0') {
        Write-OK "pnpm v$pnpmVer"
        $needPnpm = $false
    } else {
        Write-Warn "pnpm v$pnpmVer found but >=9 required - upgrading..."
    }
}
if ($needPnpm) {
    Write-Host "  Installing pnpm via corepack..."
    corepack enable
    corepack prepare pnpm@latest --activate
    Refresh-Path
    Write-OK "pnpm $(pnpm -v) installed"
}

# ── 5. Install Python 3.11+ ────────────────────────────────────────────────
Write-Step "Checking Python (>=3.11)..."
$needPy = $true
if (Test-Command python) {
    $pyVer = (python --version 2>&1) -replace 'Python ',''
    if ([version]$pyVer -ge [version]'3.11.0') {
        Write-OK "python $pyVer"
        $needPy = $false
    } else {
        Write-Warn "python $pyVer found but >=3.11 required - upgrading..."
    }
}
if ($needPy) {
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    Refresh-Path
    Write-OK "python $(python --version) installed"
}

# ── 6. Install uv (Astral Python package manager) ──────────────────────────
Write-Step "Checking uv..."
if (Test-Command uv) {
    Write-OK "uv $(uv --version)"
} else {
    Write-Host "  Installing uv via official installer..."
    irm https://astral.sh/uv/install.ps1 | iex
    Refresh-Path
    if (-not (Test-Command uv)) {
        # Fallback: try winget
        winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements
        Refresh-Path
    }
    Write-OK "uv installed"
}

# ── 7. Clone repo (skip if already inside it) ──────────────────────────────
Write-Step "Setting up BrainDock repository..."
$repoUrl = "https://github.com/kolisachint/BrainDock.git"
$repoDir = Join-Path $env:USERPROFILE "BrainDock"

if (Test-Path (Join-Path $PWD ".git")) {
    # Already inside a git repo - check if it's BrainDock
    $origin = git remote get-url origin 2>$null
    if ($origin -match 'BrainDock') {
        Write-OK "Already inside BrainDock repo at $PWD"
        $repoDir = $PWD
    }
} elseif (Test-Path (Join-Path $repoDir ".git")) {
    Write-OK "Repo already cloned at $repoDir"
} else {
    Write-Host "  Cloning into $repoDir ..."
    git clone $repoUrl $repoDir
    Write-OK "Cloned"
}
Set-Location $repoDir

# ── 8. Install JS/TS dependencies ──────────────────────────────────────────
Write-Step "Installing JavaScript/TypeScript dependencies (pnpm)..."
pnpm install
Write-OK "pnpm install complete"

# ── 9. Build shared models ─────────────────────────────────────────────────
Write-Step "Building shared-models package..."
pnpm -C packages/shared-models run build
Write-OK "shared-models built"

# ── 10. Build Obsidian plugin ───────────────────────────────────────────────
Write-Step "Building Obsidian plugin..."
pnpm -C apps/obsidian-plugin run build
Write-OK "Obsidian plugin built"

# ── 11. Install Python dependencies ────────────────────────────────────────
Write-Step "Installing Python dependencies (uv)..."
Push-Location services/brain-core
uv sync --extra dev
Write-OK "Python deps installed (with dev extras)"

# ── 12. Configure .env ─────────────────────────────────────────────────────
Write-Step "Configuring .env file..."
$envFile   = Join-Path $PWD ".env"
$envExample = Join-Path $PWD ".env.example"
if (-not (Test-Path $envFile)) {
    Copy-Item $envExample $envFile
    # Set a sensible default vault root for Windows
    $defaultVault = Join-Path $env:USERPROFILE "ObsidianVault"
    (Get-Content $envFile) -replace '/Users/yourname/ObsidianVault', $defaultVault.Replace('\', '/') |
        Set-Content $envFile
    # Enable mock reminders on Windows (no AppleScript)
    Add-Content $envFile "`nBRAINDOCK_REMINDERS_MOCK=true"
    Write-OK ".env created at $envFile (edit BRAINDOCK_VAULT_ROOT to match your vault)"
} else {
    Write-OK ".env already exists - skipping"
}

# ── 13. Run Python tests ───────────────────────────────────────────────────
Write-Step "Running Python test suite..."
$testResult = uv run pytest --tb=short -q 2>&1
$testExit = $LASTEXITCODE
Write-Host $testResult
if ($testExit -eq 0) {
    Write-OK "All tests passed"
} else {
    Write-Warn "Some tests failed (exit code $testExit) - review output above"
}
Pop-Location

# ── 14. Verify everything ──────────────────────────────────────────────────
Write-Step "Verification summary"
$checks = @(
    @{ Name = 'git';    Cmd = 'git --version' },
    @{ Name = 'node';   Cmd = 'node -v' },
    @{ Name = 'pnpm';   Cmd = 'pnpm -v' },
    @{ Name = 'python'; Cmd = 'python --version' },
    @{ Name = 'uv';     Cmd = 'uv --version' }
)
$allGood = $true
foreach ($c in $checks) {
    try {
        $ver = Invoke-Expression $c.Cmd 2>&1
        Write-OK "$($c.Name): $ver"
    } catch {
        Write-Err "$($c.Name): NOT FOUND"
        $allGood = $false
    }
}

# ── Done ────────────────────────────────────────────────────────────────────
Write-Host ""
if ($allGood) {
    Write-Host "=== BrainDock dev environment is ready! ===" -ForegroundColor Green
} else {
    Write-Host "=== Setup completed with warnings - review errors above ===" -ForegroundColor Yellow
}

Write-Host @"

  Quick Tricks
  ============
  # Start brain-core service
  cd services/brain-core
  uv run python -m brain_core.main

  # Watch-mode for Obsidian plugin (auto-rebuild on save)
  pnpm -C apps/obsidian-plugin run dev

  # Run Python tests
  cd services/brain-core && uv run pytest

  # Lint everything
  pnpm lint                              # TypeScript
  cd services/brain-core && uv run ruff check .   # Python

  # Symlink plugin into Obsidian vault (run once)
  # Replace <VAULT> with your vault path:
  New-Item -ItemType Junction -Path "<VAULT>\.obsidian\plugins\braindock" -Target "$repoDir\apps\obsidian-plugin"

  # Enable optional features
  # Edit services/brain-core/.env:
  #   BRAINDOCK_AI_ENABLED=true          + set ANTHROPIC_API_KEY
  #   BRAINDOCK_VECTOR_STORE=true        (auto-installs chromadb)
  #   uv sync --extra ai --extra vector  (install optional deps)

"@ -ForegroundColor White
