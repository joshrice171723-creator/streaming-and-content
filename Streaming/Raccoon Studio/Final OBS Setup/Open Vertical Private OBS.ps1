$ErrorActionPreference = 'Stop'
$obs = Join-Path $PSScriptRoot 'Private OBS\bin\64bit\obs64.exe'
$existing = Get-Process obs64 -ErrorAction SilentlyContinue | Where-Object Path -eq $obs
if ($existing) { throw 'Close the private OBS window before switching orientation. Leave your normal OBS alone.' }
Start-Process -FilePath $obs -WorkingDirectory (Split-Path $obs) -ArgumentList '--portable','--multi','--profile','"Private Vertical 30"','--collection','"Raccoon Studio - Vertical (Private)"'
