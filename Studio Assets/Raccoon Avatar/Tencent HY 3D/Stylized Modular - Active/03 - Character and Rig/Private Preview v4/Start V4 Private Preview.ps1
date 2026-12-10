$ErrorActionPreference = 'Stop'
$studio = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\..\..\..\..')
$server = Join-Path $studio.Path 'Streaming\Raccoon Studio\Raccoon Private Runtime\serve.mjs'
& node $server --stylized-v4
