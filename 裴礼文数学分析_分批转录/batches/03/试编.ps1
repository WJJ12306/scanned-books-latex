param([int]$Through = 95)
$ErrorActionPreference = 'Stop'
$batch = $PSScriptRoot
$root = (Resolve-Path (Join-Path $batch '../..')).Path
$preview = Join-Path $batch 'preview'
$pages = Join-Path $batch 'pages'
$body = foreach ($p in 73..$Through) {
    $path = Join-Path $pages ('P-{0:000}.tex' -f $p)
    (Get-Content -Raw -Encoding UTF8 -LiteralPath $path).TrimEnd([char]13,[char]10)
}
$line = [Environment]::NewLine
($body -join $line) + $line | Set-Content -NoNewline -Encoding utf8 -LiteralPath (Join-Path $preview 'body.tex')
Copy-Item -LiteralPath (Join-Path $root 'preamble.tex') -Destination $preview
@"
\input{preamble.tex}
\graphicspath{{../../../}}
\begin{document}
\mainmatter
\raggedbottom
\setcounter{chapter}{1}
\setcounter{section}{4}
\input{body.tex}
\par\medskip\noindent\phantomsection\label{ex:1.2.13}\footnotesize 试编占位：前批例 1.2.13（源 PDF 第 38 页）。
\end{document}
"@ | Set-Content -Encoding utf8 -LiteralPath (Join-Path $preview 'batch-03.tex')
Push-Location -LiteralPath $preview
try {
    for ($pass=1; $pass -le 2; $pass++) {
        xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error 'batch-03.tex' *> "xelatex-$pass.txt"
        if ($LASTEXITCODE -ne 0) {
            Get-Content -Tail 35 -LiteralPath "xelatex-$pass.txt"
            exit $LASTEXITCODE
        }
    }
    Get-Content -Tail 15 -LiteralPath 'xelatex-2.txt'
} finally {
    Pop-Location
}
