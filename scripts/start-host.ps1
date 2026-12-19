param([switch]$Lan)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$runtime=Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
. (Join-Path $PSScriptRoot 'lan-host.ps1')
if($Lan){$env:MESHMIND_HOST_IP=Get-MeshMindLanHost}
$shell=(Get-Process -Id $PID).Path
$mode=if($Lan){'-Lan'}else{''}
$apiArgs=@('-NoProfile','-File',(Join-Path $PSScriptRoot 'start-coordinator.ps1'))
$webArgs=@('-NoProfile','-File',(Join-Path $PSScriptRoot 'start-frontend.ps1'))
if($Lan){$apiArgs+='-Lan';$webArgs+='-Lan'}
$api=Start-Process -FilePath $shell -ArgumentList $apiArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'coordinator.stdout.log') -RedirectStandardError (Join-Path $runtime 'coordinator.stderr.log')
$web=Start-Process -FilePath $shell -ArgumentList $webArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'web.stdout.log') -RedirectStandardError (Join-Path $runtime 'web.stderr.log')
@{coordinator=$api.Id;frontend=$web.Id}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $runtime 'services.json')
$hostName=if($Lan){$env:MESHMIND_HOST_IP}else{'127.0.0.1'}
$apiPort=if($env:MESHMIND_API_PORT){$env:MESHMIND_API_PORT}else{'8000'}
$handler=[System.Net.Http.HttpClientHandler]::new()
$handler.UseProxy=$false
$client=[System.Net.Http.HttpClient]::new($handler)
$client.Timeout=[TimeSpan]::FromSeconds(2)
try {
    foreach($service in @(@{name='coordinator';url="http://${hostName}:$apiPort/api/health";process=$api},@{name='frontend';url="http://${hostName}:5173";process=$web})) {
        $ready=$false
        for($attempt=0;$attempt -lt 40;$attempt++) {
            $service.process.Refresh()
            if($service.process.HasExited){break}
            try {$response=$client.GetAsync($service.url).GetAwaiter().GetResult();$ready=$response.IsSuccessStatusCode;$response.Dispose();if($ready){break}} catch {}
            Start-Sleep -Milliseconds 250
        }
        if(-not $ready){throw "$($service.name) did not start at $($service.url). Check .runtime/$($service.name).stderr.log and existing port listeners."}
    }
} finally {$client.Dispose()}
Write-Output "Frontend: http://${hostName}:5173"
Write-Output "Health: http://${hostName}:$apiPort/api/health"
Write-Output "Processes: coordinator $($api.Id), frontend $($web.Id)"
