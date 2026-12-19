param([switch]$Lan,[string]$HostIp)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$runtime=Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
. (Join-Path $PSScriptRoot 'lan-host.ps1')
if($HostIp){
    if(-not $Lan){throw 'Use -Lan with -HostIp to advertise a LAN or hotspot address.'}
    $env:MESHMIND_HOST_IP=$HostIp
}

$apiPort=if($env:MESHMIND_API_PORT){[int]$env:MESHMIND_API_PORT}else{8000}
$webPort=if($env:MESHMIND_WEB_PORT){[int]$env:MESHMIND_WEB_PORT}else{5173}
foreach($entry in @(@{Name='MESHMIND_API_PORT';Value=$apiPort},@{Name='MESHMIND_WEB_PORT';Value=$webPort})){
    if($entry.Value -lt 1024 -or $entry.Value -gt 65535){throw "$($entry.Name) must be between 1024 and 65535"}
}
if($apiPort -eq $webPort){throw 'MESHMIND_API_PORT and MESHMIND_WEB_PORT must be different'}
# Fail before replacing service state/logs. A healthy older listener must not be
# mistaken for the new processes while their port-binding errors are still pending.
foreach($servicePort in @($apiPort,$webPort)){
    $probe=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Any,$servicePort)
    try{$probe.Start()}
    catch{throw "TCP port $servicePort is already in use. Run scripts/stop-host.ps1 to stop this repository's services, or stop the application using that port before starting MeshMind."}
    finally{$probe.Stop()}
}
if($Lan){$env:MESHMIND_HOST_IP=(Get-MeshMindLanHost)}
$hostAddress=if($Lan){$env:MESHMIND_HOST_IP}else{'127.0.0.1'}
$apiAddress=if($HostIp){"http://${hostAddress}:$apiPort"}elseif($env:MESHMIND_API_URL){$env:MESHMIND_API_URL.TrimEnd('/')}else{"http://${hostAddress}:$apiPort"}
$webAddress=if($HostIp){"http://${hostAddress}:$webPort"}elseif($env:MESHMIND_PUBLIC_APP_URL){$env:MESHMIND_PUBLIC_APP_URL.TrimEnd('/')}else{"http://${hostAddress}:$webPort"}
foreach($address in @(@{Name='MESHMIND_API_URL';Value=$apiAddress},@{Name='MESHMIND_PUBLIC_APP_URL';Value=$webAddress})){
    $uri=$null
    if(-not [Uri]::TryCreate($address.Value,[UriKind]::Absolute,[ref]$uri) -or $uri.Scheme -notin @('http','https') -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or $uri.AbsolutePath -ne '/'){throw "$($address.Name) must be an absolute HTTP(S) base URL without credentials, paths, or query strings"}
}
if($Lan -and $apiAddress -match '^http://(localhost|127\.0\.0\.1)(:|/|$)'){throw 'A LAN host cannot advertise localhost as its coordinator URL. Set MESHMIND_API_URL to the host-reachable address.'}
if($Lan -and $webAddress -match '^http://(localhost|127\.0\.0\.1)(:|/|$)'){throw 'A LAN host cannot advertise localhost as its frontend URL. Set MESHMIND_PUBLIC_APP_URL to the host-reachable address.'}
$env:MESHMIND_API_PORT=[string]$apiPort;$env:MESHMIND_WEB_PORT=[string]$webPort
$env:MESHMIND_API_URL=$apiAddress;$env:MESHMIND_PUBLIC_APP_URL=$webAddress
$shell=(Get-Process -Id $PID).Path
$apiArgs=@('-NoProfile','-File',(Join-Path $PSScriptRoot 'start-coordinator.ps1'))
$webArgs=@('-NoProfile','-File',(Join-Path $PSScriptRoot 'start-frontend.ps1'))
if($Lan){$apiArgs+='-Lan';$webArgs+='-Lan'}
$api=Start-Process -FilePath $shell -ArgumentList $apiArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'coordinator.stdout.log') -RedirectStandardError (Join-Path $runtime 'coordinator.stderr.log')
$web=Start-Process -FilePath $shell -ArgumentList $webArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'web.stdout.log') -RedirectStandardError (Join-Path $runtime 'web.stderr.log')
@{coordinator=$api.Id;frontend=$web.Id;lan=$Lan.IsPresent;host_ip=$hostAddress;api_url=$apiAddress;frontend_url=$webAddress;api_port=$apiPort;frontend_port=$webPort}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $runtime 'services.json')

$handler=[System.Net.Http.HttpClientHandler]::new();$handler.UseProxy=$false
$client=[System.Net.Http.HttpClient]::new($handler);$client.Timeout=[TimeSpan]::FromSeconds(2)
try{
    foreach($service in @(@{name='coordinator';url="$apiAddress/api/health";process=$api},@{name='frontend';url=$webAddress;process=$web})){
        $ready=$false
        for($attempt=0;$attempt -lt 60;$attempt++){
            $service.process.Refresh();if($service.process.HasExited){break}
            try{$response=$client.GetAsync($service.url).GetAwaiter().GetResult();$ready=$response.IsSuccessStatusCode;$response.Dispose();if($ready){break}}catch{}
            Start-Sleep -Milliseconds 250
        }
        if(-not $ready){throw "$($service.name) failed health check at $($service.url). Review .runtime/$($service.name).stderr.log and check whether the configured port is already in use."}
    }
}catch{
    Write-Error $_
    Write-Warning 'A service may still be starting. Run .\scripts\stop-host.ps1 before retrying.'
    throw
}finally{$client.Dispose()}

Write-Output "Host IPv4: $hostAddress"
Write-Output "Frontend:  $webAddress"
Write-Output "Coordinator API: $apiAddress"
Write-Output "Health check: $apiAddress/api/health"
Write-Output "OpenAPI: $apiAddress/openapi.json"
Write-Output "Worker coordinator URL: $apiAddress (never use localhost on another laptop)"
Write-Output "Service processes: coordinator $($api.Id), frontend $($web.Id)"
Write-Output 'Windows Firewall was not changed. Use scripts/firewall-lan.ps1 only after reviewing its Private/LocalSubnet rules.'
