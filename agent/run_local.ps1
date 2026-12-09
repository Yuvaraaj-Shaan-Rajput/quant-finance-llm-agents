param(
    [string]$Unit = "..\units\t1-EXAMPLE-bs-greeks-pde",
    [string]$Behavior = "fail_once",
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$AdrDir = (Get-Location).Path
$Python = Join-Path $AdrDir ".venv\Scripts\python.exe"
$ResultsDir = Join-Path $AdrDir "results\qfbench_local_test"

Write-Host "=== Starting mock server (behavior=$Behavior, port=$Port) ===" -ForegroundColor Cyan
$mock = Start-Process -FilePath $Python `
    -ArgumentList "agent\mock_server.py", "--port", "$Port", "--behavior", "$Behavior" `
    -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "results\mock_stdout.log" `
    -RedirectStandardError "results\mock_stderr.log"

Start-Sleep -Seconds 2

$env:MODEL_ENDPOINT = "http://localhost:$Port/v1"
$env:MODEL_NAME = "mock-model"
$env:PYTHONPATH = $AdrDir

try {
    foreach ($mode in @("a0", "a1", "a2")) {
        $outDir = Join-Path $ResultsDir $mode
        if (Test-Path $outDir) { Remove-Item -Recurse -Force $outDir }
        New-Item -ItemType Directory -Path $outDir -Force | Out-Null

        Write-Host "`n--- Running mode: $mode ---" -ForegroundColor Yellow
        & $Python "agent\agent.py" solve --task-dir $Unit --out $outDir --mode $mode --max-attempts 3

        Write-Host "[run_summary.json]" -ForegroundColor Green
        Get-Content (Join-Path $outDir "run_summary.json")
    }
} finally {
    if ($mock -and -not $mock.HasExited) {
        Stop-Process -Id $mock.Id -Force -ErrorAction SilentlyContinue
        Write-Host "`n[cleanup] Stopped mock server." -ForegroundColor Cyan
    }
}

Write-Host "`n=== Running Adri's summarize.py ===" -ForegroundColor Cyan
& $Python "analysis\summarize.py" --runs-dir "results\qfbench_local_test" --out-dir "results\qfbench_analysis"
Get-Content "results\qfbench_analysis\ablation_table.txt"