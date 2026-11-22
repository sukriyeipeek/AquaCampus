# Anlatim seslerini yerel Windows Turkce sesiyle (OneCore, internet gerekmez) uretir.
# Calistirma: powershell -ExecutionPolicy Bypass -File docs/video/tts.ps1
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path $here "ses"
New-Item -ItemType Directory -Force $out | Out-Null

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-WinRt($op, [Type]$type) {
    $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    $t.Wait(-1) | Out-Null
    $t.Result
}

$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -eq 'tr-TR' } | Select-Object -First 1
if ($null -eq $voice) { throw "Turkce ses bulunamadi" }
$synth.Voice = $voice
$synth.Options.SpeakingRate = 1.0

$lines = Get-Content -Raw -Encoding UTF8 (Join-Path $here "anlatim.json") | ConvertFrom-Json
foreach ($p in $lines.PSObject.Properties) {
    $stream = Wait-WinRt ($synth.SynthesizeTextToStreamAsync($p.Value)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
    $n = [uint32]$stream.Size
    Wait-WinRt ($reader.LoadAsync($n)) ([uint32]) | Out-Null
    $bytes = New-Object byte[] $n
    $reader.ReadBytes($bytes)
    [IO.File]::WriteAllBytes((Join-Path $out ($p.Name + ".wav")), $bytes)
    Write-Output ("{0}: {1}" -f $voice.DisplayName, $p.Name)
}
