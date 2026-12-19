$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
if(-not $env:MESHMIND_AGENT_CONFIG){throw 'Set MESHMIND_AGENT_CONFIG to this laptop’s enrolled agent configuration'}
Push-Location (Join-Path $root 'apps/agent')
try { node --experimental-strip-types src/cli.ts start } finally { Pop-Location }
