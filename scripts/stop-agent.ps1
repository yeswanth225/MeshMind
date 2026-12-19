$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$configPath=if($env:MESHMIND_AGENT_CONFIG){$env:MESHMIND_AGENT_CONFIG}else{Join-Path $env:USERPROFILE '.meshmind/agent.json'}
if(-not (Test-Path -LiteralPath $configPath)){Write-Output 'No local agent configuration found.';return}
$env:MESHMIND_AGENT_CONFIG=$configPath
Push-Location (Join-Path $root 'apps/agent')
try{node src/cli.ts stop;if($LASTEXITCODE -ne 0){throw 'Could not request a graceful agent stop.'}}
finally{Pop-Location}
