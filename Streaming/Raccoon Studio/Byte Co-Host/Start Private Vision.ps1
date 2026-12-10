$ErrorActionPreference = 'Stop'
$dir = Join-Path $PSScriptRoot 'Local Inference'
$server = Join-Path $dir 'Engine\llama-server.exe'
$model = Join-Path $dir 'Qwen3VL-2B-Instruct-Q4_K_M.gguf'
$vision = Join-Path $dir 'mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf'
foreach($file in @($server,$model,$vision)){
    if(!(Test-Path -LiteralPath $file -PathType Leaf)){throw "Still missing a verified local inference file: $file"}
}
$socket = [System.Net.Sockets.TcpClient]::new()
try {
    $probe = $socket.ConnectAsync('127.0.0.1',4581)
    $listening = $probe.Wait(1200) -and $socket.Connected
} catch { $listening=$false } finally { $socket.Dispose() }
if($listening){
    $models = Invoke-RestMethod -Uri 'http://127.0.0.1:4581/v1/models' -TimeoutSec 5
    if(@($models.data.id) -contains 'byte-vision'){return}
    throw 'Port 4581 belongs to another model. No process started.'
}
$argsList=@('--host','127.0.0.1','--port','4581','--alias','byte-vision','--no-webui',
    '--model',('"{0}"' -f $model),'--mmproj',('"{0}"' -f $vision),
    '--ctx-size','3072','--parallel','1','--threads','3','--threads-batch','3','--prio','-1','--n-gpu-layers','0','--no-mmproj-offload')
$p=Start-Process -FilePath $server -ArgumentList $argsList -WorkingDirectory (Split-Path $server) -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $dir 'server-output.log') -RedirectStandardError (Join-Path $dir 'server-error.log')
for($i=0;$i -lt 80;$i++){
    Start-Sleep -Milliseconds 750
    if($p.HasExited){throw "Local inference exited. See server-error.log."}
    try{
        $info=Invoke-RestMethod -Uri 'http://127.0.0.1:4581/v1/models' -TimeoutSec 2
        if(@($info.data.id) -contains 'byte-vision'){Write-Host 'Byte vision is ready on loopback'; return}
    }catch{}
}
throw 'Local inference is still loading or did not respond.'


