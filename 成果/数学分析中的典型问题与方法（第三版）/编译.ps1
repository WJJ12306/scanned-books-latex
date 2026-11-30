[CmdletBinding()]
param(
    [ValidateRange(19, 875)]
    [int]$Through = 875,
    [ValidatePattern('^[0-9A-Za-z-]+$')]
    [string]$Job = 'main',
    [switch]$Final
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:PYTHONUTF8 = '1'
    $bodyArguments = @('--through', $Through)
    if ($Final) {
        if ($Through -ne 875) { throw '正式合订必须覆盖到源 PDF 第 875 页。' }
        $required = @('frontmatter/content.tex', 'backmatter/errata.tex')
        $missing = @($required | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) })
        if ($missing.Count) { throw "正式合订缺少卷首或卷末材料：$($missing -join '、')。" }
        $bodyArguments += '--require-through'
    }
    python ./构建正文.py @bodyArguments
    if ($LASTEXITCODE -ne 0) { throw '正文拼接失败。' }
    $texLog = "build/$Job.log"
    foreach ($pass in 1..3) {
        if ($pass -eq 3 -and (-not $Final -or -not (
            Select-String -LiteralPath $texLog -Pattern 'Warning:.*Rerun','Label\(s\) may have changed' -Quiet -CaseSensitive
        ))) { break }
        $log = "build/$Job-pass-$pass.log"
        xelatex -halt-on-error -interaction=nonstopmode "-jobname=$Job" -output-directory=build main.tex *> $log
        if ($LASTEXITCODE -ne 0) {
            Get-Content -LiteralPath $log -Tail 35
            throw "XeLaTeX 第 $pass 遍失败。"
        }
    }
    $patterns = @('^!','Overfull','Missing character','undefined','multiply defined',
                  'duplicate destination','already used, duplicate ignored')
    if ($Final) {
        $patterns += @('^LaTeX.*Warning:', '^Package .*Warning:', '^Class .*Warning:')
    }
    $issues = Select-String -LiteralPath $texLog -Pattern $patterns
    if ($issues) {
        $issues | Write-Output
        throw '请检查编译日志中的错误或版面警告。'
    }
    Write-Output "build/$Job.pdf"
} finally {
    Pop-Location
}

