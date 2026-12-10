[CmdletBinding()]
param(
    [switch]$ReplaceSavedKey,
    [switch]$OpenController,
    [switch]$ServerOnly,
    [switch]$Desktop
)

$ErrorActionPreference = 'Stop'
$controllerUrl = 'http://127.0.0.1:4574/'
$background = $OpenController -or $ServerOnly -or $Desktop

function Test-ControllerReady {
    try {
        $response = Invoke-WebRequest -Uri $controllerUrl -UseBasicParsing -TimeoutSec 2 -MaximumRedirection 0
        return $response.StatusCode -eq 200 -and $response.Content.Contains('<title>Stream Controller</title>')
    } catch {
        return $false
    }
}

function Start-ControllerServer {
    $nodeExe = Join-Path $env:ProgramFiles 'nodejs\node.exe'
    if (!(Test-Path -LiteralPath $nodeExe)) {
        $nodeExe = (Get-Command node -CommandType Application | Select-Object -First 1).Source
    }
    $keyDirectory = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Byte Gemini Live'
    $savedKeyPath = Join-Path $keyDirectory 'gemini-key.dpapi'
    $secret = $null
    $secretPointer = [IntPtr]::Zero
    $keyForChild = $env:GEMINI_API_KEY
    $info = [System.Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $nodeExe
    $info.WorkingDirectory = $PSScriptRoot
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $background
    $info.Arguments = '"' + (Join-Path $PSScriptRoot 'server.mjs') + '"'
    if ($Desktop) {
        # Give the controller the desktop's stdin pipe and forward its readiness message.
        $info.RedirectStandardOutput = $true
        $info.Arguments += ' --desktop-parent'
    }
    try {
        if ([string]::IsNullOrWhiteSpace($keyForChild)) {
            Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1')
            if (!$ReplaceSavedKey -and (Test-Path -LiteralPath $savedKeyPath)) {
                $secret = Get-Content -LiteralPath $savedKeyPath -Raw | ConvertTo-SecureString
                Write-Host 'Using the Gemini key saved for this Windows account.'
            } elseif (!$background) {
                $secret = Read-Host 'Google AI Studio Gemini API key (input hidden; leave blank for offline controls)' -AsSecureString
                if ($secret.Length -gt 0) {
                    [IO.Directory]::CreateDirectory($keyDirectory) | Out-Null
                    [IO.File]::WriteAllText($savedKeyPath, (ConvertFrom-SecureString -SecureString $secret))
                    Write-Host 'Saved the Gemini key with Windows user encryption.'
                }
            }
            if ($secret.Length -gt 0) {
                $secretPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
                $keyForChild = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($secretPointer)
            }
        }
        if ([string]::IsNullOrWhiteSpace($keyForChild)) {
            $info.EnvironmentVariables.Remove('GEMINI_API_KEY')
        } else {
            $info.EnvironmentVariables['GEMINI_API_KEY'] = $keyForChild
        }
        $child = [System.Diagnostics.Process]::Start($info)
    } finally {
        $info.EnvironmentVariables.Remove('GEMINI_API_KEY')
        $keyForChild = $null
        if ($secretPointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($secretPointer) }
        if ($secret) { $secret.Dispose() }
    }
    return $child
}

if ($Desktop) {
    $child = Start-ControllerServer
    try {
        $output = $child.StandardOutput.BaseStream.CopyToAsync([Console]::OpenStandardOutput())
        $child.WaitForExit()
        $null = $output.GetAwaiter().GetResult()
        exit $child.ExitCode
    } finally {
        $child.Dispose()
    }
}

if (!$background) {
    $child = Start-ControllerServer
    try { $child.WaitForExit() }
    finally { if (!$child.HasExited) { $child.Kill() } }
    return
}

$launchLock = [System.Threading.Mutex]::new($false, 'Local\StreamControllerDesktop4574')
$lockHeld = $false
try {
    try { $lockHeld = $launchLock.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $lockHeld = $true }
    if (!$lockHeld) { return }
    if (!(Test-ControllerReady)) {
        $child = Start-ControllerServer
        $ready = $false
        for ($attempt = 0; $attempt -lt 20; $attempt++) {
            if (Test-ControllerReady) { $ready = $true; break }
            if ($child.HasExited) { break }
            Start-Sleep -Milliseconds 300
        }
        if (!$ready) { throw 'The local controller did not respond on port 4574.' }
    }
    if (!$ServerOnly) { Start-Process -FilePath $controllerUrl }
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    $null = [System.Windows.Forms.MessageBox]::Show(
        "Stream Controller could not open. Run Start Private Gemini.ps1 in a terminal to see the startup error.",
        'Stream Controller', 'OK', 'Error')
} finally {
    if ($lockHeld) { $launchLock.ReleaseMutex() }
    $launchLock.Dispose()
}

