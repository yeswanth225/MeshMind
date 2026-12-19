# Connect a second Windows laptop

This guide joins a member laptop to the running MeshMind host and starts its real image worker. You do not need to clone the member's software project repository. You do need the MeshMind client source because this prototype runs the existing Node.js agent from the repository; it does not include a standalone installer.

## What you need

- Both laptops on the same private network, with client isolation disabled by the network owner.
- On the host: MeshMind running with `scripts/start-host.ps1 -Lan`; host address and URLs printed in that window.
- On the member laptop: Windows PowerShell, Git for Windows, and Node.js 22 or later with npm.
- A member invitation link from the host's **Devices** page.

## Join the project in the browser

1. On the host MeshMind page, sign in as the project host and open **Devices**.
2. Choose **Generate Invitation Link**, then copy and send the link to the member.
3. On the second laptop, open the link. Register a MeshMind account or sign in, then finish joining the project.
4. On the member browser, open **Devices**. Confirm the member appears under Project members. Browser membership alone is not an online agent.
5. Choose **Create one-time agent setup code** on that page and copy the code. It expires after 15 minutes and a code can be redeemed once.

If the browser cannot load the invite page, use the frontend address printed by the host, not `localhost`. If the link starts with `localhost`, close the old host session and restart the host with the correct LAN address/public URL before generating a new invitation.

## Install and enroll the local agent

Open PowerShell on the second laptop. Install Git for Windows and Node.js 22+ first if needed. Then clone the MeshMind client repository and run setup:

```powershell
git clone https://github.com/yeswanth225/MeshMind.git C:\MeshMind
Set-Location C:\MeshMind
.\scripts\setup-agent.ps1 `
  -CoordinatorUrl 'http://192.168.10.118:8000' `
  -ProjectId 'PASTE-THE-PROJECT-UUID-HERE' `
  -DeviceName 'Maya-Laptop' `
  -AllowInsecureLan
```

Replace the coordinator address with the host's printed API URL, the project ID shown on the Devices page, and a name for this computer. `-AllowInsecureLan` is an explicit opt-in because the development HTTP connection does not encrypt credentials. Use it only on an isolated, trusted private network. If the host is configured with verified HTTPS/WSS, omit this switch and use its HTTPS URL.

The script checks coordinator health, installs the repository's existing agent dependencies, creates a config without overwriting an existing one, and securely prompts for the one-time setup code. It redeems the code without asking for or storing the member's browser login token. It stores the resulting device credential in the user's MeshMind directory, which inherits the current Windows profile permissions. A successful setup means device enrollment succeeded; the device is not reported connected until the agent process authenticates over WebSocket.

## Start, verify and stop the worker

Start the agent in a PowerShell window and leave it open while the computer should work:

```powershell
Set-Location C:\MeshMind
.\scripts\start-agent.ps1 -AllowInsecureLan
```

In another PowerShell window, check the route to the coordinator and frontend:

```powershell
Set-Location C:\MeshMind
.\scripts\check-connection.ps1 `
  -CoordinatorUrl 'http://192.168.10.118:8000' `
  -FrontendUrl 'http://192.168.10.118:5173'
```

Check the agent's locally reported socket status:

```powershell
Set-Location C:\MeshMind\apps\agent
node src/cli.ts status
```

On the host, open **Devices**. The member should show as joined, the named device should show as enrolled, and its connection becomes `CONNECTED` only after the live agent connection. Its worker state becomes `AVAILABLE` after the capacity report arrives. During assignment it reports `BUSY`; after the socket or fresh capacity report disappears, it reports disconnected or capacity unknown.

Stop gracefully from a second PowerShell window:

```powershell
Set-Location C:\MeshMind
.\scripts\stop-agent.ps1
```

Or press Ctrl+C in the agent window. Restarting the agent reuses the same device record. It reconnects with bounded backoff after temporary network loss.

## Send a real image workload

On the host, open **Task Distribution → Distributed image processing**, select real PNG inputs, and choose **Upload and distribute**. The worker downloads each assigned input, resizes it locally, saves the result locally, then uploads it with a SHA-256 checksum. The coordinator verifies the output checksum and dimensions before completion. A result ZIP is available only after all batches have passed verification. The browser-only Network Lab is a separate demo and does not count as image-worker execution.

## Troubleshooting

- **The browser invite page does not open:** confirm both laptops use the same reachable Wi-Fi/Ethernet network, use the host's LAN frontend URL, and run the check command above. If TCP fails, check the host IP, Private network profile, access-point client isolation, and the explicit LocalSubnet firewall rules. Do not disable the firewall.
- **Health works on the host but fails on the member laptop:** the coordinator may be bound correctly but blocked by the host firewall or Wi-Fi isolation. Run `scripts/firewall-lan.ps1 -Action Install` only after reviewing its Private/LocalSubnet scope.
- **Agent setup rejects localhost:** use the host's printed coordinator IP. `localhost` on the member points back to the member laptop.
- **HTTP setup refuses the URL:** either configure HTTPS/WSS or consciously add `-AllowInsecureLan` on a trusted isolated LAN. This flag does not add encryption.
- **The setup code is rejected:** return to the member's Devices page and create a new code. Codes expire after 15 minutes, are single-use, and new codes revoke previous unused ones.
- **Device is enrolled but offline:** run `check-connection.ps1`, keep the agent process open, and inspect its terminal for connection errors. Enrollment does not mean the agent is installed, running, or connected.
- **Device is connected but worker is unavailable:** wait for the capacity report; check that the agent has memory headroom and supports `image.resize.v1`; check if it is already busy.
- **Setup reports an existing agent config:** setup intentionally refuses to overwrite credentials. Start the configured agent, or back up and deliberately remove its local config before re-enrollment.
- **Coordinator restarts during work:** agents reconnect. Unfinished leases expire and are retried within the existing attempt limit. A completed workload remains persisted in the host database.

## Physical acceptance note

The automated tests run separate agent processes on one host. They do not prove that another laptop can reach this host or that Wi-Fi loss was tested physically. Record physical acceptance only after repeating the steps on an actual second laptop.
