$ErrorActionPreference = 'Stop'
$collection = 'Raccoon Studio - V06 Byte Preview (Private)'
$filename = 'Studio_V06_Byte_Preview.json'
$portable = Join-Path $PSScriptRoot 'Private OBS'
$obs = Join-Path $portable 'bin\64bit\obs64.exe'
$existing = Get-Process obs64 -ErrorAction SilentlyContinue | Where-Object Path -eq $obs
if ($existing) {
    if ($existing.MainWindowTitle -like "*$collection*") { return }
    throw 'Close the other portable OBS window before opening the Byte preview.'
}
$byte = Invoke-WebRequest -Uri 'http://127.0.0.1:4574/body' -TimeoutSec 4
if ($byte.StatusCode -ne 200) { throw 'Start the local Byte controller before opening the preview.' }
& (Join-Path $PSScriptRoot 'Open V06 Seated Arms Private OBS.ps1') -PrepareOnly

$source = Join-Path $PSScriptRoot ('Scene Collections\' + $filename)
$target = Join-Path $portable ('config\obs-studio\basic\scenes\' + $filename)
if (!(Test-Path -LiteralPath $target)) { Copy-Item -LiteralPath $source -Destination $target }

Start-Process -FilePath $obs -WorkingDirectory (Split-Path $obs) -WindowStyle Maximized -ArgumentList @(
    '--portable', '--multi', '--profile', '"Private V06 Seated Arms"',
    '--collection', ('"' + $collection + '"'), '--scene', '"02 - Studio Desk"'
)
