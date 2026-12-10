$ErrorActionPreference='Stop'
$exe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
$project=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Streaming & Content'
$proofRoot=Join-Path $project 'Studio Assets\Co-Host\Animations\Byte - Hover and Gesture 01'
$blend=Join-Path $proofRoot 'Byte - Hover and Gesture 01.blend'
$out=Join-Path $proofRoot 'Visual Check'
$script=Join-Path $PSScriptRoot 'Render Byte Motion Proof.py'
if(Test-Path -LiteralPath $out){throw 'Visual Check already exists. Stop to avoid duplicating or replacing review files.'}
$cpu=[int](Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
$memory=[int](Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory).AvailableMBytes
if($cpu -gt 55 -or $memory -lt 3072) {
  Write-Output "Skipped visual check to protect current work. CPU $cpu%, available RAM $memory MB. No Blender process was started."
  exit 2
}
[void][IO.Directory]::CreateDirectory($out)
& $exe --factory-startup --disable-autoexec --background $blend --threads 1 --python-exit-code 5 --python $script -- $out
$result=$LASTEXITCODE
if($result -ne 0){exit $result}
$ffmpeg=Get-Command ffmpeg -ErrorAction SilentlyContinue
if($ffmpeg){
 & $ffmpeg.Source -nostdin -hide_banner -loglevel error -threads 1 -i (Join-Path $out 'Byte - 01 Neutral.png') -i (Join-Path $out 'Byte - 02 Raised Gesture.png') -i (Join-Path $out 'Byte - 03 Return.png') -filter_complex_threads 1 -filter_complex 'hstack=inputs=3' -frames:v 1 (Join-Path $out 'Byte - Neutral, Gesture, Return.png')
 if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
}
Get-ChildItem -LiteralPath $out -File | Select-Object Name,Length | ConvertTo-Json -Compress

