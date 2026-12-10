$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $appendCsvs = @()
    $updateCsvs = @()

    foreach ($trial in 1..3) {
        $appendRun = "append50-repeat-$stamp-$trial"
        $updateRun = "update50-repeat-$stamp-$trial"
        $profiles = @('append-heavy', 'update-heavy')
        if ($trial -eq 2) {
            $profiles = @('update-heavy', 'append-heavy')
        }

        foreach ($profile in $profiles) {
            $runId = if ($profile -eq 'append-heavy') { $appendRun } else { $updateRun }
            docker compose run --rm spark /workspace/src/benchmark.py --run-id $runId --profile $profile --versions 50 --batch-rows 250 --seed 42 --measure-every 10 --queries q22 --repeats 5
            if ($LASTEXITCODE -ne 0) { throw "Benchmark failed for $runId" }
        }
        $appendCsvs += "runs/block1/baseline-$appendRun.csv"
        $updateCsvs += "runs/block1/baseline-$updateRun.csv"
    }

    python analysis/plot_repeated_latency.py --append @appendCsvs --update @updateCsvs
    if ($LASTEXITCODE -ne 0) { throw 'Could not plot the repeated benchmarks' }
} finally {
    Pop-Location
}
