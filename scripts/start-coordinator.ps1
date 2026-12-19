param([switch]$Lan)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'lan-host.ps1')
if($Lan){$env:MESHMIND_HOST_IP=Get-MeshMindLanHost}
$runtime=Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$secretPath=Join-Path $runtime 'jwt-secret.txt'
if (-not (Test-Path -LiteralPath $secretPath)) {
    $bytes=New-Object byte[] 48
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    [IO.File]::WriteAllText($secretPath,[Convert]::ToHexString($bytes))
}
$env:JWT_SECRET=[IO.File]::ReadAllText($secretPath).Trim()
$env:DATABASE_URL='sqlite:///'+((Join-Path $runtime 'meshmind.db').Replace('\','/'))
$env:APP_ENV='development'
$env:BIND_HOST=if($Lan){'0.0.0.0'}else{'127.0.0.1'}
$env:BIND_PORT=if($env:MESHMIND_API_PORT){$env:MESHMIND_API_PORT}else{'8000'}
$hostName=if($Lan){if(-not $env:MESHMIND_HOST_IP){throw 'Set MESHMIND_HOST_IP to the private LAN address'};$env:MESHMIND_HOST_IP}else{'127.0.0.1'}
$webPort=if($env:MESHMIND_WEB_PORT){$env:MESHMIND_WEB_PORT}else{'5173'}
$publicApp=if($env:MESHMIND_PUBLIC_APP_URL){$env:MESHMIND_PUBLIC_APP_URL.TrimEnd('/')}else{"http://${hostName}:$webPort"}
$allowedOrigins=@($publicApp,"http://localhost:$webPort","http://127.0.0.1:$webPort")
if($Lan){
    # Existing host tabs may still use the upstream Ethernet address after switching
    # to Mobile Hotspot. Allow only this host's active physical IPv4 aliases.
    $allowedOrigins+=@(Get-MeshMindPrivateAddresses | ForEach-Object { "http://${_}:$webPort" })
}
$env:CORS_ORIGINS=($allowedOrigins | Select-Object -Unique) -join ','
Push-Location (Join-Path $root 'apps/coordinator')
try {
    python -m alembic upgrade head
    if($LASTEXITCODE -ne 0){throw 'Database migration failed'}
    python run.py
} finally { Pop-Location }
