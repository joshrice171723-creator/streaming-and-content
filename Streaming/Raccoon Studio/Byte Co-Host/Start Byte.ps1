$ErrorActionPreference = 'Stop'
if (Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 4573 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host 'Port 4573 already has a listener. If Byte is running, use http://127.0.0.1:4573/control.'
    exit 1
}
if ([string]::IsNullOrWhiteSpace($env:BYTE_MODEL)) {
    Write-Host 'Byte starts in demo mode. Mic and gameplay analysis require an installed local model.'
}
node (Join-Path $PSScriptRoot 'server.mjs')
