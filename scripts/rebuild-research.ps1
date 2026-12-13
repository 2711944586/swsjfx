param([switch]$FetchChina, [switch]$CheckArchive, [switch]$RequireRelease, [switch]$LegacyReports)
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
function Invoke-Python([string[]]$Arguments) {
    & python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python exit $LASTEXITCODE for $($Arguments -join ' ')" }
}
try {
    if ($RequireRelease -and -not $LegacyReports) { throw 'RequireRelease is for the legacy release audit.' }
    foreach ($module in @('baseline','scan','assets','estimate','model','replay')) {
        Invoke-Python @('-m', "src.research.$module")
    }
    if ($CheckArchive) { Invoke-Python @('-m', 'src.research.archives') }
    $china = @('-m', 'src.research.china', '--attachments')
    if ($FetchChina) { $china += '--fetch' }
    Invoke-Python $china
    if ($LegacyReports) {
        & (Join-Path $PSScriptRoot 'update-publication.ps1') -Legacy -RebuildFigures -RequireRelease:$RequireRelease
    } else {
        Invoke-Python @('-m', 'src.research.edition')
    }
    Invoke-Python @('-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_research.py')
} finally {
    Pop-Location
}
