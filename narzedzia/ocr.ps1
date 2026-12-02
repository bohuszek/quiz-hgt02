param([string]$Dir)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, [Type]$t) {
    $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op))
    $task.Wait() | Out-Null
    $task.Result
}
$lang = New-Object Windows.Globalization.Language 'pl'
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
$n = 0
Get-ChildItem -Path $Dir -Filter *.png | ForEach-Object {
    $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($_.FullName)) ([Windows.Storage.StorageFile])
    $stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Wait-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $lines = @()
    foreach ($l in $res.Lines) {
        $words = @()
        foreach ($w in $l.Words) {
            $r = $w.BoundingRect
            $words += ,@{ t = $w.Text; x = [math]::Round($r.X,1); y = [math]::Round($r.Y,1); w = [math]::Round($r.Width,1); h = [math]::Round($r.Height,1) }
        }
        $lines += ,@{ words = $words }
    }
    $json = ConvertTo-Json -InputObject @{ lines = $lines } -Depth 6 -Compress
    [System.IO.File]::WriteAllText(($_.FullName -replace '\.png$', '.json'), $json, (New-Object System.Text.UTF8Encoding $false))
    $stream.Dispose()
    $n++
}
"OCR: $n stron"
