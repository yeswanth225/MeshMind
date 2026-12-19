# Phase 11.1 recovery and verification

## Automated distributed run

The local-agent integration test starts a temporary SQLite database, applies migrations, and launches the actual FastAPI coordinator on loopback. It creates a host and developer, a project, and two disposable Git workspaces, then starts two independent Node.js agent processes with separate device credentials and workspaces. Both agents connect over the authenticated WebSocket and advertise the `image.resize.v1` worker handler. The host uploads two real PNG fixtures, queues one-image batches, and polls the workload API until both outputs are complete. The test checks that the result manifest names the real inputs, reports bounded output dimensions, and includes worker device IDs. The test then exercises workspace events, coordinator restart, offline queueing, and agent reconnect.

The integration run completed successfully on this machine. It is a same-host process test; it does not establish LAN access, firewall behavior, or performance over separate computers.

## Recovery and trust boundaries

- Work and outputs are stored in SQLite-backed records, and lease expiry is periodically reconciled by the coordinator. A recovered queued item is assigned again up to three attempts.
- Lease credentials are HMAC-bound to the item and device; input content is retrieved only by the device holding an active lease, using an `X-Work-Lease` header.
- The worker persists each output locally under its agent state directory and uploads a checksum. The coordinator checks PNG structure, checksum, and expected resize dimensions before accepting it.
- Workload status and progress are based on persisted assignments and uploaded output artifacts. Progress cannot claim more completed units than durable outputs.
- ZIP output uses a spooled temporary file so large completed results do not require a second full in-memory copy.
- The agent executes a fixed handler registry. It does not accept shell commands or arbitrary code from the coordinator.
- Duplicate upload of the same output is idempotent. If the worker reconnects while its lease remains valid, the assignment includes persisted output IDs so it skips those completed inputs.

## Benchmark

Measured using the actual `image.resize.v1` Node implementation with the ten repository PNG fixtures reused cyclically. Each output was written to `.runtime/phase11-1-benchmark-output`; the timings include per-file filesystem writes and exclude coordinator/database/network work.

| Outputs | Source fixtures | Output bytes | Elapsed | Images/second |
|---:|---:|---:|---:|---:|
| 10 | 10 | 750 | 13.75 ms | 727.07 |
| 100 | 10, reused cyclically | 7,500 | 70.31 ms | 1,422.34 |
| 1,000 | 10, reused cyclically | 75,000 | 555.24 ms | 1,801.02 |

These measurements characterize only small fixture decoding/resizing/writing on this host. They must not be extrapolated to large images, remote networks, or separate worker machines. PNG dimensions, image size, concurrency, batch size, per-project workload count, and retries are bounded by the service.

## Recovery exercises in tests

- Coordinator test verifies expired assignments are requeued and retry state persists across a database engine restart.
- The independent-agent integration test stops/restarts the coordinator, verifies disconnected state and queued file events, and verifies those events arrive once after reconnection.
- Individual process failure/retry, forced agent termination during an active image batch, and a physical laptop disconnect during transfer were not exercised as live hardware scenarios.
