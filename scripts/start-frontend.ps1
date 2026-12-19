param([switch]$Lan)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'lan-host.ps1')
if($Lan){$env:MESHMIND_HOST_IP=Get-MeshMindLanHost}
$hostName=if($Lan){if(-not $env:MESHMIND_HOST_IP){throw 'Set MESHMIND_HOST_IP to the private LAN address'};$env:MESHMIND_HOST_IP}else{'127.0.0.1'}
$apiPort=if($env:MESHMIND_API_PORT){$env:MESHMIND_API_PORT}else{'8000'}
$env:VITE_API_BASE_URL="http://${hostName}:$apiPort"
Push-Location (Join-Path $root 'apps/web')
try {
    $vite=Join-Path $root 'node_modules/vite/bin/vite.js'
    node $vite --host $(if($Lan){'0.0.0.0'}else{'127.0.0.1'}) --port 5173
} finally { Pop-Location }
