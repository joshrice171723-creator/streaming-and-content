param([string]$VoiceName='Default',[int]$Rate=1)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$line=[Console]::In.ReadToEnd().Trim()
if (!$line -or $line.Length -gt 144) {throw 'Invalid robot line.'}
$voice=[System.Speech.Synthesis.SpeechSynthesizer]::new()
$buffer=[IO.MemoryStream]::new()
try {
    if ($VoiceName -ne 'Default') {$voice.SelectVoice($VoiceName)}
    $voice.Rate=[math]::Max(-4,[math]::Min(4,$Rate))
    $voice.SetOutputToWaveStream($buffer)
    $voice.Speak($line)
    [Console]::Out.Write([Convert]::ToBase64String($buffer.ToArray()))
} finally {
    $voice.Dispose()
    $buffer.Dispose()
}