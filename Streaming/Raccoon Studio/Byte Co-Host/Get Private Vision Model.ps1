param([switch]$ModelsOnly)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$dest = Join-Path $PSScriptRoot 'Local Inference'
New-Item -ItemType Directory -Path $dest -Force | Out-Null
if(!$ModelsOnly){
$rel = Invoke-RestMethod 'https://api.github.com/repos/ggml-org/llama.cpp/releases/latest' -TimeoutSec 35
$zip = @($rel.assets | Where-Object { $_.name -match '^llama-.*-bin-win-cpu-x64\.zip$' })
if($zip.Count -ne 1 -or $zip[0].digest -notmatch '^sha256:[0-9a-f]{64}$'){throw 'Could not verify official CPU release metadata.'}
}
$files = Invoke-RestMethod 'https://huggingface.co/api/models/Qwen/Qwen3-VL-2B-Instruct-GGUF/tree/main' -TimeoutSec 35
$models = @($files | Where-Object path -in 'Qwen3VL-2B-Instruct-Q4_K_M.gguf','mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf')
if($models.Count -ne 2){throw 'Expected GGUF model or projector not found.'}
function Get-VerifiedFile($url, $file, $sha){
  $tmp = "$file.download"
  if ((Test-Path -LiteralPath $file) -and (Get-FileHash -LiteralPath $file).Hash.ToLower() -eq $sha) { return }
  if(Test-Path -LiteralPath $file){throw "Existing file failed SHA-256: $file"}
  curl.exe --location --fail --silent --show-error --connect-timeout 20 --max-time 650 --retry 1 --output "$tmp" "$url"
  if($LASTEXITCODE -ne 0){throw "Download failed: $url"}
  if((Get-FileHash -LiteralPath $tmp).Hash.ToLower() -ne $sha){throw "Unexpected checksum: $tmp"}
  Move-Item -LiteralPath $tmp -Destination $file
  "Verified $(Split-Path $file -Leaf)"
}
if(!$ModelsOnly){
$archive = Join-Path $dest $zip[0].name
Get-VerifiedFile $zip[0].browser_download_url $archive ($zip[0].digest.Split(':')[1])
$engine = Join-Path $dest 'Engine'
if(!(Test-Path -LiteralPath (Join-Path $engine 'llama-server.exe'))){
  Expand-Archive -LiteralPath $archive -DestinationPath $engine
}
}
foreach($m in $models){
  if($m.lfs.oid -notmatch '^[0-9a-f]{64}$'){throw 'No verified digest for model'}
  Get-VerifiedFile ("https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/resolve/main/" + $m.path) (Join-Path $dest $m.path) $m.lfs.oid
}
'Portable model verified. Nothing installed globally, and no local input has left this computer.'


