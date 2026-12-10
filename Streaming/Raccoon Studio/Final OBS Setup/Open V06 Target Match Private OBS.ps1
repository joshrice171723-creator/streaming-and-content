$ErrorActionPreference = 'Stop'
$name = 'Raccoon Studio - V06 Target Match (Private)'
$portable = Join-Path $PSScriptRoot 'Private OBS'
$obs = Join-Path $portable 'bin\64bit\obs64.exe'
$config = Join-Path $portable 'config\obs-studio'
$review = Join-Path $PSScriptRoot 'Review\V06 - Target Match'
$runtime = Join-Path (Split-Path $PSScriptRoot) 'Raccoon Private Runtime'
$node = (Get-Command node.exe).Source
$modelHash = 'cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279'

function Get-Status([string]$Url) {
    try { Invoke-RestMethod -Uri $Url -TimeoutSec 2 } catch { $null }
}

function Wait-Status([string]$Url) {
    for ($i = 0; $i -lt 24; $i++) {
        $status = Get-Status $Url
        if ($status.avatarHash -eq $modelHash) { return $status }
        Start-Sleep -Milliseconds 250
    }
    throw "Could not verify the local V06 service at $Url."
}

if (-not (Test-Path -LiteralPath (Join-Path $portable 'portable_mode.txt'))) {
    throw 'The isolated portable OBS marker is missing.'
}
if (-not (Test-Path -LiteralPath (Join-Path $config 'basic\profiles\Studio_V06_Earlier_Set_Private\basic.ini'))) {
    throw 'The local Private V06 Wide profile is missing.'
}
foreach ($asset in @((Join-Path $review 'V06 Target Match.glb'), (Join-Path $PSScriptRoot 'Review\Fixed Studio Photo - Keyboard and Microphone.png'))) {
    if (-not (Test-Path -LiteralPath $asset)) { throw "Missing studio asset $asset." }
}

$existing = Get-Process obs64 -ErrorAction SilentlyContinue | Where-Object Path -eq $obs
if ($existing) {
    if ($existing.MainWindowTitle -like "*$name") {
        (New-Object -ComObject WScript.Shell).AppActivate($existing.Id) | Out-Null
        return
    }
    throw 'Close the other portable OBS preview before opening Target Match.'
}
$sceneFile = 'Studio_V06_Target_Match_Private.json'
$installed = Join-Path $config "basic\scenes\$sceneFile"
if (-not (Test-Path -LiteralPath $installed)) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "Scene Collections\$sceneFile") -Destination $installed
}

$avatarUrl = 'http://127.0.0.1:17849/status'
if (-not (Get-Status $avatarUrl)) {
    Start-Process -FilePath $node -WorkingDirectory $runtime -ArgumentList 'serve.mjs','--stylized-v4' -WindowStyle Hidden
}
$null = Wait-Status $avatarUrl
$studioUrl = 'http://127.0.0.1:17861/health'
if (-not (Get-Status $studioUrl)) {
    Start-Process -FilePath $node -WorkingDirectory $review -ArgumentList '"Serve Target Match.mjs"' -WindowStyle Hidden
}
$ready = Wait-Status $studioUrl
if ($ready.studio -ne 'V06 Target Match') { throw 'A different service owns the target studio port.' }

$args = @('--portable','--multi','--profile','"Private V06 Wide"', '--collection', ('"' + $name + '"'),'--safe-mode')
Start-Process -FilePath $obs -WorkingDirectory (Split-Path $obs) -ArgumentList $args -WindowStyle Maximized
