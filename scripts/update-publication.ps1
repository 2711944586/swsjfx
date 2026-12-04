param([switch]$RebuildFigures, [switch]$WithSite, [string]$PagesCheckout)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    function Run-Python {
        & python -u @args
        if ($LASTEXITCODE -ne 0) { throw "Python command failed: $args" }
    }
    if ($RebuildFigures) { Run-Python src/full_figures.py }
    Run-Python src/traceability.py
    Run-Python src/rebuild_publication.py
    Run-Python src/experiments.py
    Run-Python tests/verify_layout.py
    Run-Python tests/verify_print_figures.py
    Run-Python tests/verify_ai_fallback.py
    if ($WithSite -or $PagesCheckout) {
        Run-Python src/build_static.py
        Run-Python tests/verify_snapshot.py --site
        Run-Python tests/verify_figure_workbench.py
        Run-Python tests/verify_web.py
    }
    if ($PagesCheckout) {
        & (Join-Path $PSScriptRoot 'publish-pages.ps1') -PublishDirectory $PagesCheckout
        Run-Python tests/verify_web.py --live 'https://2711944586.github.io/swsjfx/'
    }
    Run-Python src/package.py --manifest-only
}
finally { Pop-Location }
