$ErrorActionPreference = 'Stop'
$collection = 'Raccoon Studio - V06 Earlier Set (Private)'
$profileName = 'Private V06 Wide'
$portable = Join-Path $PSScriptRoot 'Private OBS'
$obs = Join-Path $portable 'bin\64bit\obs64.exe'
$config = Join-Path $portable 'config\obs-studio'
$review = Join-Path $PSScriptRoot 'Review\V06 - Private Studio'
$runtime = Join-Path (Split-Path $PSScriptRoot) 'Raccoon Private Runtime'
$node = (Get-Command node.exe).Source
$verifiedHash = 'cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279'

function Read-LocalStatus([string]$Url) {
    try { Invoke-RestMethod -Uri $Url -TimeoutSec 2 } catch { $null }
}

function Wait-LocalStatus([string]$Url, [string]$Field) {
    for ($i = 0; $i -lt 24; $i++) {
        $status = Read-LocalStatus $Url
        if ($status.$Field -eq $verifiedHash) { return }
        Start-Sleep -Milliseconds 250
    }
    throw "Could not verify $Url."
}

if (-not (Test-Path -LiteralPath (Join-Path $portable 'portable_mode.txt'))) {
    throw 'The isolated portable OBS marker is missing.'
}
$existing = Get-Process obs64 -ErrorAction SilentlyContinue | Where-Object Path -eq $obs
if ($existing) {
    if ($existing.MainWindowTitle -like "*$collection") {
        (New-Object -ComObject WScript.Shell).AppActivate($existing.Id) | Out-Null
        return
    }
    throw 'The portable OBS app is open in another collection. Close that portable window first.'
}

$installed = Join-Path $config 'basic\scenes\Studio_V06_Earlier_Set_Private.json'
if (-not (Test-Path -LiteralPath $installed)) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Scene Collections\Studio_V06_Earlier_Set_Private.json') -Destination $installed
}
$profile = Join-Path $config 'basic\profiles\Studio_V06_Earlier_Set_Private'
New-Item -ItemType Directory -Force -Path $profile | Out-Null
$profileFile = Join-Path $profile 'basic.ini'
if (-not (Test-Path -LiteralPath $profileFile)) {
    @"
[General]
Name=$profileName

[Video]
BaseCX=1920
BaseCY=1080
OutputCX=1280
OutputCY=720
FPSType=0
FPSCommon=30

[Output]
Mode=Simple

[SimpleOutput]
FilePath=$PSScriptRoot\Private Recordings
RecFormat2=mkv
"@ | Set-Content -LiteralPath $profileFile -Encoding utf8
}

$avatarStatus = 'http://127.0.0.1:17849/status'
if (-not (Read-LocalStatus $avatarStatus)) {
    Start-Process -FilePath $node -WorkingDirectory $runtime -ArgumentList 'serve.mjs','--stylized-v4' -WindowStyle Hidden
}
Wait-LocalStatus $avatarStatus avatarHash
$studioStatus = 'http://127.0.0.1:17860/health'
if (-not (Read-LocalStatus $studioStatus)) {
    Start-Process -FilePath $node -WorkingDirectory $review -ArgumentList '"Serve V06 Studio.mjs"' -WindowStyle Hidden
}
Wait-LocalStatus $studioStatus modelHash

$arguments = @('--portable','--multi','--profile',('"' + $profileName + '"'),
    '--collection',('"' + $collection + '"'),'--safe-mode')
Start-Process -FilePath $obs -WorkingDirectory (Split-Path $obs) -ArgumentList $arguments -WindowStyle Maximized
