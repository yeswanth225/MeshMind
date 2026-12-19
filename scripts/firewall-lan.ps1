param(
    [Parameter(Mandatory=$true)][ValidateSet('Install','Remove')][string]$Action,
    [ValidateRange(1024,65535)][int]$CoordinatorPort=$(if($env:MESHMIND_API_PORT){[int]$env:MESHMIND_API_PORT}else{8000}),
    [ValidateRange(1024,65535)][int]$FrontendPort=$(if($env:MESHMIND_WEB_PORT){[int]$env:MESHMIND_WEB_PORT}else{5173})
)
$ErrorActionPreference='Stop'
$rules=@(
    @{Name='MeshMind Coordinator Private LAN';Port=$CoordinatorPort},
    @{Name='MeshMind Frontend Private LAN';Port=$FrontendPort}
)
if($Action -eq 'Install'){
    if($CoordinatorPort -eq $FrontendPort){throw 'CoordinatorPort and FrontendPort must be different.'}
    foreach($rule in $rules){
        $existing=Get-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue
        if($existing){
            $ports=@($existing|Get-NetFirewallPortFilter|ForEach-Object {$_.LocalPort})
            if($rule.Port.ToString() -in $ports){Write-Output "Rule already exists for TCP $($rule.Port): $($rule.Name)";continue}
            throw "Existing rule '$($rule.Name)' does not match TCP $($rule.Port). Review and remove the old MeshMind rule with .\scripts\firewall-lan.ps1 -Action Remove, then install the current ports."
        }
        New-NetFirewallRule -DisplayName $rule.Name -Direction Inbound -Action Allow -Protocol TCP -LocalPort $rule.Port -Profile Private -RemoteAddress LocalSubnet | Out-Null
        Write-Output "Added $($rule.Name) on Private profile, LocalSubnet only"
    }
}else{
    foreach($rule in $rules){
        Get-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        Write-Output "Removed MeshMind rule: $($rule.Name)"
    }
}
