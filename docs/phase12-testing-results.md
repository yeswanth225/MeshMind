# Phase 12 testing results

## Automated verification

| Check | Result | Evidence |
|---|---|---|
| Coordinator regression suite | PASS | `python -m pytest -q`: 19 passed, 2 upstream HTTPX/Starlette deprecation warnings. Includes one-time agent enrollment, replay/expiry/revocation, device-state, workload, and prior-phase tests. |
| Agent regression suite | PASS | `npm test`: 16 passed. Includes invalid coordinator URL checks and a real local FastAPI coordinator with two independent Node agents enrolling through one-time codes, connecting over WebSocket, processing real PNGs through distributed workload APIs, and coordinator restart/reconnect. |
| Frontend suite | PASS | `npm run test`: 3 passed, 1 skipped (existing runtime-only test). Device lifecycle component tests cover joined/enrolled/disconnected and connected/busy states. |
| Agent production build | PASS | `npm run build` in `apps/agent` (`tsc --noEmit`). |
| Frontend production build | PASS | `npm run build` in `apps/web` (TypeScript and Vite). |
| Fresh schema and migration upgrade | PASS | Temporary SQLite DB migrated to `0014_distributed_workloads`, then upgraded to `0015_agent_enrollment_codes` (head). The integration test also initializes a fresh DB at head. |
| PowerShell syntax | PASS | Parsed all scripts in `scripts/` with the PowerShell language parser. |

The two FastAPI/Starlette deprecation warnings originate in the installed `TestClient`/HTTPX compatibility layer. No existing tests were deleted or skipped to obtain these results; the single Vitest skip is the pre-existing environment-gated live-runtime test.

## Host-side LAN runtime check

`.\scripts\start-host.ps1 -Lan` started the actual coordinator and Vite app on the detected private host IPv4 `192.168.10.118`:

- Frontend: `http://192.168.10.118:5173`
- API: `http://192.168.10.118:8000`
- Health: `http://192.168.10.118:8000/api/health`
- OpenAPI: `http://192.168.10.118:8000/openapi.json`

`.\scripts\check-connection.ps1` passed local TCP checks for ports 8000 and 5173, coordinator health, frontend HTTP, and CORS preflight for `http://192.168.10.118:5173`. No Windows Firewall rules were created or removed. The coordinator and frontend were left running for a future member laptop test.

The first diagnostic attempt exposed the shell's configured HTTP proxy redirecting a LAN health request to `127.0.0.1:9`. The diagnostic was corrected to use a direct `HttpClient` with proxy use disabled; the rerun passed. A live browser observation later showed a 404 on the dashboard workload summary because an older coordinator process was still serving port 8000. After restarting the old coordinator and Vite processes, the current host started successfully; its OpenAPI document contains `GET /api/v1/projects/{project_id}/workloads`. Follow-up LAN health, frontend, and CORS checks passed. Browser visual refresh after restart remains unverified because computer-use control was interrupted by the user's Escape key.

## Same-host workload exercise

The agent integration test used two separate agent processes on one Windows host with separate user/device credentials and workspaces. Both images came from the repository's real PNG fixtures. The jobs were downloaded, resized on the agent processes, uploaded, and verified by the coordinator; the result manifest and project workload summary reported the actual completed outputs. This proves same-host multi-process integration only.

The Phase 11.1 handler benchmark processed and wrote 10, 100, and 1,000 outputs on one host using ten fixture files cycled as inputs. It did not measure LAN transfer, physical workers, or 1,000 distinct images. See [Phase 11.1 recovery verification](phase11-1-recovery-verification.md) for the measured timings.

## Physical acceptance: NOT TESTED

No separate physical member laptop was available to this execution. Therefore the following remain **NOT TESTED**: opening the invitation from another computer; reaching the host from another laptop through Windows Firewall/Wi-Fi; actual remote device presence; physical per-worker assignment contribution; Wi-Fi loss during a lease; remote worker restart; a host restart while a physical laptop is connected; and a 1,000-image cross-laptop run. Do not treat same-host processes as evidence for these items. Follow [the second-laptop guide](phase12-second-laptop-setup.md) to complete and record physical acceptance.
