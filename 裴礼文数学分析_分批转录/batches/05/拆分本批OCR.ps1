$batch = 'batches/05'
$bounds = @(@(124,132),@(133,144),@(145,155),@(156,165))
foreach ($b in $bounds) {
    $segment = "$($b[0])-$($b[1])"
    $record = "$batch/ocr/$segment/OCR运行记录.json"
    $markdown = "$batch/ocr/$segment/pages"
    if ((Test-Path -LiteralPath $record) -and !(Test-Path -LiteralPath "$markdown/P-$($b[1]).md")) {
        python ./拆分OCR.py $record $markdown
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
}
