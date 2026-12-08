param(
    [string]$BaseUrl = "http://localhost:8080/api/v1",
    [Parameter(Mandatory = $true)][string]$HtmlZip,
    [string]$AttachmentZip,
    [int]$PurchaserId,
    [int[]]$SupplierIds,
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$smoke = Join-Path $repoRoot "qa/scripts/api_smoke.py"
$performance = Join-Path $repoRoot "qa/scripts/performance_probe.py"
$smokeArgs = @($smoke, "--base-url", $BaseUrl, "--html-zip", (Resolve-Path $HtmlZip).Path)
if ($AttachmentZip) { $smokeArgs += @("--attachment-zip", (Resolve-Path $AttachmentZip).Path) }
& $Python @smokeArgs
if ($LASTEXITCODE -ne 0) { throw "API smoke failed with exit code $LASTEXITCODE" }

if ($PurchaserId -gt 0 -and $SupplierIds.Count -ge 2) {
    $batchList = Invoke-RestMethod -Uri "$BaseUrl/batches" -Method Get
    $active = $batchList | Where-Object { $_.is_active } | Select-Object -First 1
    if (-not $active) { throw "No active batch found for performance probe" }
    & $Python $performance --base-url $BaseUrl --batch-id $active.id --purchaser-id $PurchaserId --supplier-ids $SupplierIds
    if ($LASTEXITCODE -ne 0) { throw "Performance probe failed with exit code $LASTEXITCODE" }
}
Write-Host "Integration checks passed."
