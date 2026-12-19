# Phase 6 local agent

The existing `apps/agent` package is the local agent. It extends the Phase 3 Git collector rather than duplicating it in `clients/local-agent`. Node.js 24+ is required for the TypeScript entry point. The agent runs independently on each developer laptop, uses only explicitly registered Git workspace roots, and sends metadata rather than file contents.

## Coordinator setup

From `apps/coordinator`, apply `python -m alembic upgrade head`. Set `JWT_SECRET` to a random value of at least 32 characters. Set `BIND_HOST=0.0.0.0` and `BIND_PORT=8000` to serve the LAN, then run `python run.py` from `apps/coordinator` or `npm run dev:api` from the repository root. Use HTTPS with a reverse proxy for LAN credentials and WebSocket traffic. Configure the proxy to forward WebSocket upgrades to the coordinator. Set `CORS_ORIGINS` to the exact dashboard origin. The host firewall must allow inbound TCP on the configured HTTPS/proxy port (or the coordinator port for an explicitly trusted test network). Do not expose the coordinator directly to an untrusted network.

On Windows, verify the network profile and Windows Defender Firewall inbound rule for the selected TCP port. Test `GET /api/health` from each laptop and ensure the WebSocket upgrade path `/api/v1/projects/{project_id}/stream` is reachable. A browser dashboard also needs `VITE_API_BASE_URL` pointed at the host URL and the exact browser origin in `CORS_ORIGINS`. No address is hardcoded.

## Agent commands

Run from `apps/agent` on each laptop. `MESHMIND_USER_TOKEN` is the logged-in user's one-hour access token. It is needed only for initial enrollment, not stored in the agent configuration. Use a separate token and config for each user/device.

```powershell
npm run agent -- configure https://HOST:PORT PROJECT_ID DEVICE_NAME
$env:MESHMIND_USER_TOKEN = 'USER_ACCESS_TOKEN'
npm run agent -- enroll
Remove-Item Env:MESHMIND_USER_TOKEN
npm run agent -- add-workspace C:\path\to\approved\repo
npm run agent -- start
```

Run `start` in its own terminal. In another terminal, `npm run agent -- status` reads the local connection state; `npm run agent -- stop` requests a graceful stop. To clone the approved repository into a new empty destination, use `npm run agent -- clone C:\path\to\new-repo --confirm`, then register it. Clone reports Git progress and errors and rejects nonempty or symlink destinations. Git commands use a registered workspace ID: `npm run agent -- git WORKSPACE_ID status|branch|branches|changed-files|commits|upstream|divergence|remote`, or `fetch|create-branch|checkout|push ... --confirm`. Checkout refuses a dirty working tree. Nothing resets, cleans, merges, or force pushes. Cloning requires the exact project HTTPS URL.

For a deliberately trusted local test network without HTTPS, set `MESHMIND_ALLOW_INSECURE_LAN=1` on the agent. This sends credentials in cleartext on the LAN and is inappropriate for normal deployment.

Configuration lives in the user's home directory at `.meshmind/agent.json`, or at `MESHMIND_AGENT_CONFIG`. It contains the revocable device token and registered workspace paths. On POSIX it is written with mode 0600. On Windows, verify the user profile and file ACLs; OS keychain storage is not yet implemented. Deactivate a device with `POST /api/v1/devices/{device_id}/deactivate` using its owner or project host user token. Re-enrollment rotates the device credential.

## Event contract and status

The agent authenticates by sending `{ "type":"auth", "token":"..." }` as its first WebSocket frame; the token is never placed in the URL. Metadata events use `{ "type":"event", "event": { "event_id", "event_type", "project_id", "device_id", "user_id", "timestamp", "metadata" } }`. The server acknowledges with `{ "type":"ack", "event_id", "duplicate" }`. Event IDs are UUIDs and unique in the database; replay is acknowledged without rebroadcast. The queue stores up to 1000 events for seven days in a local atomic JSON file and retries them after reconnect. Dropping old metadata due to these bounds does not affect source files. Presence shows connected only after an authenticated agent WebSocket connects and remains recent; disconnection and deactivation show offline.

The agent emits `agent.connected`, `agent.disconnected`, `device.heartbeat`, `workspace.status`, `file.changed`, `git.branch.updated`, and `git.commit` when observed. `member.connected`, `member.disconnected`, `task.updated`, and `conflict.detected` are reserved event types; server producers for them are not implemented. File monitoring ignores Git internals, dependency/build/cache directories, and common temporary files. Rename detection is best effort based on nearby delete/create events; it is not guaranteed by every filesystem.

Members can read `GET /api/v1/projects/{project_id}/workspaces` and `/events`, and subscribe to `/stream` using a user token. The dashboard shows real devices, workspace branches, recent events, and stream reconnection status. Agents submit Git reports with their device token. `GET /api/v1/agents/tasks` returns only the credential owner's active assignments; a file event includes `related_task_id` when exactly one assigned task matches its branch or allowed file, and the coordinator checks that association. An agent's local path never leaves its laptop; the coordinator stores a workspace ID and approved repository URL.

## Limits and two-laptop verification

The local integration test starts the actual coordinator and two independent agent processes with separate temporary Git workspaces. It verifies registration, presence, events from both, one disconnect, offline queue persistence, replay after restart, and no duplicate event rows. This is not a two-laptop LAN test. To verify on two laptops, repeat enrollment and workspace registration on each device, modify a file in each registered repository, watch the host dashboard and `/events`, stop one agent and observe offline presence, then interrupt and restart the coordinator while the other agent edits a file and confirm one delivered event after reconnection.

The WebSocket hub is in process memory and currently expects a single coordinator worker; use a shared event broker before scaling to multiple workers. Device tokens are bearer secrets, and TLS plus local file permissions are required. Member WebSocket access expires with its user token. Local Git reports and file events are authenticated claims from the agent, not cryptographic proof of workspace contents. The master project specification was not available in this workspace.
