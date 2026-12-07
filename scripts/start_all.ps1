# One-click start for the local demo: Docker DB, Ollama, API, web, then opens the browser.
# Safe to run repeatedly; every step is skipped when already done.
#   .\scripts\start_all.ps1            start everything
#   .\scripts\start_all.ps1 -ResetData reload the synthetic dataset (approvals/reports are kept)
param([switch]$ResetData, [switch]$NoBrowser)
# Native tools (docker, npm) write progress to stderr; with "Stop", Windows PowerShell 5.1 would treat
# that as fatal. Failures are detected through exit codes and explicit checks instead.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "backend\.venv\Scripts\python.exe"
$ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Listening($port) { [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

# 1. Docker Desktop
Step "Docker"
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    $dd = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $dd)) { throw "Docker Desktop is not installed." }
    Start-Process $dd
    Write-Host "    waiting for Docker Desktop..."
    for ($i = 0; $i -lt 60; $i++) { Start-Sleep 5; docker info *> $null; if ($LASTEXITCODE -eq 0) { break } }
    if ($LASTEXITCODE -ne 0) { throw "Docker Desktop did not start within 5 minutes." }
}

# 2. Database container (port comes from .env: SCIC_DB_PORT)
Step "Database"
Push-Location $root
docker compose up -d db *> $null
Pop-Location
for ($i = 0; $i -lt 40; $i++) {
    if ((docker inspect -f "{{.State.Health.Status}}" scic-db-1 2>$null) -eq "healthy") { break }
    Start-Sleep 3
}
if ((docker inspect -f "{{.State.Health.Status}}" scic-db-1 2>$null) -ne "healthy") { throw "Database container is not healthy." }

# 3. Ollama (optional: dashboards work without it)
Step "Ollama (AI model)"
if (Listening 11434) {
    Write-Host "    already running"
} elseif (Test-Path $ollama) {
    $env:OLLAMA_HOST = "127.0.0.1:11434"
    Start-Process -FilePath $ollama -ArgumentList "serve" -WindowStyle Hidden `
        -RedirectStandardOutput "$env:TEMP\ollama_serve.log" -RedirectStandardError "$env:TEMP\ollama_serve.err"
    for ($i = 0; $i -lt 20 -and -not (Listening 11434); $i++) { Start-Sleep 1 }
    Write-Host "    started"
} else {
    Write-Warning "Ollama not found at $ollama. The Copilot will answer from data only (no AI summary)."
}

# 4. Migrations, data, SOP index
Step "Database schema and demo data"
Push-Location (Join-Path $root "backend")
& $py -m app.db.migrate *> "$env:TEMP\scic_migrate.log"
if ($LASTEXITCODE -ne 0) { throw "Database migration failed; see $env:TEMP\scic_migrate.log" }
$count = & $py -c "from sqlalchemy import text; from app.db.session import get_app_engine; e=get_app_engine(); c=e.connect(); print(c.execute(text('select count(*) from ops.shipments')).scalar())" 2>$null
if ($ResetData -or -not $count -or [int]$count -eq 0) {
    Write-Host "    loading synthetic dataset"
    & $py -m app.db.seed --data-dir ../data/generated *> "$env:TEMP\scic_seed.log"
    if ($LASTEXITCODE -ne 0) { throw "Loading demo data failed; see $env:TEMP\scic_seed.log" }
}
& $py -m app.knowledge.index *> "$env:TEMP\scic_index.log"
Pop-Location

# 5. Web build (first run only)
Step "Web app"
$web = Join-Path $root "apps\web"
if (-not (Test-Path (Join-Path $web ".next\BUILD_ID"))) {
    Push-Location $web
    if (-not (Test-Path "node_modules")) { npm ci --no-audit --no-fund }
    $env:NEXT_TELEMETRY_DISABLED = "1"
    npm run build
    Pop-Location
}

# 6. API + web servers
Step "Servers"
& (Join-Path $PSScriptRoot "dev_stack.ps1") start

Write-Host ""
Write-Host "Ready: http://127.0.0.1:3000" -ForegroundColor Green
Write-Host "Login: manager / manager-demo   (also analyst, viewer, admin with '-demo' passwords)"
Write-Host "Stop:  scripts\stop_all.ps1  (or double-click Stop-Copilot.bat)"
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:3000" }
