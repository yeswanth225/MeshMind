param(
    [string]$CoordinatorUrl,
    [string]$FrontendUrl,
    [switch]$SkipFrontend,
    [switch]$CheckAgent
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$statePath=Join-Path $root '.runtime/services.json'
if(-not $CoordinatorUrl -and $env:MESHMIND_API_URL){$CoordinatorUrl=$env:MESHMIND_API_URL}
if(-not $CoordinatorUrl -and (Test-Path -LiteralPath $statePath)){
    $state=Get-Content -LiteralPath $statePath -Raw|ConvertFrom-Json
    $CoordinatorUrl=$state.api_url
    if(-not $FrontendUrl){$FrontendUrl=$state.frontend_url}
}
if(-not $CoordinatorUrl){throw 'Pass -CoordinatorUrl http://HOST_LAN_IP:8000. On the host, start MeshMind first or set MESHMIND_API_URL.'}
$api=$null
if(-not [Uri]::TryCreate($CoordinatorUrl,[UriKind]::Absolute,[ref]$api) -or $api.Scheme -notin @('http','https') -or $api.UserInfo -or $api.Query -or $api.Fragment -or $api.AbsolutePath -ne '/'){throw 'CoordinatorUrl must be a base HTTP(S) URL without credentials, paths, or a query string.'}
$CoordinatorUrl=$CoordinatorUrl.TrimEnd('/')
$handler=[System.Net.Http.HttpClientHandler]::new()
$handler.UseProxy=$false
$client=[System.Net.Http.HttpClient]::new($handler)
$client.Timeout=[TimeSpan]::FromSeconds(5)
try{
Write-Output 'Private IPv4 addresses on this laptop:'
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {$_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -and $_.AddressState -eq 'Preferred'} | ForEach-Object {Write-Output "  $($_.InterfaceAlias): $($_.IPAddress)"}
Write-Output "Coordinator URL: $CoordinatorUrl"
$passed=$true
Write-Output "Checking TCP $($api.Port) and coordinator health..."
$tcp=Test-NetConnection -ComputerName $api.Host -Port $api.Port -WarningAction SilentlyContinue
if(-not $tcp.TcpTestSucceeded){Write-Error "Cannot reach $($api.Host):$($api.Port). Check same LAN, host address, host process, and reviewed Private/LocalSubnet firewall rules." -ErrorAction Continue;$passed=$false}
else{
    try{$response=$client.GetAsync("$CoordinatorUrl/api/health").GetAwaiter().GetResult();if(-not $response.IsSuccessStatusCode){throw "HTTP $([int]$response.StatusCode)"};$health=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult()|ConvertFrom-Json;if($health.status -ne 'ok'){throw 'Unexpected health response'};Write-Output "Coordinator health: OK ($($health.service))";$response.Dispose()}
    catch{Write-Error "Coordinator health request failed: $($_.Exception.Message)" -ErrorAction Continue;$passed=$false}
}
if(-not $SkipFrontend -and $FrontendUrl){
    $web=$null
    if(-not [Uri]::TryCreate($FrontendUrl,[UriKind]::Absolute,[ref]$web) -or $web.Scheme -notin @('http','https')){throw 'FrontendUrl must be an absolute HTTP(S) URL.'}
    Write-Output "Checking frontend $FrontendUrl ..."
    $webTcp=Test-NetConnection -ComputerName $web.Host -Port $web.Port -WarningAction SilentlyContinue
    if(-not $webTcp.TcpTestSucceeded){Write-Error "Frontend TCP connection failed at $($web.Host):$($web.Port)." -ErrorAction Continue;$passed=$false}
    else{try{$response=$client.GetAsync($FrontendUrl).GetAwaiter().GetResult();if(-not $response.IsSuccessStatusCode){throw "HTTP $([int]$response.StatusCode)"};$response.Dispose();Write-Output 'Frontend HTTP: OK'}catch{Write-Error "Frontend request failed: $($_.Exception.Message)" -ErrorAction Continue;$passed=$false}}
    try{
        $origin=$web.GetLeftPart([UriPartial]::Authority)
        $request=[System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::Options,"$CoordinatorUrl/api/health")
        $request.Headers.Add('Origin',$origin);$request.Headers.Add('Access-Control-Request-Method','GET')
        $response=$client.SendAsync($request).GetAwaiter().GetResult()
        $allow=$response.Headers.Contains('Access-Control-Allow-Origin') -and $response.Headers.GetValues('Access-Control-Allow-Origin') -contains $origin
        if(-not $allow){throw "CORS did not allow frontend origin $origin"}
        $response.Dispose();$request.Dispose();Write-Output "Coordinator CORS: allows $origin"
    }catch{Write-Error "Coordinator CORS check failed: $($_.Exception.Message)" -ErrorAction Continue;$passed=$false}
}
if($CheckAgent){
    $configPath=if($env:MESHMIND_AGENT_CONFIG){$env:MESHMIND_AGENT_CONFIG}else{Join-Path $env:USERPROFILE '.meshmind/agent.json'}
    if(Test-Path -LiteralPath $configPath){
        Push-Location (Join-Path $root 'apps/agent')
        try{node src/cli.ts status;if($LASTEXITCODE -ne 0){$passed=$false}}finally{Pop-Location}
    }else{Write-Output 'Local agent: not configured on this laptop.'}
}
if(-not $passed){throw 'One or more coordinator connectivity checks failed.'}
Write-Output 'Connectivity checks passed.'
}finally{$client.Dispose()}
