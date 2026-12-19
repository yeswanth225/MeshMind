# Phase 9 runtime verification

Date: 2026-12-19. Host Windows machine, one FastAPI coordinator on TCP 8000, Vite on TCP 5173, SQLite in `.runtime/`. LAN address detected on an active Ethernet adapter: `192.168.10.118`. No physical second laptop was available. Test Git repositories and agent configs were created under ignored `.runtime/phase9-*`; no user repository was modified.

## Live service and browser checks

| Check | Steps and expected result | Actual evidence | Result |
| --- | --- | --- | --- |
| Private host address | Dot-source `scripts/lan-host.ps1`; call `Get-MeshMindLanHost`. Expect one active private physical IPv4. | Returned `192.168.10.118` on Ethernet. | PASS |
| Host HTTP | Start LAN coordinator/frontend; request both private-IP URLs from this host. Expect HTTP 200. | `http://192.168.10.118:8000/api/health` returned `{"status":"ok","service":"coordinator"}` and frontend returned HTTP 200. This proves same-host private-interface access, not another laptop's access. | PASS |
| CORS | Send an OPTIONS preflight with Origin `http://192.168.10.118:5173`. Expect exact allowed origin. | HTTP 200, `access-control-allow-origin: http://192.168.10.118:5173`. | PASS |
| Browser frontend | Open private-IP URL in Edge; register a disposable user, create a disposable project, open Devices and Live Activity, refresh. Expect real API data and a restored session. | Project appeared on dashboard, Devices showed honest empty agent state and stream `Online`; Live Activity showed its empty state and stream `Online`; refresh restored the selected project. Screenshot was viewed in the browser tool, not saved to a file. Browser console and network panel were not inspected. | PASS for listed UI actions; console NOT TESTED |
| Physical LAN | Open frontend and API from two other laptops on the same Wi-Fi, start member agents. | No physical member laptop available. Windows Firewall rules were documented but not installed or remotely tested. | NOT TESTED |

## Two independent agent workflows on one host

Executed `node verification/phase9-runtime.mjs` against the live coordinator. The final run saved machine-readable results in `.runtime/phase9-joadoc/results.json`. It used three separate users, two independent agent processes, two separate Git repositories and branches, and real file edits. All agents were stopped by the test; host services remained running.

| Check | Expected | Actual evidence | Result |
| --- | --- | --- | --- |
| Authentication, registration and WebSocket | Two members enroll separate devices and connect. | Devices `47b546c0-e1e0-46be-9aa7-e1f95ed39deb` and `f71d5055-6fcc-41a6-868d-83f9876236fc` returned `CONNECTED` for different users. | PASS |
| Workspace isolation | Each agent reports its own Git workspace. | Workspace IDs `10398b7b-bea4-4cb7-ba79-1fd724375ecf` and `ba712b71-158f-483b-aed5-3cdd33792f7e` were persisted. | PASS |
| Heartbeats | Both agent heartbeats appear in real event history. | `device.heartbeat` event IDs `214ef00b-ffab-40a9-8c30-068d44356dcd` and `3225ffe6-5eeb-4f75-9e1d-8d383062fc4e`. | PASS |
| Assignment | Each member receives only their assigned task through agent API. | Task IDs `4a380f45-34de-4a47-a4b9-29a90d5eeeda` and `0f7d0241-5e67-4bf6-9ca2-d94d294e05ed` appeared in the respective credential-scoped task lists. | PASS |
| Real file and Git metadata | Each agent detects an edit to `shared.txt` on its own branch; Git reports contain the dirty file. | File events listed `feature/phase9-worker-1` and `feature/phase9-worker-2` and the correct related task IDs. Fresh Git reports included `shared.txt`. | PASS |
| Overlap analysis | Two current dirty branches touching the same file produce a HIGH conflict. | `FILE_OVERLAP`, `HIGH`, affected file `shared.txt`, both device IDs, event IDs, branch map, and `reported_current_dirty` confidence. | PASS |
| Disconnect and reconnect | Stopping one agent changes it to OFFLINE; restarting restores CONNECTED. | Both transitions observed through authenticated `/devices` API. | PASS |

Also ran `node verification/network-prototype-runtime.mjs` on disposable repositories: two WebSocket agents, actual message acknowledgment (7 ms), ten PNG metadata reads split across two workers, interrupted batch on disconnect, reconnect, and a completed second job all passed. This is same-host communication. Ran `$env:MESHMIND_EXTERNAL_HOST='1'; node verification/phase8-runtime.mjs`: validation, review submission, reviewer feedback, resubmission, approval, unauthorized integration rejection, authorized local fast-forward integration, and one-use authorization rejection all passed. Git integration used only its disposable repository.

## Tests and builds

- `python -m pytest -q --tb=short` in `apps/coordinator`: **15 passed**, two dependency deprecation warnings.
- `npm --prefix apps/agent run test`: **12 passed**.
- `npm test`: **1 passed, 1 pre-existing skipped**.
- `npm run build`: **passed** (TypeScript and Vite production bundle).
- `npm --prefix apps/agent run build`: **passed** (TypeScript type check).
- The first sandboxed frontend and agent test attempts failed with `spawn EPERM`; reruns with process-spawn permission passed. The first sandboxed Network Lab attempt failed with `git EPERM`; rerun passed.
- PowerShell parser reported zero errors for LAN and startup/shutdown scripts; LAN address detection returned the host's private address. The revised startup readiness loop itself was not re-executed after the final edit because the services were already running.

## Defects found and corrected

1. An earlier localhost Vite process held port 5173 while `start-host.ps1` still printed LAN URLs. Stopped that specific old test process, started a LAN-bound Vite process, and added readiness checks so startup fails visibly next time.
2. An older localhost coordinator process masked the updated LAN coordinator on `127.0.0.1:8000`. Stopped the old process and restarted the LAN coordinator. The first Phase 9 file events lacked task IDs; the next run against the fresh coordinator included correct IDs after server-side task association.
3. Database presence could survive a crash as a stale `CONNECTED` flag. The device response now requires a current authenticated hub socket and recent last-seen timestamp. A focused test explicitly leaves the database flag connected without a socket and receives OFFLINE.

## NOT TESTED and limits

- Two physical member laptops, Wi-Fi and Windows Firewall inbound reachability, and real remote IP display: **NOT TESTED**. The same-host private-IP request does not prove these.
- Coordinator restart while both agents remain running, during an active task: **NOT TESTED in this Phase 9 run**. Automatic backoff and queue replay are covered by agent tests and earlier Network Lab verification, but no fresh end-to-end restart was performed here.
- Duplicate event replay after a live coordinator restart: **NOT TESTED in this Phase 9 run**. The unit/WebSocket test verifies duplicate event IDs are acknowledged and stored once.
- Failed Git operations and stale conflict lifecycle in a two-agent live run: **NOT TESTED in this Phase 9 run**; existing Phase 7 tests cover them on controlled repositories.
- Browser console, browser network panel, and screenshot file export: **NOT TESTED**. The running Edge UI was visually inspected and screenshot capture displayed the dashboard in the tool.
- TLS was not configured. HTTP LAN operation requires an explicitly trusted private test network and the agent's insecure-LAN opt-in. There is no public internet exposure configuration in this work.
