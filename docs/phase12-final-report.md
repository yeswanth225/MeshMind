# MeshMind Phase 12 final report

## Implemented

- Added a hashed, 15-minute one-time agent setup code for signed-in project members. Codes are single-use, expire, and newer codes revoke the member's unused code. Redeeming creates or reuses the member's named device and returns a 30-day device credential once; replay does not create a duplicate device.
- Added real device lifecycle fields to the coordinator API: member membership remains distinct from credential enrollment, authenticated socket presence, and worker capacity. Worker state derives from live agent presence, fresh handler/capacity reports, and active workload assignments. The UI displays member joined, agent enrolled, connection, worker availability/busy, last coordinator contact, capacity report, active workload, and host identity from actual API data.
- The dashboard now includes persistent distributed workload status and image progress. Device/Task Distribution details continue to show real worker capacity, assigned/completed batches, failures, retries, and verified results.
- LAN host startup now supports configurable API/frontend ports and base URLs, prints the detected host IPv4 plus frontend/API/health/OpenAPI URLs, and uses those values for CORS, browser API URLs, and invitation links. Address selection remains dynamic and rejects ambiguous adapter selection until the user chooses an address.
- Added a PowerShell connection diagnostic for local IPv4s, TCP ports, coordinator health, frontend response, and CORS preflight. It does not alter firewall rules. Added second-laptop setup, one-time enrollment, user-only credential ACL, connection check, and graceful agent stop scripts.
- Preserved the existing FastAPI/SQLite/Alembic coordinator, invitation system, WebSocket connection, agent reconnect loop, persistent Phase 11.1 queue, bounded `image.resize.v1` handler, artifact checks, and retry policy.

## How to run

On the host laptop, from `E:\meshmind`:

```powershell
.\scripts\start-host.ps1 -Lan
```

Use the API and frontend URLs printed by that command. Share a member invitation link in **Devices**. After the member joins in their browser, create a one-time agent setup code there. On the second Windows laptop, clone the MeshMind repository and run `scripts/setup-agent.ps1` with the printed coordinator URL, project ID, and a unique device name. For the development HTTP server on a trusted isolated LAN, pass `-AllowInsecureLan` to both setup and agent start. See the beginner [second-laptop guide](phase12-second-laptop-setup.md) for exact steps and troubleshooting.

## Verification and physical acceptance

See [Phase 12 testing results](phase12-testing-results.md). All automated coordinator, agent, frontend, build, migration, and PowerShell parse checks passed. The real host stack is running at `http://192.168.10.118:5173` and passed the local health, frontend, and CORS diagnostic. The running coordinator OpenAPI schema contains the workload route. A browser-observed 404 from the previous coordinator was corrected by restarting the host process; visual browser verification after restart is pending because computer-use control was interrupted. No firewall rules were changed.

**Physical multi-device acceptance is pending.** No second physical laptop was available, so LAN invitation redemption from another machine, remote agent connection/workload, Wi-Fi disconnect/reconnect, and physical host restart recovery are not claimed as successful. Same-host agent-process integration is not a substitute.

## Security and limitations

- Development HTTP/WS does not encrypt credentials or artifacts. Use only a trusted private LAN for the current setup; TLS is not implemented or claimed.
- The Windows Firewall script is explicit and scoped to Private profile/LocalSubnet; startup never applies it silently.
- Setup is dependency-based; no standalone Windows installer was added. Member laptops need Git and Node.js 22+ and the MeshMind client source.
- The registered workload handler remains bounded PNG resize only; workloads/artifacts are stored in SQLite under existing size limits.
- Multi-process coordinator hosting is unsupported because the authenticated WebSocket hub is in memory.

## Git

The starting commit was `5193322` on `main` with a clean worktree. Changes are committed as a fast-forward commit on `main` and pushed to `origin` without force; the exact commit and current status are reported in the delivery message. Local runtime databases, agent credentials, logs, and `.runtime` state remain ignored.
