$ErrorActionPreference = 'Stop'
$obs = Join-Path $PSScriptRoot 'Private OBS\bin\64bit\obs64.exe'
$existing = Get-Process obs64 -ErrorAction SilentlyContinue | Where-Object Path -eq $obs
if ($existing) {
    if ($existing.MainWindowTitle -like '*Integrated Wide (Private)') {
        (New-Object -ComObject WScript.Shell).AppActivate($existing.Id) | Out-Null
        return
    }
    throw 'Close the portable review window first. Leave regular OBS alone.'
}
$status = Invoke-RestMethod 'http://127.0.0.1:17849/status' -TimeoutSec 5
if ($status.avatarHash -ne 'cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279') {
    throw 'The local avatar viewer is not serving the verified V06 rig.'
}
Start-Process -FilePath $obs -WorkingDirectory (Split-Path $obs) -ArgumentList '--portable','--multi','--profile','"Private Wide 30"','--collection','"Raccoon Studio - Integrated Wide (Private)"','--safe-mode' -WindowStyle Maximized
