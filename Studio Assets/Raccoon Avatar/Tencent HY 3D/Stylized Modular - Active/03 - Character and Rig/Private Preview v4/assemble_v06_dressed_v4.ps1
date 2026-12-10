param(
    [Parameter(Mandatory=$true)][string]$FinalFacePath,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Fa-f0-9]{64}$')][string]$FinalFaceSHA256
)
$ErrorActionPreference = 'Stop'
$taskBuild = $PSScriptRoot
$taskActive = Split-Path -Parent (Split-Path -Parent $taskBuild)
$taskBlender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
$taskSource = [System.IO.Path]::GetFullPath($FinalFacePath)
if ([System.IO.Path]::GetFileName($taskSource) -match 'Candidate|Motion|Study') {
    throw 'Use the final released face. Preserve candidate and motion sources.'
}
if ((Get-FileHash -LiteralPath $taskSource -Algorithm SHA256).Hash.ToLower() -ne $FinalFaceSHA256.ToLower()) {
    throw 'The final face does not match its explicit SHA256.'
}
$taskGear = Join-Path $taskBuild 'Raccoon - Headgear Stage 5 v7b - Seated Pods.blend'
$taskRepair = Join-Path $taskBuild 'Raccoon - Dressed Master v2.blend'
$taskOutput = Join-Path $taskBuild 'Raccoon - Dressed Master v4.blend'
$taskReport = Join-Path $taskActive '05 - Review Previews\Private Preview v4\Stage 5 - Dressed Final v4'
& $taskBlender -b -t 2 --python (Join-Path $taskBuild 'build_v4_dressed_from_clothing_patch.py') -- `
    --face $taskSource --face-sha256 $FinalFaceSHA256 `
    --gear $taskGear --gear-sha256 '81bf6672161c4695c639d63046302441b872cf6681981cee61570286bf5004c1' `
    --repair-master $taskRepair --output $taskOutput --report-dir $taskReport
if ($LASTEXITCODE -ne 0) { throw 'The new dressed assembly did not complete.' }
