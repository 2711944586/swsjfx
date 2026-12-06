param([switch]$Publish, [switch]$Legacy, [switch]$RebuildFigures, [switch]$RequireRelease)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
function Invoke-Python([string[]]$Arguments) {
    & python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python exit $LASTEXITCODE for $($Arguments -join ' ')" }
}
try {
    if (-not $Legacy) {
        if ($RebuildFigures -or $RequireRelease) { throw 'RebuildFigures and RequireRelease are legacy-only switches.' }
        Invoke-Python @('-m', 'src.course_reports')
        Invoke-Python @('-m', 'src.course_reports', '--public')
        $edition = @('-m', 'src.research.edition')
        if ($Publish) { $edition += '--publish' }
        Invoke-Python $edition
        return
    }
    if (Test-Path -LiteralPath 'data/research/audit/edition-publication.json') {
        throw 'Run the legacy publication in a separate workspace; this edition has already been published here.'
    }
    Invoke-Python @('-m', 'src.research.baseline')
    if ($RebuildFigures) { Invoke-Python @('-m', 'src.research.figures') }
    Invoke-Python @('-m', 'src.research.publication')
    $qa = @('-m', 'src.research.qa')
    if ($RequireRelease) { $qa += '--require-release' }
    Invoke-Python $qa
} finally {
    Pop-Location
}
