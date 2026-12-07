# Sends demo questions to the running API and prints intent, status, latency and evidence counts.
# Requires the stack to be running (scripts/dev_stack.ps1 start). Uses the demo analyst account.
param([string]$Api = "http://127.0.0.1:8000/api/v1")
$ErrorActionPreference = "Stop"
$questions = @(
    "Berapa OTIF dan fill rate periode ini?",
    "Bagaimana aturan menghitung stock cover dan kapan SKU harus dieskalasi?",
    "SKU mana yang paling berisiko stockout dalam 7 hari ke depan?",
    "Mengapa shipment terlambat meningkat? Bandingkan carrier, warehouse asal, dan wilayah tujuan.",
    "Berapa nilai kerugian finansial aktual akibat semua shipment terlambat?"
)
$login = Invoke-RestMethod -Method Post "$Api/auth/login" -ContentType "application/json" `
    -Body '{"username":"analyst","password":"analyst-demo"}'
$h = @{ Authorization = "Bearer $($login.access_token)" }
$s = Invoke-RestMethod -Method Post "$Api/copilot/sessions" -Headers $h -ContentType "application/json" -Body '{"title":"live check"}'
foreach ($q in $questions) {
    $body = [Text.Encoding]::UTF8.GetBytes((@{ question = $q; filters = @{}; response_mode = "concise" } | ConvertTo-Json))
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $a = Invoke-RestMethod -TimeoutSec 600 -Method Post "$Api/copilot/sessions/$($s.session_id)/messages" `
        -Headers $h -ContentType "application/json; charset=utf-8" -Body $body
    $sw.Stop()
    $known = @($a.evidence.analytics.evidence_id) + @($a.evidence.documents.citation_id)
    $cited = @($a.facts.evidence_ids) + @($a.hypotheses.evidence_ids) + @($a.sop_references.citation_ids) | Where-Object { $_ }
    $bad = @($cited | Where-Object { $known -notcontains $_ })
    "{0}`n  intent={1} status={2} model={3} time={4:N1}s facts={5} hypotheses={6} sop_refs={7} docs={8} invalid_refs={9}" -f `
        $q, $a.intent, $a.status, $a.workflow.model, ($sw.ElapsedMilliseconds / 1000), @($a.facts).Count, `
        @($a.hypotheses).Count, @($a.sop_references).Count, @($a.evidence.documents).Count, $bad.Count
    "  summary: $($a.summary)"
    if ($a.limitations) { "  limitations: $($a.limitations -join ' | ')" }
    ""
}
