# Phase 10 host and member demo

## Host

Prerequisites: Windows 11, Python 3.11+, Node.js 24+, npm and Git. In the existing MeshMind checkout:

```powershell
npm install
python -m pip install -r apps/coordinator/requirements.txt
./scripts/start-host.ps1 -Lan
```

Open `http://HOST_IP:5173`, log in, select/create a project, then Devices → **Generate Invitation Link** and **Copy Link**. The link expires after the invitation's configured period and is single-use by default. The host sees invitation status and can revoke it. Device presence is from an authenticated live agent socket and recent heartbeats, not the invitation or browser page.

## Member

Open the link on the member computer. Register a MeshMind account or log in; joining adds that account to the project. Installing and running a local agent remains a deliberate local step: a web page cannot start a background process or access an arbitrary local workspace.

Install only the agent package, not the coordinator/frontend. The project currently keeps agent source in `apps/agent` and does not publish an installer/package. Transfer the `apps/agent` folder using your organization's trusted software distribution, then, in that folder, run `npm install`. Set your own agent config path and use the host's URL and project ID shown in the link/project UI:

```powershell
$env:MESHMIND_AGENT_CONFIG="$env:USERPROFILE\.meshmind\agent.json"
npm run agent -- configure http://HOST_IP:8000 PROJECT_ID "Member Laptop"
$email=Read-Host 'MeshMind account email'
$secure=Read-Host 'MeshMind password' -AsSecureString
$password=[System.Net.NetworkCredential]::new('', $secure).Password
$body=@{email=$email;password=$password}|ConvertTo-Json
$env:MESHMIND_USER_TOKEN=(Invoke-RestMethod -Method Post -Uri 'http://HOST_IP:8000/api/v1/auth/login' -ContentType 'application/json' -Body $body).access_token
$password=$null;$body=$null;Remove-Variable secure
npm run agent -- enroll
Remove-Item Env:MESHMIND_USER_TOKEN
npm run agent -- add-workspace C:\path\to\approved\git\workspace
npm run agent -- start
```

The coordinator stores only a device credential hash. The agent configuration stores the device bearer credential locally; protect the member account profile and revoke the device from the coordinator if lost. Workspace validation requires its Git remote to match the project repository. Use a separate agent configuration per computer. Check status with `npm run agent -- status`; stop with `npm run agent -- stop`. The host Devices and Live Activity pages show member, operating system, agent version, workspace, branch, heartbeat, task, and actual connection state.

## Demonstrate work

Host assigns a task to the member and their device from Development Tasks. The agent receives task update notifications and polls persisted assignments as a recovery path. Make a real change inside the registered workspace; the agent reports the relative file path and Git metadata. Submit through the established review workflow. Disconnect by stopping the agent or taking its laptop offline; the coordinator marks it offline when the WebSocket closes or times out. Restart it to reconnect. Never use important repositories for a demo. See [network setup](phase10-network-setup-guide.md) for firewall and troubleshooting.

## Shutdown

Stop each member with `npm run agent -- stop`; on the host run `./scripts/stop-host.ps1`. No agent credentials are printed in logs or included in the invitation URL. The invite URL contains only the one-use project membership invitation.
