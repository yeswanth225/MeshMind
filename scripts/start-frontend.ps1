param([switch]$Lan)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'lan-host.ps1')
if($Lan){$env:MESHMIND_HOST_IP=Get-MeshMindLanHost}
$hostName=if($Lan){if(-not $env:MESHMIND_HOST_IP){throw 'Set MESHMIND_HOST_IP to the private LAN address'};$env:MESHMIND_HOST_IP}else{'127.0.0.1'}
$apiPort=if($env:MESHMIND_API_PORT){$env:MESHMIND_API_PORT}else{'8000'}
$apiUrl=if($env:MESHMIND_API_URL){$env:MESHMIND_API_URL.TrimEnd('/')}else{"http://${hostName}:$apiPort"}
$webPort=if($env:MESHMIND_WEB_PORT){[int]$env:MESHMIND_WEB_PORT}else{5173}
$publicApp=if($env:MESHMIND_PUBLIC_APP_URL){$env:MESHMIND_PUBLIC_APP_URL.TrimEnd('/')}else{"http://${hostName}:$webPort"}
$env:VITE_API_BASE_URL=$apiUrl
$env:VITE_PUBLIC_APP_URL=$publicApp
Push-Location (Join-Path $root 'apps/web')
try {
    $vite=Join-Path $root 'node_modules/vite/bin/vite.js'
    node $vite --host $(if($Lan){'0.0.0.0'}else{'127.0.0.1'}) --port $webPort --strictPort
} finally { Pop-Location }
