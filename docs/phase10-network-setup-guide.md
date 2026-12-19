# Phase 10 private network setup

MeshMind uses one host coordinator (FastAPI, TCP 8000) and Vite frontend (TCP 5173). Agents on other machines connect outbound to the host coordinator; no inbound member ports or router configuration are needed. The coordinator remains one process because its WebSocket hub is in memory.

## Host address and startup

Open PowerShell in `E:\meshmind` and run `./scripts/start-host.ps1 -Lan`. The script detects an active private physical IPv4 address and validates the optional `$env:MESHMIND_HOST_IP`. If multiple adapters are active, set that variable to the host IPv4 visible to member laptops. The application address is `http://HOST_IP:5173`; coordinator health is `http://HOST_IP:8000/api/health`; OpenAPI is `http://HOST_IP:8000/openapi.json`. Host local URLs continue to work. Restart the host scripts when the IP changes; the next run redetects it and sets API and WebSocket addresses for that build.

To inspect addresses, run `Get-NetIPConfiguration` or `Get-NetIPAddress -AddressFamily IPv4`. Use the active Wi-Fi/Ethernet adapter's private address, not loopback, VPN, Hyper-V, or Wi-Fi Direct adapters.

## Firewall

Keep Windows Defender Firewall enabled and set the trusted home/office LAN to the **Private** profile. In an elevated PowerShell on the host, install narrowly scoped LocalSubnet rules:

```powershell
./scripts/firewall-lan.ps1 -Action Install
```

This permits inbound TCP 5173 and 8000 on the Private profile from the local subnet only. Remove the rules with `./scripts/firewall-lan.ps1 -Action Remove`. The Phase 10 agent is outbound-only. Do not add Public-profile rules, disable the firewall, or configure router port forwarding. The script is explicit and reversible. It has not been run as part of this implementation.

## Verify from member laptop

Open `http://HOST_IP:5173` and `http://HOST_IP:8000/api/health` in a browser. A PowerShell network check is `Test-NetConnection HOST_IP -Port 8000` and `Test-NetConnection HOST_IP -Port 5173`. If the browser loads while API fails, verify the address in Settings and the port 8000 firewall rule. If neither connects, verify same private Wi-Fi, host IP, Windows network profile, subnet isolation/AP client isolation, and the Private firewall rules. Do not substitute `localhost`: that refers to the member laptop.

## Transport security

The development server uses HTTP and WS. Bearer tokens on an untrusted Wi-Fi can be observed. Use an isolated trusted private network for this prototype; for ordinary team use, terminate TLS and WSS at a trusted reverse proxy and set the matching HTTPS origin and API URL. No public exposure is configured.
