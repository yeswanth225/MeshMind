# Phase 12 network setup

## Host startup

On the Windows laptop that will host MeshMind, open PowerShell in the repository and run:

```powershell
Set-Location E:\meshmind
.\scripts\start-host.ps1 -Lan
```

The script detects an active private IPv4 on Ethernet/Wi-Fi, starts the coordinator and web app, checks both services, and prints the URLs other laptops should use. It does not change Windows Firewall. If multiple private adapters are active, it stops and lists the candidates; choose the address reachable from the member network:

```powershell
$env:MESHMIND_HOST_IP = '192.168.10.118'
.\scripts\start-host.ps1 -Lan
```

The address above is an example. Use the host address printed on your own machine. The current verified host session for this workspace printed `192.168.10.118`.

Default ports are coordinator TCP 8000 and frontend TCP 5173. Set ports before startup to choose alternatives:

```powershell
$env:MESHMIND_API_PORT = '8000'
$env:MESHMIND_WEB_PORT = '5173'
.\scripts\start-host.ps1 -Lan
```

Optional `MESHMIND_API_URL` and `MESHMIND_PUBLIC_APP_URL` override the advertised HTTP(S) base URLs. They must be reachable from the member network and contain no path or credentials. The LAN scripts bind the coordinator and Vite to all interfaces while advertising the selected address; the browser API and invitation URL use those advertised values. REST and WebSocket agent traffic use the coordinator URL.

## Connectivity check

On the host, the diagnostic reads the service URLs and ports from `.runtime/services.json`:

```powershell
.\scripts\check-connection.ps1
```

From a member laptop, pass the host URLs explicitly:

```powershell
.\scripts\check-connection.ps1 `
  -CoordinatorUrl 'http://192.168.10.118:8000' `
  -FrontendUrl 'http://192.168.10.118:5173'
```

It reports private addresses on the current laptop; tests TCP reachability, `/api/health`, frontend HTTP, and whether the coordinator allows the frontend origin through CORS. It bypasses configured HTTP proxies for these local-network checks. A successful check from the host proves only host-side readiness; run it on the second laptop to verify the actual route between computers.

## Windows Firewall

Keep Windows Defender Firewall enabled. For a trusted LAN where Windows labels the network profile **Private**, an administrator may explicitly add inbound TCP rules limited to `LocalSubnet`:

```powershell
.\scripts\firewall-lan.ps1 -Action Install
```

For custom ports:

```powershell
.\scripts\firewall-lan.ps1 -Action Install -CoordinatorPort 8000 -FrontendPort 5173
```

Remove the two MeshMind rules explicitly with `-Action Remove`. If the port configuration changes after creating the rules, remove and reinstall them. These commands do not disable the firewall or allow Public-profile traffic. Do not configure router port forwarding or expose these development ports to the public internet.

## Security and network limits

- Agent credentials are issued after redeeming a 15-minute one-time setup code. The code can be used once; creating a new code revokes the member's prior unused codes.
- Agent device credentials are stored under `%USERPROFILE%\.meshmind\agent.json` and inherit the current Windows profile permissions. Do not copy that file to another computer or put it in Git. The coordinator JWT secret remains in the ignored local `.runtime/` directory and must not be shared.
- The current development server uses HTTP and WS. Credentials and workload content do not receive transport encryption on the LAN. For this prototype, only use an isolated, trusted private network. For ordinary/untrusted networks, configure HTTPS/WSS at a trusted reverse proxy and set the matching base URLs; TLS is not included or claimed by these scripts.
- Workers initiate outbound connections to the host. No inbound worker ports are needed.
- The coordinator's WebSocket hub is single-process. Do not run multiple Uvicorn workers against this SQLite deployment.

## Startup, health and shutdown

The LAN session currently verified for this workspace is:

- Frontend: `http://192.168.10.118:5173`
- Coordinator health: `http://192.168.10.118:8000/api/health`
- OpenAPI document: `http://192.168.10.118:8000/openapi.json`

Check service logs under `.runtime/` if startup or health checks fail. Stop the host services with:

```powershell
.\scripts\stop-host.ps1
```
