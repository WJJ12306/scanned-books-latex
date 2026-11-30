[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$Output, [Parameter(Mandatory)][int]$First, [Parameter(Mandatory)][int]$Last
)

$ErrorActionPreference = 'Stop'
$project = 'E:/sundries/扫描书籍'
$manifest = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot '批次清单.json') | ConvertFrom-Json
if ($First -lt 1 -or $Last -lt $First -or $Last -gt $manifest.pdf_page_count) { throw 'PDF 页范围无效。' }
$sourcePages = @($First..$Last)
$pageRange = ($sourcePages | ForEach-Object { $_ - 1 }) -join ','
$out = (New-Item -ItemType Directory -Force -Path $Output).FullName
$backend = Join-Path $project '.marker-data'
$llama = Join-Path $backend 'llama-vulkan/llama-server.exe'
$marker = Join-Path $project '.marker/Scripts/marker_single.exe'
$weights = Join-Path $backend 'models/surya-2.5-Q8_0.gguf'
$projector = Join-Path $backend 'models/surya-2.5-mmproj.gguf'
foreach ($path in @($llama, $marker, $weights, $projector, $manifest.source_pdf)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "缺少 $path" }
}

$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$env:HF_HOME = Join-Path $backend 'huggingface'
$env:HF_HUB_DISABLE_XET = '1'
$env:MODEL_CACHE_DIR = Join-Path $backend 'model-cache'
$env:SURYA_INFERENCE_BACKEND = 'llamacpp'
$env:SURYA_INFERENCE_URL = "http://127.0.0.1:$port/v1"
$env:SURYA_INFERENCE_PARALLEL = '1'
$env:TORCH_DEVICE = 'cpu'
$env:PYTHONUTF8 = '1'

$argsForLlama = @(
    '-m', ('"{0}"' -f $weights), '--mmproj', ('"{0}"' -f $projector),
    '--host', '127.0.0.1', '--port', $port, '--alias', 'datalab-to/surya-ocr-2.5',
    '--device', 'Vulkan0', '--n-gpu-layers', '99', '--parallel', '1',
    '--ctx-size', '16384', '--jinja', '--special'
)
$stopwatch = [Diagnostics.Stopwatch]::StartNew()
$began = [DateTimeOffset]::UtcNow
$startParameters = @{
    FilePath = $llama
    ArgumentList = $argsForLlama
    WindowStyle = 'Hidden'
    PassThru = $true
    RedirectStandardOutput = Join-Path $out 'llama.stdout.log'
    RedirectStandardError = Join-Path $out 'llama.stderr.log'
}
$server = Start-Process @startParameters
try {
    $healthy = $false
    while (-not $server.HasExited -and $stopwatch.Elapsed.TotalSeconds -lt 75) {
        try {
            $reply = Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2
            if ($reply.status -eq 'ok') { $healthy = $true; break }
        } catch {}
        Start-Sleep -Milliseconds 700
        $server.Refresh()
    }
    if (-not $healthy) { throw '本地 Surya 未就绪，请查 llama.stderr.log。' }

    $serverSeconds = $stopwatch.Elapsed.TotalSeconds
    $argsForMarker = @(
        $manifest.source_pdf, '--mode', 'balanced', '--force_ocr', '--page_range', $pageRange,
        '--output_format', 'markdown', '--paginate_output', '--output_dir', $out
    )
    & $marker @argsForMarker *> (Join-Path $out 'marker.log')
    if ($LASTEXITCODE -ne 0) { throw "Marker 失败，退出码 $LASTEXITCODE。" }
    $draft = @(Get-ChildItem -LiteralPath $out -Recurse -File -Filter '*.md')
    if ($draft.Count -ne 1) { throw 'Marker 输出的 Markdown 文件数量异常。' }
    $markers = [regex]::Matches((Get-Content -Raw -Encoding utf8 -LiteralPath $draft[0].FullName), '(?m)^\{(\d+)\}-{48}[ \t\r]*$')
    $actual = ($markers | ForEach-Object { [int]$_.Groups[1].Value + 1 }) -join ','
    if ($actual -ne ($sourcePages -join ',')) { throw 'Marker 输出的来源页码与样本清单不符。' }
    [ordered]@{
        start_utc = $began.ToString('o')
        end_utc = [DateTimeOffset]::UtcNow.ToString('o')
        server_start_seconds = [math]::Round($serverSeconds, 3)
        total_seconds = [math]::Round($stopwatch.Elapsed.TotalSeconds, 3)
        pages = $sourcePages
        raw_markdown = $draft[0].FullName
    } | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 -LiteralPath (Join-Path $out 'OCR运行记录.json')
    $draft[0].FullName
} finally {
    $server.Refresh()
    if (-not $server.HasExited) { Stop-Process -Id $server.Id }
}

