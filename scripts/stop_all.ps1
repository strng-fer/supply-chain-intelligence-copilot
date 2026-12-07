# Stops the API, web app and Ollama started by start_all.ps1. The database container is kept
# (data persists); pass -Database to stop it too.
param([switch]$Database)
$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot "dev_stack.ps1") stop
Get-Process ollama -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
"ollama stopped"
if ($Database) {
    Push-Location $root
    docker compose stop db
    Pop-Location
}
