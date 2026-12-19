param([Parameter(Mandatory=$true)][ValidateSet('Install','Remove')][string]$Action)
$ErrorActionPreference='Stop'
$rules=@(
    @{Name='MeshMind Coordinator Private LAN';Port=8000},
    @{Name='MeshMind Frontend Private LAN';Port=5173}
)
if($Action -eq 'Install'){
    foreach($rule in $rules){
        if(Get-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue){Write-Output "Rule already exists: $($rule.Name)";continue}
        New-NetFirewallRule -DisplayName $rule.Name -Direction Inbound -Action Allow -Protocol TCP -LocalPort $rule.Port -Profile Private -RemoteAddress LocalSubnet | Out-Null
        Write-Output "Added $($rule.Name) on Private profile, LocalSubnet only"
    }
}else{
    foreach($rule in $rules){
        Get-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        Write-Output "Removed MeshMind rule: $($rule.Name)"
    }
}
