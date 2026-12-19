$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$state=Join-Path $root '.runtime/services.json'
if(-not (Test-Path -LiteralPath $state)){Write-Output 'No host service state found';return}
$services=Get-Content -LiteralPath $state -Raw|ConvertFrom-Json
$agentState=Join-Path $root '.runtime/agent-live.json'
$networkState=Join-Path $root '.runtime/network-lab-live.json'
if(Test-Path -LiteralPath $networkState){
    $workers=Get-Content -LiteralPath $networkState -Raw|ConvertFrom-Json
    foreach($workerId in @($workers.pids)){
        $worker=Get-CimInstance Win32_Process -Filter "ProcessId=$workerId" -ErrorAction SilentlyContinue
        if($worker -and $worker.Name -eq 'node.exe' -and $worker.CommandLine -match 'src/cli\.ts start'){
            Stop-Process -Id $workerId -ErrorAction SilentlyContinue
            Write-Output "Stopped local demo worker $workerId"
        }
    }
    Remove-Item -LiteralPath $networkState
}
if(Test-Path -LiteralPath $agentState){
    $agent=Get-Content -LiteralPath $agentState -Raw|ConvertFrom-Json
    $agentProcess=Get-CimInstance Win32_Process -Filter "ProcessId=$($agent.pid)" -ErrorAction SilentlyContinue
    if($agentProcess -and $agentProcess.Name -eq 'node.exe' -and $agentProcess.CommandLine -match 'src/cli\.ts start'){
        Stop-Process -Id $agent.pid -ErrorAction SilentlyContinue
        Write-Output "Stopped demo agent $($agent.pid)"
    }
    Remove-Item -LiteralPath $agentState
}
foreach($id in @($services.frontend,$services.coordinator)){
    if(-not $id){continue}
    $wrapper=Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
    if(-not $wrapper -or $wrapper.Name -notin @('pwsh.exe','powershell.exe') -or $wrapper.CommandLine -notmatch 'start-(coordinator|frontend)\.ps1'){continue}
    $children=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$id" -ErrorAction SilentlyContinue)
    foreach($child in $children){
        if($child.Name -in @('python.exe','node.exe') -and $child.CommandLine -match '(run\.py|vite\.js)'){
            Stop-Process -Id $child.ProcessId -ErrorAction SilentlyContinue
            Write-Output "Stopped service process $($child.ProcessId)"
        }
    }
    Stop-Process -Id $id -ErrorAction SilentlyContinue
    Write-Output "Stopped service wrapper $id"
}
$remaining=@(@($services.frontend,$services.coordinator) | Where-Object {$_ -and (Get-Process -Id $_ -ErrorAction SilentlyContinue)})
if($remaining.Count -gt 0){Write-Warning "Service wrappers still running: $($remaining -join ', '). State file retained for a later stop attempt.";return}
Remove-Item -LiteralPath $state
