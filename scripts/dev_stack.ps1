# Starts or stops the local API (port 8000) and web app (port 3000) as detached processes.
# Usage: .\scripts\dev_stack.ps1 start | stop
# Logs: $env:TEMP\scic_api.log, scic_web.log. PIDs: $env:TEMP\scic_pids.txt
param([ValidateSet("start", "stop")][string]$Action = "start")
$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $env:TEMP "scic_pids.txt"

function Stop-Stack {
    foreach ($port in 8000, 3000) {
        Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    }
    if (Test-Path $pidFile) {
        (Get-Content $pidFile) -split " " | Where-Object { $_ } |
            ForEach-Object { Stop-Process -Id ([int]$_) -Force -ErrorAction SilentlyContinue }
        Remove-Item $pidFile
    }
}

if ($Action -eq "stop") { Stop-Stack; "stopped"; exit 0 }

Stop-Stack
$api = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory "$root\backend" -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$env:TEMP\scic_api.log" -RedirectStandardError "$env:TEMP\scic_api.err"
$env:NEXT_TELEMETRY_DISABLED = "1"
$web = Start-Process -FilePath "npm.cmd" -ArgumentList "run", "start" `
    -WorkingDirectory "$root\apps\web" -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$env:TEMP\scic_web.log" -RedirectStandardError "$env:TEMP\scic_web.err"
"$($api.Id) $($web.Id)" | Set-Content $pidFile
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try {
        Invoke-WebRequest "http://127.0.0.1:8000/api/v1/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
        Invoke-WebRequest "http://127.0.0.1:3000/login" -UseBasicParsing -TimeoutSec 2 | Out-Null
        "started api=$($api.Id) web=$($web.Id)"; exit 0
    } catch { }
}
"timed out waiting for servers; see logs in $env:TEMP"; exit 1
