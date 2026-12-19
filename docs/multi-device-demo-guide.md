# Multi-device LAN demonstration guide

## Prerequisites

Host: Windows PowerShell 7, Python 3.11+, Node.js 24+, npm, Git; install root npm dependencies and coordinator requirements as in `README.md`. Members: Node.js 24+, npm, Git, a copy of the `apps/agent` package and its npm dependencies, and separate Git workspaces whose `origin` exactly matches the MeshMind project's approved HTTPS repository URL. Members do not clone the MeshMind application to use the browser; a local agent installation is needed for real file and Git activity. Each member needs their own MeshMind account and project membership.

Keep Windows Firewall enabled. On the host, use a Private network profile. In an administrator PowerShell, allow inbound TCP 5173 (frontend) and TCP 8000 (coordinator), Private profile, `LocalSubnet` remote addresses only. Example rules:

```powershell
New-NetFirewallRule -DisplayName 'MeshMind Web Private LAN' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5173 -Profile Private -RemoteAddress LocalSubnet
New-NetFirewallRule -DisplayName 'MeshMind API Private LAN' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 -Profile Private -RemoteAddress LocalSubnet
```

Do not add Public-profile rules or router port forwarding. These rules were documented, not installed by Phase 9. Review the profile and network policy with the host operator first. Plain HTTP is suitable only for an explicitly trusted isolated demo network because bearer tokens travel without TLS. Prefer HTTPS for normal use.

## Host laptop

From `E:\meshmind` (or its actual installation directory):

```powershell
npm install
python -m pip install -r apps/coordinator/requirements.txt
./scripts/start-host.ps1 -Lan
```

The script detects one physical private IPv4 address. If there are several, inspect the address reachable by members and set `$env:MESHMIND_HOST_IP='YOUR_PRIVATE_IPV4'` before starting. The detected address during the 2026-12-19 same-host run was `192.168.10.118`; this is evidence for that run, not a fixed configuration. Default URLs are `http://HOST_IP:5173`, `http://HOST_IP:8000/api/health`, and `http://HOST_IP:8000/openapi.json`. Ports are 5173 and 8000; `MESHMIND_API_PORT` changes the API port if firewall and agent URLs are updated too. The script applies Alembic migrations and checks both services before printing success. `./scripts/stop-host.ps1` requests safe shutdown. The scripts leave the development database and secret under ignored `.runtime/` on the host.

Open the frontend, register or log in as host, create a test project, and invite member accounts through the existing project flow. Keep the repository URL identical to each member's local Git `origin`.

## Member laptop setup

From the member's copy of `apps/agent` with dependencies installed, use a distinct `MESHMIND_AGENT_CONFIG` path for each member. The example assumes a deliberately trusted private test LAN using HTTP. For HTTPS, omit the insecure-LAN opt-in.

```powershell
$env:MESHMIND_AGENT_CONFIG='C:\Users\MEMBER\.meshmind\agent.json'
$env:MESHMIND_ALLOW_INSECURE_LAN='1'
npm run agent -- configure http://HOST_IP:8000 PROJECT_ID 'Member Laptop 1'
$email=Read-Host 'MeshMind email'
$password=Read-Host 'MeshMind password' -AsSecureString
$body=@{email=$email;password=(ConvertFrom-SecureString $password -AsPlainText)} | ConvertTo-Json
$env:MESHMIND_USER_TOKEN=(Invoke-RestMethod -Method Post -Uri 'http://HOST_IP:8000/api/v1/auth/login' -ContentType 'application/json' -Body $body).access_token
Remove-Variable password,body
npm run agent -- enroll
Remove-Item Env:MESHMIND_USER_TOKEN
npm run agent -- add-workspace C:\path\to\this-member-repo
npm run agent -- start
```

Run the second member with another account, config path, device name, and workspace. `npm run agent -- status` reads local status; `npm run agent -- stop` requests graceful shutdown. On the host, open Devices and Project Workspace → Live Activity. `CONNECTED` requires the agent's real authenticated socket and recent heartbeat; a registered device without a running agent is `OFFLINE`. If the credential expires, log in as that device owner and re-enroll. The member's local path is never sent to the coordinator; the UI shows workspace ID, approved repository URL, branch, and status.

## Demonstration and checks

1. From each member laptop, browse to `http://HOST_IP:5173` and request `http://HOST_IP:8000/api/health`. Confirm both load. Log in with separate accounts.
2. Start each agent and confirm Devices shows two connected owners, operating systems, agent versions, last seen times, and registered workspaces. Live Activity should show real `workspace.status` and heartbeat events.
3. Host creates two tasks and assigns each to a different member and device. Each agent's `GET /api/v1/agents/tasks` or local task display should match its assignment.
4. In each registered disposable Git workspace, use different branches and edit the same safe test file. Watch Live Activity, Git reports, and Conflicts. A current dirty overlap can be analyzed with the existing Conflicts control. Do not touch important repositories.
5. Stop one agent. Confirm its device changes to OFFLINE and any unfinished demo batch is interrupted. Restart it and confirm reconnect and fresh status. Refresh the frontend and confirm the selected project and records remain.
6. Use the existing Phase 8 review workflow in `docs/live-application-demo-guide.md` on a disposable repository. The host must authorize integration explicitly; the agent performs only approved local fast-forward integration. Verify Git SHA and integration history. Never auto-merge or discard changes.

## Troubleshooting and shutdown

- If host startup fails, check `.runtime/coordinator.stderr.log`, `.runtime/web.stderr.log`, existing port listeners, and `MESHMIND_HOST_IP`. The script now reports a failure if either service is unavailable.
- If another laptop cannot connect, confirm both are on the same private network, check Windows Firewall's Private rules and `LocalSubnet`, and verify the host did not change IP. Restart host services after changing IP.
- If the browser loads but API or WebSocket fails, check the displayed coordinator URL in Settings, host port 8000, `CORS_ORIGINS`, and whether member browsers use the host IP rather than `localhost`.
- If an agent says `Unavailable`, verify membership and re-enroll after expiry/revocation. If it says `Reconnecting`, check reachability and the coordinator logs. Never paste tokens into logs or support messages.
- Stop each member agent with `npm run agent -- stop`, then run `./scripts/stop-host.ps1` on the host. Verify ports are no longer listening. The application has been left running after the same-host Phase 9 check.
