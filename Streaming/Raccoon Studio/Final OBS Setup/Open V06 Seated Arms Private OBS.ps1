[CmdletBinding()]
param([switch]$PrepareOnly)

$ErrorActionPreference = 'Stop'
$collection = 'Raccoon Studio - V06 Seated Arms (Private)'
$filename = 'Studio_V06_Seated_Arms_Private.json'
$portable = Join-Path $PSScriptRoot 'Private OBS'
$obs = Join-Path $portable 'bin\64bit\obs64.exe'
$delivery = Join-Path $PSScriptRoot 'Review\V06 - Seated Arm Repair\Delivery'
$runtime = Join-Path (Split-Path $PSScriptRoot) 'Raccoon Private Runtime'
$node = (Get-Command 'node.exe' -CommandType Application | Select-Object -First 1).Source
function Read-Health([string]$address) {
    try { Invoke-RestMethod -Uri $address -TimeoutSec 2 } catch { $null }
}
function Wait-Health([string]$address) {
    for ($attempt=0; $attempt -lt 36; $attempt++) {
        $health = Read-Health $address
        if ($health) { return $health }
        Start-Sleep -Milliseconds 350
    }
    throw "The local studio service did not start at $address."
}
if (!(Test-Path -LiteralPath (Join-Path $portable 'portable_mode.txt'))) { throw 'The portable OBS marker is missing.' }
foreach ($asset in @($filename,'V06 Target Match.glb','Fixed Studio Photo - Keyboard and Microphone.png','Fixed Studio Photo - Foreground Mask.png')) {
    if (!(Test-Path -LiteralPath (Join-Path $delivery $asset))) { throw "Missing private studio asset $asset." }
}
$active = Get-Process obs64 -ErrorAction SilentlyContinue | Where-Object Path -eq $obs
if (!$PrepareOnly -and $active -and $active.MainWindowTitle -notlike "*$collection*") {
    throw "Another portable OBS collection is open. Close that private window before opening $collection."
}
$stageHealth = 'http://127.0.0.1:17862/health'
if (!(Read-Health 'http://127.0.0.1:17849/status')) {
    Start-Process -FilePath $node -WorkingDirectory $runtime -ArgumentList 'serve.mjs','--stylized-v4' -WindowStyle Hidden
}
$upstream = Wait-Health 'http://127.0.0.1:17849/status'
if ($upstream.avatarHash -ne 'cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279') { throw 'The local viewer is not the V06 rig.' }
if (!(Read-Health $stageHealth)) {
    Start-Process -FilePath $node -WorkingDirectory $delivery -ArgumentList '"Serve Private Studio.mjs"' -WindowStyle Hidden
}
$ready = Wait-Health $stageHealth
$expected = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $delivery 'V06 Target Match.glb')).Hash
if ($ready.studio -ne 'V06 Seated Arms' -or $ready.modelHash -ne $expected) { throw 'The viewer is serving a different studio revision.' }
if ($active -or $PrepareOnly) { return }
$target = Join-Path $portable ('config\obs-studio\basic\scenes\' + $filename)
if (!(Test-Path -LiteralPath $target)) { Copy-Item -LiteralPath (Join-Path $delivery $filename) -Destination $target }
$profiles = Join-Path $portable 'config\obs-studio\basic\profiles'
$profileName = 'Private V06 Seated Arms'
$profileDir = Join-Path $profiles 'Studio_V06_Seated_Arms'
$profileFile = Join-Path $profileDir 'basic.ini'
if (!(Test-Path -LiteralPath $profileFile)) {
    $previous = Join-Path $profiles 'Studio_V06_Earlier_Set_Private\basic.ini'
    $ini = [IO.File]::ReadAllText($previous)
    $ini = $ini -replace '(?m)^Name=Private V06 Wide(?=\r?$)', ('Name=' + $profileName)
    $ini = $ini -replace '(?m)^OutputCX=1280(?=\r?$)', 'OutputCX=1920'
    $ini = $ini -replace '(?m)^OutputCY=720(?=\r?$)', 'OutputCY=1080'
    $ini = $ini -replace '(?m)^RecQuality=Stream(?=\r?$)', 'RecQuality=HQ'
    $ini = $ini -replace '(?m)^RecEncoder=x264(?=\r?$)', 'RecEncoder=qsv'
    [IO.Directory]::CreateDirectory($profileDir) | Out-Null
    [IO.File]::WriteAllText($profileFile,$ini,[Text.UTF8Encoding]::new($false))
}
$argsList = @('--portable','--multi','--safe-mode','--profile',('"' + $profileName + '"'),'--collection',('"' + $collection + '"'),'--scene','"Studio Desk"')
Start-Process -FilePath $obs -WorkingDirectory (Split-Path $obs) -ArgumentList $argsList -WindowStyle Maximized

