# Phase 11.1 distributed execution audit and plan

## Repository and existing implementation audit

- Local workspace: `E:\meshmind`. It has no `.git` directory, so no local branch, history, or remote configuration exists. The specified GitHub repository page reports that the repository is empty; a read-only `git ls-remote` returned no refs. `.gitignore` already excludes `.env`, databases, `node_modules`, build output, and `.runtime`.
- Architecture: one FastAPI coordinator, SQLite/SQLAlchemy with Alembic, React/Vite web app, independently authenticated Node.js agents. Existing invitation, membership, device credential, WebSocket, heartbeat, workspace, Git, validation, review, and task APIs are reusable.
- Phase 11 work is partial: tasks have lifecycle state and artifacts, but there is no durable general workload queue or worker scheduler. The agent can run only an explicitly local allowlisted validation command. In-progress task recovery is manual.
- Existing `DemoJob`/`DemoBatch` and Network Lab execute metadata inspection for ten fixed fixture PNGs through WebSockets. That path remains a demo and will not be represented as the distributed workload engine.
- Existing agent WebSocket hub is in-memory and single-process; SQLite persists coordination records. Device connection status is tied to its authenticated socket and heartbeats. Agent restart already reconnects and refetches state.
- Existing tests cover coordinator routes, validation timeouts, agent reconnect, and review/Git integration. No 10/100/1000 image processing benchmark or distributed workload tests exist.

## Implementation delivered

1. Added persistent workload, work-item, worker-capacity, artifact, and event records with bounded retries, leases, idempotent artifact upload, and Alembic migration `0014_distributed_workloads`.
2. Added project-scoped priority/age scheduling with online-device and capacity checks; agents advertise hardware and handler capacity and pull within configured slots. Expired leases are requeued and terminally failed after the retry limit.
3. Added fixed handler `image.resize.v1` in the Node agent. It validates and resizes supported 8-bit non-interlaced gray/RGB/RGBA PNG files locally, with no remote shell or coordinator-supplied code.
4. Added input validation and upload, batching, authenticated lease-bound input download, durable output upload and progress, checksum/dimension verification, completion manifest, ZIP result download, and host cancellation. A result is downloadable only after all outputs are verified.
5. Extended Task Distribution with actual workload creation, upload, worker capacity/status, progress, verified result download, and cancellation; the existing browser-only Network Lab remains separately labelled.
6. Added coordinator and agent tests, including a live local FastAPI integration test with two independent Node agent processes that resized two real fixture PNGs through the HTTP API. Added a 10/100/1000 same-host handler benchmark using real fixture bytes and filesystem output.
7. Added the verification and operational notes in `phase11-1-recovery-verification.md` and `phase11-1-final-report.md`. Physical LAN verification remains outstanding.

## Runtime verification results

- Coordinator: `python -m pytest -q` — 18 passed, 2 upstream deprecation warnings.
- Agent: `npm test` — 14 passed, including two independent agent processes and real distributed workload transfers.
- Frontend: Vitest — 1 passed, 1 skipped (pre-existing skipped suite).
- Agent and web TypeScript production builds passed.
- Fresh SQLite migration to Alembic head `0014_distributed_workloads` passed.
- Same-host image handler benchmark: 10 / 100 / 1000 outputs passed, all written as PNG files. These figures do not represent multi-device or network throughput.
- Physical separate-laptop/LAN behavior was not tested.

## Constraints and verification boundary

The local environment has no evidence of physically separate member laptops. Automated tests can validate coordinator and worker processes on this host; only actual LAN devices can establish physical multi-device acceptance. PNG support will be deliberately limited to validated 8-bit, non-interlaced PNG formats handled by the registered handler. Image file size, pixel count, batch size, concurrency, and retry count will be capped.
