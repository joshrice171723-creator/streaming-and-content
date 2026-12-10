param([switch]$Check)
& (Join-Path $PSScriptRoot 'Raccoon Studio Face Tracking.ps1') -Check:$Check
