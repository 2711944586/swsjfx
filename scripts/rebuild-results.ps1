param([string]$ToMonth = '2026-09', [switch]$IsolatedRebuild)
$ErrorActionPreference = 'Stop'
if (-not $IsolatedRebuild) { throw '此命令会更新采集与冻结证据。只在另行准备的独立工作区运行；本项目复算请使用 rebuild-research.ps1。' }
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    function Run-Python {
        & python @args
        if ($LASTEXITCODE -ne 0) { throw "Python command failed: $args" }
    }
    Run-Python -u src/acquire.py --source reporting --to-month $ToMonth
    Run-Python -u src/ingest.py --to-month $ToMonth
    Run-Python -u src/analyze.py --to-month $ToMonth
    Run-Python -u src/weather.py
    Run-Python -u src/turns.py
    Run-Python -u src/t100.py
    Run-Python -u src/faa.py
    Run-Python -u src/opsnet.py
    Run-Python -u src/marketing.py
    Run-Python -u src/ai_analysis.py
    Run-Python -u src/ranking_diagnostics.py
    Run-Python -u src/flight_distributions.py
    Run-Python -u src/turn_distributions.py
    Run-Python -u src/storm_events.py
    Run-Python -u src/weather_overlap.py
    Run-Python -u src/full_figures.py
    Run-Python -u src/traceability.py
    & (Join-Path $PSScriptRoot 'rebuild-research.ps1')
    Run-Python -u src/build_static.py
    Run-Python -u src/ai_evidence.py
    Run-Python -u tests/verify_snapshot.py --site
    Run-Python -u tests/verify_layout.py --local-data
    Run-Python -u tests/verify_ai_fallback.py
    Run-Python -u tests/verify_web.py
    Run-Python -u tests/verify_figure_workbench.py
    Run-Python -u tests/verify_print_figures.py
}
finally { Pop-Location }

