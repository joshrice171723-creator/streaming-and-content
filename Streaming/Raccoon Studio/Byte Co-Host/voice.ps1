param([ValidateSet('Speak','Listen','Worker')][string]$Action)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

function New-ByteVoice {
    $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
    try { $voice.SelectVoice('Microsoft Mark') } catch {}
    return $voice
}

function Invoke-ByteVoice($voice, [string]$line) {
    $wave = [System.IO.MemoryStream]::new()
    try {
        $voice.SetOutputToWaveStream($wave)
        $voice.Speak($line)
        return [Convert]::ToBase64String($wave.ToArray())
    } finally {
        $voice.SetOutputToNull()
        $wave.Dispose()
    }
}

function Read-ByteMic {
    $engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
    try {
        $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
        $engine.SetInputToDefaultAudioDevice()
        $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(600)
        $result = $engine.Recognize([TimeSpan]::FromSeconds(6))
        if ($null -ne $result -and $result.Confidence -ge .40) { return $result.Text }
        return ''
    } finally { $engine.Dispose() }
}

if ($Action -eq 'Speak') {
    $line = [Console]::In.ReadToEnd()
    $voice = New-ByteVoice
    try { [Console]::Write((Invoke-ByteVoice $voice $line)) } finally { $voice.Dispose() }
} elseif ($Action -eq 'Listen') {
    [Console]::Write((Read-ByteMic))
} else {
    $voice = New-ByteVoice
    try {
        [Console]::WriteLine('{"ready":true}')
        while ($null -ne ($line = [Console]::ReadLine())) {
            try {
                $request = $line | ConvertFrom-Json
                if ($request.action -eq 'Speak') { $output = Invoke-ByteVoice $voice ([string]$request.text) }
                elseif ($request.action -eq 'Listen') { $output = Read-ByteMic }
                else { throw 'Unsupported voice action.' }
                $response = @{ok=$true;output=$output}
            } catch { $response = @{ok=$false} }
            [Console]::WriteLine(($response | ConvertTo-Json -Compress))
        }
    } finally { $voice.Dispose() }
}
