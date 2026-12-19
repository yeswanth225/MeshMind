# Connect another physical laptop

This is the production invitation, membership and agent workflow. Browser sign-in alone does not enroll a device. No application code or environment file edits are needed for the normal Windows LAN setup.

## Host

1. Connect both laptops to the same trusted private LAN. From the MeshMind repository root, run `./scripts/start-host.ps1 -Lan`. If already running, keep it running; use `./scripts/stop-host.ps1` before deliberately restarting. Startup prints the selected host address and the frontend/API ports. Defaults are 5173 and 8000. With multiple physical adapters, choose the reachable address through `MESHMIND_HOST_IP` as described in the Phase 12 network guide.
2. Open the printed frontend address, sign in, and select the project. Click **Invite Member** on the dashboard or **Connectivity** in the sidebar.
3. Check the coordinator health, selected host IP, coordinator URL/port and frontend address. Click **Generate Invitation**, then **Copy Invitation Link**. Send the newly generated link privately to the member. The link is a one-use bearer invitation; do not commit it or post it publicly. History shows active, used, expired and revoked invitations. Revoke unused links there.
4. The member list distinguishes joined accounts from enrolled and online devices. Devices/Live Monitoring and the office update from authenticated agent events and ten-second fallback polling. A browser window never becomes a worker by itself.

If Laptop 2 cannot load either URL, check Wi-Fi client isolation/VPN routing and Windows Firewall. `scripts/firewall-lan.ps1` documents explicit administrator rules restricted to the Private profile and LocalSubnet. Startup does not change firewall rules. Do not enable public-internet forwarding.

## Member: join, enroll, start

### If the host shares its internet through Windows Mobile Hotspot

Connect member laptops to that hotspot. Use the **hotspot adapter's IPv4 address**, not the host's upstream Ethernet address. Windows commonly uses `192.168.137.1`; check the host's actual adapter address rather than assuming it. For the verified host configuration, start with:

```powershell
.\scripts\stop-host.ps1
.\scripts\start-host.ps1 -Lan -HostIp '192.168.137.1'
```

`-HostIp` accepts an explicitly selected private IPv4 assigned to an active adapter, including Wi-Fi Direct/Mobile Hotspot. It advertises direct HTTP API/frontend URLs on that address and the configured ports, replacing any previous advertised-URL environment overrides for this launch. Automatic address selection still excludes virtual adapters. Project data and accounts are preserved.

Open the newly printed frontend URL on both laptops and generate a new invitation there. Existing open pages may retain earlier API settings until refreshed. LAN startup permits the configured frontend origin and exact HTTP origins of this host's active physical private IPv4 addresses on the frontend port, so an existing Ethernet-origin host tab can also authenticate after a hotspot switch. It does not permit arbitrary private-network addresses or wildcard origins. On the member laptop, the hotspot's default gateway should identify the host. A hotspot is a LAN even if only the host has an Ethernet internet connection.

Startup does not change Windows Firewall or change a Public network to Private. If the frontend or health URL still cannot be reached from a hotspot client, check the firewall specifically for the hotspot interface and the two service ports; avoid disabling the firewall or exposing the upstream network. Device enrollment and physical workload acceptance remain separate from a successful browser connection.

If startup reports a port already in use, run `scripts/stop-host.ps1` before starting again. Startup refuses occupied ports before replacing service state or logs. Shutdown can recover stale process IDs by identifying wrappers whose command lines reference this repository's exact coordinator/frontend scripts; it does not kill an unrelated app simply because it owns a port.

### Join the project and run the agent

1. Open the host invitation in a browser on the second laptop. **Join MeshMind** displays the project, inviter's display label, coordinator and expiry. Register with your own email/password, or sign in to an existing account. Then click **Join Project** explicitly. Expired, revoked or used links require a fresh invitation.
2. Joining opens **My Device**. Read **Connect this laptop**. Install Git and Node.js **24+**. Get the official MeshMind source once, or open the existing repository root. This installs client tooling; the project's source repository is not needed to run PNG workloads. No signed standalone installer is currently published.

   ```powershell
   git clone https://github.com/yeswanth225/MeshMind.git
   Set-Location MeshMind
   ```

   If the MeshMind source already exists, update it using normal Git procedures while preserving your changes; do not clone over it or reset it.

3. Enter a unique **Device name**. For the current development HTTP server, explicitly acknowledge use of a trusted private LAN. HTTP/WS is unencrypted; HTTPS/WSS requires separately configured trusted TLS infrastructure. Copy the **Enroll device command** generated by the page. It contains the actual host address, project ID and device name, never a browser token or setup code. It resembles this template (use the UI's actual values):

   ```powershell
   .\scripts\setup-agent.ps1 -CoordinatorUrl 'http://HOST_LAN_IP:8000' -ProjectId 'PROJECT_UUID' -DeviceName 'Member-Laptop' -AllowInsecureLan
   ```

4. Click **Create one-time agent setup code**, run the enrollment command, and paste the code into the script's hidden prompt. Codes expire after 15 minutes; generating a new code invalidates your previous unused code. Setup performs a connection preflight, installs existing agent dependencies, and stores the credential under `%USERPROFILE%\.meshmind\agent.json` with a user-only directory ACL. If enrollment fails after configuration, retry with a fresh code and the same arguments. An already enrolled configuration is preserved and rejected by setup; start it instead.
5. Copy and run **Start agent command** from the page, normally:

   ```powershell
   .\scripts\start-agent.ps1 -AllowInsecureLan
   ```

6. Keep PowerShell open. Confirm **My Device** shows ENROLLED, CONNECTED and AVAILABLE (or BUSY when work is running), a recent contact time, supported handler and reported capacity. The host sees the same device in Connectivity, Devices and the virtual office. Enrollment initially reports OFFLINE until a real authenticated agent connects.

## Execute and verify real work

On the host, open **Task Distribution**, select the connected member's device, create an `image.resize.v1` workload, upload real PNG files and start it. The agent downloads inputs into its local managed state, runs the registered resize handler, uploads outputs and reports progress. Completion requires coordinator validation of the returned PNGs/checksums. Download the aggregate result and inspect its files. Members see their assigned batches under **Assigned Workloads**. This is bounded PNG processing, not arbitrary remote command execution.

Stop the member agent with Ctrl+C (or `scripts/stop-agent.ps1`). Confirm the host reports it offline. Restart using the same start command and credential; do not re-enroll after an ordinary disconnect. Confirm the device ID is unchanged and no duplicate device appeared. Unclean network loss is detected by stream timeout/stale-contact checks; the UI may take up to the server's 75-second socket timeout plus a ten-second poll to reflect an unreachable device. A graceful close is normally immediate through the stream.

Troubleshoot from the member root:

```powershell
.\scripts\check-connection.ps1 -CoordinatorUrl 'http://HOST_LAN_IP:8000' -SkipFrontend
```

Use the actual host address. `localhost` on Laptop 2 means Laptop 2 and is rejected by remote setup. For revoked or expired credentials, stop the agent and follow a deliberate re-enrollment using a separate backed-up credential path under your `.meshmind` folder. Do not share credential files across laptops.

## Contracts and permissions

FastAPI `/openapi.json` remains authoritative. No duplicate connection/enrollment endpoints or schema migrations were added. Existing invitation preview `GET /api/v1/invitations/{code}` now also returns `host_name` (inviter email prefix; not the complete email) and `coordinator_url`. Existing host-only connectivity output is now explicitly described by `ConnectivityOut` in OpenAPI. Existing routes handle invitation creation/revocation/joining, one-time setup-code creation/redemption, device authentication, project streams and workload execution.

Host-only APIs enforce invitation/member management, full device visibility and workload creation. Members can enroll only their own identity, see their own devices/assignments/artifacts and run authorized registered operations. Copy controls support the secure-context clipboard and a user-initiated legacy copy fallback on LAN HTTP; manual selection remains available if the browser blocks clipboard access.

See [verification results](multi-device-connection-verification.md) for the difference between same-host integration and physical acceptance.
