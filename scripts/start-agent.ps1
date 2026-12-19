param([switch]$AllowInsecureLan)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$configPath=if($env:MESHMIND_AGENT_CONFIG){$env:MESHMIND_AGENT_CONFIG}else{Join-Path $env:USERPROFILE '.meshmind/agent.json'}
if(-not (Test-Path -LiteralPath $configPath)){throw "Agent is not configured. Run .\scripts\setup-agent.ps1 first. Expected: $configPath"}
$env:MESHMIND_AGENT_CONFIG=$configPath
$saved=Get-Content -LiteralPath $configPath -Raw|ConvertFrom-Json
if(-not $saved.deviceToken){throw 'Agent has not been enrolled yet. Run scripts/setup-agent.ps1 and redeem a one-time setup code.'}
Write-Output "Starting device '$($saved.deviceName)' and worker for project $($saved.projectId). Coordinator: $($saved.serverUrl)"
try{& (Join-Path $PSScriptRoot 'check-connection.ps1') -CoordinatorUrl $saved.serverUrl -SkipFrontend}
catch{Write-Warning 'Coordinator preflight is currently unavailable. The agent will continue with bounded reconnect attempts.'}
Write-Output 'Press Ctrl+C to stop gracefully. From another PowerShell, run .\scripts\stop-agent.ps1.'
$hadInsecureSetting=Test-Path Env:MESHMIND_ALLOW_INSECURE_LAN
$previousInsecureSetting=$env:MESHMIND_ALLOW_INSECURE_LAN
if($AllowInsecureLan){$env:MESHMIND_ALLOW_INSECURE_LAN='1'}
Push-Location (Join-Path $root 'apps/agent')
try{node src/cli.ts start;if($LASTEXITCODE -ne 0){throw 'Agent process exited with an error.'}}
finally{
    Pop-Location
    if($hadInsecureSetting){$env:MESHMIND_ALLOW_INSECURE_LAN=$previousInsecureSetting}
    else{Remove-Item Env:MESHMIND_ALLOW_INSECURE_LAN -ErrorAction SilentlyContinue}
}
