param([switch]$RenderStills)
$ErrorActionPreference='Stop'
$exe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
$project=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Streaming & Content'
$original=Join-Path $project 'Studio Assets\Co-Host\Shells\Byte - Expression Rig.blend'
$out=Join-Path $project 'Studio Assets\Co-Host\Animations\Byte - Hover and Gesture 01'
$script=Join-Path $PSScriptRoot 'Build Byte Motion.py'
$cpu=[int](Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
$memory=[int](Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory).AvailableMBytes
$freeFloor=if($RenderStills){3072}else{2048}
$cpuCeil=if($RenderStills){55}else{65}
if($cpu -gt $cpuCeil -or $memory -lt $freeFloor) {
  Write-Output "Skipped launch to protect current work. CPU $cpu%, available RAM $memory MB."
  exit 2
}
$target=Join-Path $out 'Byte - Hover and Gesture 01.blend'
if(Test-Path -LiteralPath $target){throw 'The proof exists already. This script does not overwrite it.'}
[void][IO.Directory]::CreateDirectory($out)
$scratch=Join-Path $env:TEMP ('Dot Byte Motion Input ' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($scratch)
$copy=Join-Path $scratch 'Byte - Expression Rig - Safe Input Copy.blend'
$hash=(Get-FileHash -LiteralPath $original).Hash
Copy-Item -LiteralPath $original -Destination $copy
$args=@('--factory-startup','--disable-autoexec','--background',$copy,'--threads','1','--python-exit-code','5','--python',$script,'--',$out)
if($RenderStills){$args+='render-stills'}
& $exe @args
$exitCode=$LASTEXITCODE
if((Get-FileHash -LiteralPath $original).Hash -ne $hash){throw 'Original expression rig changed during the build; check the source.'}
exit $exitCode

