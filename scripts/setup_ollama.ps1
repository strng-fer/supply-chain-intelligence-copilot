# Pulls the Ollama image, starts the scic-ollama container and downloads the approved models.
# Safe to re-run: each step is skipped when already done. Log: $env:TEMP\scic_ollama_pull.log
$ErrorActionPreference = "Continue"
$log = Join-Path $env:TEMP "scic_ollama_pull.log"
function Log($msg) { "$(Get-Date -Format s) $msg" | Out-File -Append -Encoding utf8 $log }

Log "start"
for ($i = 1; $i -le 5; $i++) {
    docker image inspect ollama/ollama:latest *> $null
    if ($LASTEXITCODE -eq 0) { break }
    Log "pulling image (attempt $i)"
    docker pull ollama/ollama:latest *>> $log
}
docker container inspect scic-ollama *> $null
if ($LASTEXITCODE -ne 0) {
    Log "creating container"
    docker run -d --name scic-ollama --restart unless-stopped -p 127.0.0.1:11434:11434 -v scic_ollama_data:/root/.ollama ollama/ollama:latest *>> $log
} else {
    docker start scic-ollama *>> $log
}
Start-Sleep -Seconds 5
foreach ($model in @("bge-m3", "qwen2.5:3b")) {
    for ($i = 1; $i -le 5; $i++) {
        Log "pulling $model (attempt $i)"
        docker exec scic-ollama ollama pull $model *>> $log
        if ($LASTEXITCODE -eq 0) { break }
    }
}
docker exec scic-ollama ollama list *>> $log
Log "DONE"
