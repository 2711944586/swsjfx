param([switch]$ConfirmDataRemoval)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path.TrimEnd('\')
if(-not $ConfirmDataRemoval){throw '仅在完整验收后显式传入 -ConfirmDataRemoval。'}
Push-Location -LiteralPath $root
try{
    function Run-Python {
        & python @args
        if($LASTEXITCODE -ne 0){throw "验收失败，停止清理：python $args"}
    }
    $research=Get-Content -LiteralPath 'data/snapshot/research.json' -Raw -Encoding utf8 | ConvertFrom-Json
    $gatePath='docs/audit/final-signoff.json'
    if(-not (Test-Path -LiteralPath $gatePath -PathType Leaf)){throw '缺少本轮全量分析与出版验收签收，保留原始数据。'}
    $gate=Get-Content -LiteralPath $gatePath -Raw -Encoding utf8 | ConvertFrom-Json
    $releaseManifest='docs/audit/release-manifest.json'
    if($gate.snapshot -ne $research.snapshot -or $gate.full_reanalysis -ne $true -or
       $gate.publication_review -ne $true -or $gate.web_review -ne $true -or
       $gate.reproduction_verified -ne $true -or -not (Test-Path -LiteralPath $releaseManifest -PathType Leaf) -or
       $gate.manifest_sha256 -ne (Get-FileHash -LiteralPath $releaseManifest -Algorithm SHA256).Hash){
        throw '签收未通过或与交付文件不一致，保留原始数据。'
    }
    $acq=Get-Content -LiteralPath 'data/manifest/acquisition.json' -Raw -Encoding utf8 | ConvertFrom-Json
    $reports=@($acq | Where-Object {$_.source -eq 'reporting' -and $_.status -in @('downloaded','cached','reused')})
    $passed=@($research.audit | Where-Object status -eq 'passed')
    $marketing=Get-Content -LiteralPath 'data/snapshot/marketing.json' -Raw -Encoding utf8 | ConvertFrom-Json
    $marketingPassed=@($marketing.months | Where-Object status -eq 'passed')
    $opsnet=Get-Content -LiteralPath 'data/snapshot/opsnet.json' -Raw -Encoding utf8 | ConvertFrom-Json
    $t100=Get-Content -LiteralPath 'data/snapshot/t100.json' -Raw -Encoding utf8 | ConvertFrom-Json
    $faa=Get-Content -LiteralPath 'data/snapshot/faa.json' -Raw -Encoding utf8 | ConvertFrom-Json
    if($reports.Count -ne 348 -or $passed.Count -ne 348 -or $research.target_months.Count -ne 468 -or $research.legacy.coverage.Count -ne 120){
        throw "全量覆盖门槛未通过：报告月档=$($reports.Count)，审计通过=$($passed.Count)，目标月=$($research.target_months.Count)。"
    }
    if($marketing.snapshot -ne $research.snapshot -or $marketing.status -ne 'complete' -or -not $marketing.calculated_at_utc -or $marketing.months.Count -ne 105 -or $marketingPassed.Count -ne 105){throw "本轮营销版月度对账不完整：$($marketingPassed.Count)/105。"}
    if($opsnet.snapshot -ne $research.snapshot -or $opsnet.panel.Count -ne 288){throw 'OPSNET 快照/机场月面板不完整。'}
    if($t100.snapshot -ne $research.snapshot -or $t100.comparison.Count -ne 33){throw 'T-100 三年共同窗口不完整。'}
    if($faa.snapshot -ne $research.snapshot -or @($faa.comparisons | Where-Object status -eq 'passed').Count -ne 2){throw 'FAA 登机量交叉对照不完整。'}
    foreach($file in @('docs/supplements/figure-atlas.pdf','.build/site/index.html','.build/flight-results.zip',
        'data/snapshot/research.json','data/snapshot/turns.json','data/snapshot/t100.json',
        'data/snapshot/faa.json','data/snapshot/opsnet.json','data/manifest/opsnet.json','data/manifest/legacy.json','data/manifest/noaa.json')){
        if(-not (Test-Path -LiteralPath $file -PathType Leaf)){throw "交付或来源证据缺失：$file"}
    }
    Run-Python tests/verify_snapshot.py --site
    Run-Python tests/verify_layout.py --local-data
    Run-Python tests/verify_ai_fallback.py
    Run-Python tests/verify_web.py
    $release=Join-Path $root '.build/flight-results.zip'
    if((Get-FileHash -LiteralPath $release -Algorithm SHA256).Hash -ne $gate.package_sha256){throw '结果包指纹与签收版本不一致。'}
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip=[System.IO.Compression.ZipFile]::OpenRead($release)
    try{
        if($zip.Entries.FullName -match '^(data/raw|data/warehouse)/'){
            throw '交付 ZIP 含原始或逐行仓库数据；拒绝删除复现数据。'
        }
        $bad=$zip.Entries | Where-Object {$_.Length -eq 0 -and $_.Name -ne '.nojekyll'}
        if($bad){throw '交付 ZIP 存在意外空文件。'}
    }finally{$zip.Dispose()}

    $targets=@('data/raw','data/warehouse')
    $resolved=@()
    foreach($relative in $targets){
        $absolute=(Resolve-Path -LiteralPath $relative).Path.TrimEnd('\')
        if(-not $absolute.StartsWith($root+'\',[System.StringComparison]::OrdinalIgnoreCase)){
            throw "清理目标越出项目根目录：$absolute"
        }
        $targetItem=Get-Item -LiteralPath $absolute -Force
        $links=@(Get-ChildItem -LiteralPath $absolute -Recurse -Force -Attributes ReparsePoint)
        if(($targetItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $links.Count){
            throw "清理目标包含路径重解析点：$absolute"
        }
        $entries=@(Get-ChildItem -LiteralPath $absolute -File -Recurse -Force)
        $resolved += [pscustomobject]@{relative_path=$relative;absolute_path=$absolute;files=$entries.Count;
            bytes=[long](($entries | Measure-Object -Property Length -Sum).Sum)}
    }
    $record=[pscustomobject]@{
        snapshot=$research.snapshot
        cleaned_at=(Get-Date).ToUniversalTime().ToString('o')
        reporting_archives_verified=$reports.Count
        reporting_months_audited=$passed.Count
        asa_supplemental_months=$research.legacy.coverage.Count
        marketing_counterpart_months_verified=$marketingPassed.Count
        opsnet_airport_months_verified=$opsnet.panel.Count
        retained=$false
        qa_passed_before_deletion=$true
        removed=$resolved
        provenance_manifests_retained=@('data/manifest/acquisition.json','data/manifest/audit.json','data/manifest/catalogue.json',
            'data/manifest/legacy.json','data/manifest/noaa.json','data/manifest/t100.json','data/manifest/faa.json','data/manifest/opsnet.json')
        note='删除本项目原始下载缓存与逐行 Parquet 仓库；保留聚合快照、来源指纹、报告和已签收的结果包。逐行复算需按清单重新取得源数据。'
    }
    foreach($entry in $resolved){Remove-Item -LiteralPath $entry.absolute_path -Recurse -Force}
    if($resolved | Where-Object {Test-Path -LiteralPath $_.absolute_path}){throw '清理目标仍然存在。'}
    $record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath 'docs/audit/data-removal-receipt.json' -Encoding utf8
    Write-Output "清理完成。删除 $([math]::Round(($resolved.bytes | Measure-Object -Sum).Sum/1GB,2)) GiB；验收的结果包未改动。"
}finally{Pop-Location}

