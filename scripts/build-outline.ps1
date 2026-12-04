$ErrorActionPreference = 'Stop'

$xelatex = (Get-Command xelatex -CommandType Application -ErrorAction Stop).Source
$docs = Join-Path (Split-Path -Parent $PSScriptRoot) 'docs'
$source = Join-Path $docs 'publication/outline.tex'
$scratch = Join-Path ([System.IO.Path]::GetTempPath()) ('flight-delay-outline-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null

try {
    foreach ($pass in 1..2) {
        & $xelatex -interaction=nonstopmode -halt-on-error "-output-directory=$scratch" $source
        if ($LASTEXITCODE -ne 0) {
            throw "XeLaTeX failed on pass $pass (exit $LASTEXITCODE)."
        }
    }
    Copy-Item -LiteralPath (Join-Path $scratch 'outline.pdf') -Destination (Join-Path $docs 'supplements/outline.pdf')
}
finally {
    foreach ($name in 'outline.aux', 'outline.log', 'outline.out', 'outline.pdf', 'outline.xdv') {
        $file = Join-Path $scratch $name
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            Remove-Item -LiteralPath $file
        }
    }
    if (-not (Get-ChildItem -LiteralPath $scratch -Force)) {
        Remove-Item -LiteralPath $scratch
    }
}
