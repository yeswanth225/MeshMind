param(
    [string]$CoordinatorUrl,
    [string]$ProjectId,
    [string]$DeviceName,
    [switch]$AllowInsecureLan
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$defaultConfig=Join-Path $env:USERPROFILE '.meshmind/agent.json'
$configPath=if($env:MESHMIND_AGENT_CONFIG){[IO.Path]::GetFullPath($env:MESHMIND_AGENT_CONFIG)}else{$defaultConfig}
$secureRoot=[IO.Path]::GetFullPath((Split-Path $defaultConfig -Parent)).TrimEnd('\')+'\'
if(-not $configPath.StartsWith($secureRoot,[StringComparison]::OrdinalIgnoreCase)){throw "Agent credentials must be stored under $secureRoot. Clear MESHMIND_AGENT_CONFIG or set it to a file under that directory."}
$existing=$null
if(Test-Path -LiteralPath $configPath){
    $existing=Get-Content -LiteralPath $configPath -Raw|ConvertFrom-Json
    if($existing.deviceToken){throw "This device is already enrolled at $configPath. Use scripts/start-agent.ps1. Existing credentials and workspaces were preserved."}
}

$node=Get-Command node -ErrorAction SilentlyContinue
$npm=Get-Command npm -ErrorAction SilentlyContinue
if(-not $node -or -not $npm){throw 'Install Node.js 24 or later (includes npm), reopen PowerShell, and rerun this setup.'}
$nodeVersion=(node --version).Trim().TrimStart('v').Split('.')[0]
if([int]$nodeVersion -lt 24){throw "Node.js 24 or later is required; found node $(node --version)."}
if(-not $CoordinatorUrl){$CoordinatorUrl=Read-Host 'Coordinator URL from the host (example: http://192.168.1.20:8000)'}
if(-not $ProjectId){$ProjectId=Read-Host 'Project ID shown in the MeshMind Devices page'}
if(-not $DeviceName){$DeviceName=Read-Host 'Name for this laptop (example: Maya-Laptop)'}
if(-not $CoordinatorUrl -or -not $ProjectId -or -not $DeviceName){throw 'Coordinator URL, Project ID, and device name are required.'}
$parsed=[guid]::Empty
if(-not [guid]::TryParse($ProjectId,[ref]$parsed)){throw 'Project ID must be the UUID shown on the host project page.'}
$uri=$null
if(-not [Uri]::TryCreate($CoordinatorUrl,[UriKind]::Absolute,[ref]$uri) -or $uri.Scheme -notin @('http','https') -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or $uri.AbsolutePath -ne '/') {throw 'Use the full host coordinator URL, e.g. http://192.168.1.20:8000. Do not use localhost on this laptop.'}
if($uri.Host -in @('localhost','127.0.0.1','::1')){throw 'That URL points back to this laptop. Use the host laptop IPv4 address shown by start-host.ps1 -Lan.'}
if($uri.Scheme -eq 'http' -and -not $AllowInsecureLan){throw 'HTTP does not encrypt credentials. Use HTTPS, or for a trusted isolated LAN rerun with -AllowInsecureLan to explicitly opt in.'}
if($existing -and ($existing.serverUrl.TrimEnd('/') -ne $CoordinatorUrl.TrimEnd('/') -or $existing.projectId -ne $ProjectId -or $existing.deviceName -ne $DeviceName)){throw 'An unfinished setup exists for another coordinator, project or device name. Rerun with its original values or choose a separate MESHMIND_AGENT_CONFIG under your .meshmind folder.'}
$hadInsecureSetting=Test-Path Env:MESHMIND_ALLOW_INSECURE_LAN
$previousInsecureSetting=$env:MESHMIND_ALLOW_INSECURE_LAN
if($AllowInsecureLan){$env:MESHMIND_ALLOW_INSECURE_LAN='1'}
try{
$env:MESHMIND_AGENT_CONFIG=$configPath
$configDir=Split-Path $configPath -Parent
New-Item -ItemType Directory -Path $configDir -Force | Out-Null
# Protect credentials before the CLI writes them. Node mode bits do not set a Windows DACL.
$account=[Security.Principal.WindowsIdentity]::GetCurrent().User
$acl=[Security.AccessControl.DirectorySecurity]::new()
$acl.SetOwner($account)
$acl.SetAccessRuleProtection($true,$false)
$inherit=[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'
$rule=[Security.AccessControl.FileSystemAccessRule]::new($account,'FullControl',$inherit,'None','Allow')
$acl.AddAccessRule($rule)
Set-Acl -LiteralPath $configDir -AclObject $acl
if($existing){
    $fileAcl=[Security.AccessControl.FileSecurity]::new()
    $fileAcl.SetOwner($account);$fileAcl.SetAccessRuleProtection($true,$false)
    $fileAcl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($account,'FullControl','Allow'))
    Set-Acl -LiteralPath $configPath -AclObject $fileAcl
}

$checkScript=Join-Path $PSScriptRoot 'check-connection.ps1'
& $checkScript -CoordinatorUrl $CoordinatorUrl -SkipFrontend
Push-Location $root
try{
    Write-Output 'Installing the existing MeshMind agent dependencies...'
    npm ci --workspace @meshmind/agent
    if($LASTEXITCODE -ne 0){throw 'npm dependency installation failed.'}
}finally{Pop-Location}
Push-Location (Join-Path $root 'apps/agent')
try{
    if(-not $existing){
        node src/cli.ts configure $CoordinatorUrl $ProjectId $DeviceName
        if($LASTEXITCODE -ne 0){throw 'Agent configuration failed.'}
    }
    $secureCode=Read-Host 'Paste the one-time Agent Setup Code from MeshMind Devices (expires in 15 minutes)' -AsSecureString
    $codePtr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureCode)
    try{$env:MESHMIND_AGENT_ENROLLMENT_CODE=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($codePtr)}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($codePtr)}
    try{node src/cli.ts enroll-code;if($LASTEXITCODE -ne 0){throw 'Agent enrollment failed. Create a new one-time setup code if this one was already used.'}}
    finally{Remove-Item Env:MESHMIND_AGENT_ENROLLMENT_CODE -ErrorAction SilentlyContinue}
}finally{Pop-Location}

Write-Output "Agent credentials saved under the current Windows user profile: $configPath"
Write-Output 'Setup complete: authenticated device enrollment succeeded. Start the worker in this PowerShell with .\scripts\start-agent.ps1.'
}finally{
    if($hadInsecureSetting){$env:MESHMIND_ALLOW_INSECURE_LAN=$previousInsecureSetting}
    else{Remove-Item Env:MESHMIND_ALLOW_INSECURE_LAN -ErrorAction SilentlyContinue}
}
