param([Parameter(Mandatory)][string]$PublishDirectory)
$ErrorActionPreference='Stop'
$source=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../.build/site')).Path
$publish=(Resolve-Path -LiteralPath $PublishDirectory).Path
$remote='https://github.com/2711944586/swsjfx.git'
$root=@('.nojekyll','index.html','research.json','turns.json','faa.json','t100.json','opsnet.json','marketing.json','ranking-diagnostics.json')
$allowed='^(\.nojekyll|index\.html|(?:research|turns|faa|t100|opsnet|marketing|ranking-diagnostics)\.json|figures/[FG]\d{2}\.(png|svg|csv)|scenarios/\d{4}\.js|figure-data/[FG]\d{2}\.js|assets/(figure-workbench|plotly\.min)\.js)$'
function GitRun { & git -C $publish @args; if($LASTEXITCODE -ne 0){throw "git failed: $args"} }
$gitRoot=GitRun rev-parse --show-toplevel
if((Resolve-Path -LiteralPath $gitRoot).Path -ne $publish){throw 'Use a dedicated Pages checkout.'}
if(GitRun status --porcelain){throw 'Pages checkout has local changes.'}
$local=GitRun rev-parse HEAD
$head=(GitRun ls-remote $remote refs/heads/main) -split '\s+'
if($local -ne $head[0]){throw 'The remote branch has changed. Inspect it before publishing.'}
$files=@($root)
$files+=Get-ChildItem -LiteralPath (Join-Path $source 'figures') -File | ForEach-Object {'figures/'+$_.Name}
$files+=Get-ChildItem -LiteralPath (Join-Path $source 'scenarios') -File | ForEach-Object {'scenarios/'+$_.Name}
$files+=Get-ChildItem -LiteralPath (Join-Path $source 'figure-data') -File | ForEach-Object {'figure-data/'+$_.Name}
$files+=Get-ChildItem -LiteralPath (Join-Path $source 'assets') -File | ForEach-Object {'assets/'+$_.Name}
foreach($name in $files){
    $from=Join-Path $source $name
    if($name -cnotmatch $allowed -or -not (Test-Path -LiteralPath $from -PathType Leaf)){throw "Invalid publication asset: $name"}
    if((Get-Item -LiteralPath $from -Force).Length -ge 95000000){throw "File exceeds release budget: $name"}
}
foreach($old in (GitRun ls-files)){
    if($old -cnotmatch $allowed){throw "Unexpected tracked file in Pages checkout: $old"}
    if($old -notin $files){Remove-Item -LiteralPath (Join-Path $publish $old) -Force}
}
foreach($folder in @('figures','scenarios','figure-data','assets')){New-Item -ItemType Directory -Force -Path (Join-Path $publish $folder) | Out-Null}
foreach($name in $files){Copy-Item -LiteralPath (Join-Path $source $name) -Destination (Join-Path $publish $name) -Force}
GitRun add -A
if(-not (GitRun diff --cached --name-only)){Write-Output 'Pages checkout already matches the build.';return}
GitRun -c user.name='Research Release' -c user.email='release@users.noreply.github.com' commit -m 'Publish audited charts and interactive evidence refinements'
GitRun push $remote HEAD:refs/heads/main
GitRun rev-parse HEAD
