# Phase 9 multi-device LAN architecture

MeshMind remains a single coordinator and separate local agents. The coordinator and Vite frontend bind on the host's private interface in LAN mode. A member laptop loads the frontend from the host and configures its agent `serverUrl` to the host coordinator address. REST handles enrollment, metadata, and history; the authenticated project WebSocket carries events and demo commands. The hub is in process memory and supports one coordinator worker.

`scripts/lan-host.ps1` discovers active physical Ethernet or Wi-Fi private IPv4 addresses. If exactly one is found, `-Lan` uses it. If several are found, set `MESHMIND_HOST_IP` to the address other laptops can reach. The script rejects an address that is not on an active physical adapter. Restart the host services after the address changes. The browser API defaults to its own hostname on port 8000 when no explicit `VITE_API_BASE_URL` is configured. `start-frontend.ps1` sets the explicit current LAN address. WebSocket URLs follow the same base URL. CORS is limited to the selected frontend origin plus local development origins.

## Device lifecycle and authorization

1. A project member registers the device with their user token. Enrollment rotates to a random device credential; only the hash is stored by the coordinator. New credentials expire after 30 days. Existing credentials from before migration have null expiry and should be rotated manually.
2. The agent validates its configured Git workspace and repository origin locally, authenticates the project WebSocket with its device credential, and sends `workspace.status`, `agent.connected`, file/Git metadata, and heartbeats. Workspace paths stay on the member laptop.
3. The coordinator verifies device credential, project membership, device identity, expiry, and workspace registration. Event IDs are deduplicated in SQLite. It checks credentials again for later device frames and broadcasts.
4. A device displays `CONNECTED` only while an authenticated socket is in the current hub and last seen is recent. A registered or disconnected device is `OFFLINE`; an expired or deactivated credential is `UNAVAILABLE`. `CONNECTING` and `RECONNECTING` describe the agent's local connection attempt and the frontend stream, not a remote coordinator claim about an unseen process.
5. The agent retries transient loss with bounded exponential backoff and replays its bounded persisted queue. Policy-close code 1008 stops retries and reports `Unavailable`. Important task and review records persist in SQLite; live notification frames are hints to refetch them. The agent polls assignments as a fallback.

The event queue holds at most 1,000 events for seven days. Thus metadata beyond those limits can be dropped; it is not an unlimited delivery guarantee. Agent-reported activity is authenticated metadata, not cryptographic proof of source contents. The coordinator's in-memory hub and SQLite are not a multi-worker deployment architecture. HTTP on a private LAN sends bearer credentials without transport encryption; use HTTPS and secure WebSocket for ordinary use. For a deliberately trusted test LAN, the agent requires an explicit `MESHMIND_ALLOW_INSECURE_LAN=1` opt-in. Never forward these ports through a router or expose them to the public internet.

## Contract changes

- Alembic `0011_device_credential_expiry` adds nullable `devices.credential_expires_at`. New agent enrollments receive a 30-day expiry; browser demo credentials receive a one-day expiry.
- `DeviceOut.connection_status` can now be `UNAVAILABLE` in addition to existing `CONNECTED` and `OFFLINE`. The REST API does not expose credentials or expiry values.
- Device WebSocket frames accept `{ "type": "heartbeat" }` and respond with `{ "type": "heartbeat.ack" }`. No event row is created for that frame. Existing persisted heartbeat events still work.
- Task mutations send `{ "type": "task.updated", "task_id": "..." }` to project subscribers. The agent refetches assignments; the UI refetches task data. File events lacking a task ID are linked to exactly one matching assigned task by branch or allowed file, when possible.
