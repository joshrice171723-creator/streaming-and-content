$ErrorActionPreference = 'Stop'
$previewScript = Join-Path -Path $PSScriptRoot -ChildPath 'serve.mjs'
& node $previewScript

