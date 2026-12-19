# Network Lab presentation guide

## What it demonstrates

MeshMind uses a central FastAPI coordinator and SQLite database on the host. Independent Node.js agents on worker laptops register over HTTP REST and maintain authenticated WebSocket connections. The host sends a test message or an image batch to a connected worker; that worker uses its own files and returns a reply. Network Lab reads the real coordinator records. This is a centralized star topology, client–server communication over TCP/IP, with REST for ordinary requests and WebSockets for live commands and events.

## Required software and files

Install Python 3.11+, Node.js 20+, npm, and Git on the host. Workers need Node.js 20+, npm, Git, the `apps/agent` code and installed dependencies. Install host dependencies with `npm install` and `python -m pip install -r apps/coordinator/requirements.txt` from `E:\meshmind`. The ten valid PNG fixtures are in `demo-dataset/images`. Copy them into a `demo-images` folder at the root of **each registered disposable worker Git workspace**. File names must remain `image-01.png` through `image-10.png`. Agents inspect PNG signature, dimensions and file size locally; no image bytes are sent to the coordinator.

## Host laptop

For a single-computer rehearsal, run `./scripts/start-host.ps1`, then open `http://127.0.0.1:5173`. For real LAN use, identify the host's private Wi-Fi IPv4 address with `Get-NetIPAddress -AddressFamily IPv4`, choose the Wi-Fi adapter address, and run:

```powershell
$env:MESHMIND_HOST_IP='<host-private-wifi-ip>'
./scripts/start-host.ps1 -Lan
```

Open `http://<host-private-wifi-ip>:5173` on the host and worker laptops. The coordinator is `http://<host-private-wifi-ip>:8000`. The host startup applies migrations, sets CORS for the frontend origin, binds both services to `0.0.0.0`, and configures the frontend API URL. WebSocket URLs use the same coordinator address. Allow inbound TCP **8000** and **5173** on the Windows **Private** firewall profile for trusted local laptops only. Keep router port forwarding off. Do not disable Windows Firewall globally or expose this development host publicly.

Register a host account, create a project with an HTTPS repository URL, and invite worker user accounts. Open the project, then select **Network Lab**. Its host address list may include virtual adapters; use the Wi-Fi address chosen above for worker configuration.

## Each worker laptop

Install the agent dependencies with `npm install` from the MeshMind checkout. Log in to the project as that worker's user and obtain a short-lived user access token through the normal login API or existing enrollment flow. Keep tokens out of shell history and shared documentation. Set a unique config path per laptop and the host's LAN URL:

```powershell
$env:MESHMIND_AGENT_CONFIG="$env:USERPROFILE\.meshmind\worker-agent.json"
$env:MESHMIND_ALLOW_INSECURE_LAN='1' # trusted classroom LAN using HTTP
node --experimental-strip-types apps/agent/src/cli.ts configure 'http://<host-private-wifi-ip>:8000' '<project-id>' 'Worker Laptop 1'
$env:MESHMIND_USER_TOKEN='<short-lived-user-access-token>'
node --experimental-strip-types apps/agent/src/cli.ts enroll
node --experimental-strip-types apps/agent/src/cli.ts add-workspace 'C:\path\to\disposable\git-workspace'
./scripts/start-agent.ps1
```

Use a different device name and config file on each worker. The workspace must be a Git repository whose `origin` matches the approved project repository URL. Copy `demo-dataset/images` to `<workspace>\demo-images` on each worker. For a classroom HTTP LAN, `MESHMIND_ALLOW_INSECURE_LAN=1` is an explicit local opt-in; use HTTPS for any less trusted network. The device credential stays in the local agent config and is never shown in Network Lab.

## Presentation steps

1. Open Network Lab and show the central host and two CONNECTED workers. Empty slots remain AVAILABLE. The host LAN address and port are shown.
2. Select a connected worker, then click **Send Test Message**. Wait for ACKNOWLEDGED, response text, and round-trip latency. This is a WebSocket exchange with a persisted coordinator record.
3. Click **Create and distribute image job**. The coordinator assigns portions of ten PNGs to connected workers with ready workspaces. Observe BUSY state, progress counts, and COMPLETED results with actual dimensions and byte sizes.
4. Stop one worker with `node --experimental-strip-types apps/agent/src/cli.ts stop` on that worker. Its device changes to OFFLINE. If a batch was unfinished, it becomes INTERRUPTED; other batches can still complete.
5. Restart with `./scripts/start-agent.ps1`. The agent reconnects automatically, and the device returns to CONNECTED. Send another message or job.
6. **Clear visible log** hides currently visible activity on that browser only. It does not delete stored project history.

To rehearse without physical laptops, run `node verification/network-prototype-runtime.mjs` against a running host. It creates two independent agent processes and disposable Git workspaces under ignored `.runtime/`, verifies message and image results, disconnects and reconnects a worker, then stops its test agents. Its test account is saved in the generated `.runtime/network-lab-*/login.json`; remove it after the presentation. This is same-host process testing, not proof of Wi-Fi connectivity.

## Troubleshooting

- Check host health at `http://<host-private-wifi-ip>:8000/api/health`. If unavailable, inspect `.runtime/coordinator.stderr.log`, host IP, Private firewall rules, and Wi-Fi isolation settings.
- If the frontend loads but shows API errors, verify `MESHMIND_HOST_IP` was set before `start-host.ps1 -Lan`, and browse using that same IP.
- If an agent cannot connect, verify `serverUrl` uses the host IP, not `localhost`; check membership, enrollment, `MESHMIND_ALLOW_INSECURE_LAN`, and agent logs. The agent retries with backoff after connection loss.
- If a worker is connected but ineligible for jobs, verify its Git workspace is registered and READY, its repository `origin` matches the project, and all ten PNGs exist under `demo-images`.
- Jobs never move to COMPLETED when a worker disconnects mid-batch. Restarting the worker does not falsely complete the interrupted job; create a new job.
- Stop the host services with `./scripts/stop-host.ps1`. Stop independently launched worker agents on their own laptops with the agent `stop` command.
