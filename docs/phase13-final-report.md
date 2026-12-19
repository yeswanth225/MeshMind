# Phase 13 product cleanup and role workspaces

## Delivered

- Replaced the shared prototype/production navigation with backend-derived Host and Member workspaces. Exact navigation and the pre-edit implementation plan are in [product architecture](phase13-product-architecture.md).
- Added a typed, role-scoped workspace API, personal task actions and authorized combined artifact inventory/downloads. Narrowed legacy member device/task/review/workspace/event/Git/workload reads and protected host connectivity/diagnostics. Member browser notifications invalidate their authorized snapshot instead of exposing project event metadata.
- Added host Connectivity with real detected addresses, port, frontend URL, coordinator health, single-use invitation generation/copy/history/revocation and member management. Preserved existing member joining, account-bound agent setup codes and credential enrollment.
- Added personal device/reconnection information, real monitoring, actual workload metrics, scoped activity and member task acceptance/rejection/progress/evidence submission. Submission still requires a persisted PASSED validation; host approval remains coordinator-enforced.
- Preserved real image.resize.v1 execution, checksums/dimensions, leases/retries, task/review lifecycle, approved contexts, prompts, safe validation and local Git authorization. Added optional worker selection to existing workload creation and corrected scheduler project isolation.
- Kept the supplied pixel room and source furniture/characters. No fake devices, success counters or hardware readings are introduced. The prior watermark cleanup asset remains the selected room; this cleanup does not redraw it.
- Moved browser/Network Lab and replaced task-artifact UI sources to `src/prototypes`; removed their production navigation mounts. Their compatibility endpoints/tests remain. Existing source history and reusable Phase 9–12 components are retained.
- Restored UTC offsets when reading existing SQLite DATETIME values. SQL storage types/tables are unchanged; no migration was needed. Added artifact content checksum checks on the combined download API and atomic single-use invitation consumption.

## Verification

- Coordinator: **23 passed**, two existing dependency deprecation warnings.
- Frontend: **13 passed, 1 skipped**; production build passed.
- Agent: **16 passed** in the independent final run; TypeScript build passed.
- One parallel agent test run timed out during isolated coordinator startup. The unchanged independent rerun passed; [verification](phase13-ui-verification.md) records both outcomes.
- Real two-tab browser workflow passed: host creates disposable project → issues invitation → independent member registers/joins → host assigns task → member accepts → role navigation persists after refresh. Both tabs reported no captured console errors.
- The actual two-agent integration processed real PNGs and checked output/reconnect behavior in isolated temporary workspaces. This is not evidence of physical multi-laptop connectivity.

## Run and configuration

```powershell
./scripts/start-host.ps1 -Lan
./scripts/stop-host.ps1
```

The existing scripts print actual URLs and apply existing migrations. The verified LAN addresses were frontend `http://192.168.10.118:5173`, coordinator `http://192.168.10.118:8000`, health `/api/health`. Follow [connectivity setup](phase13-connectivity-guide.md) for member laptops and environment overrides. Existing secrets stay in environment/ignored runtime files. No real credentials are documented.

## Changed areas

- Coordinator: services, task service, workload schema/scheduler, UTC model type, main router registration; role scoping in phase2/agent/tasks/workloads/reviews/conflicts/browser demo/network lab routes; new workspace router and role regression tests.
- Web: App shell, WorkspacePanels, MemberTaskActions, TaskBoard, DistributedExecution, CodeReviews, centralized API/types, role tests; preserved pixel-office source/assets/styles and tests; quarantined prototype components.
- Repository: README, local design-cache ignore rules, required Phase 13 documentation and archived prior visual reports. No new application dependencies were installed for this cleanup.

## Remaining limits

Physical second-laptop/firewall/Wi-Fi testing and exhaustive mobile/accessibility/motion verification remain NOT TESTED. The current handler is bounded PNG resizing, SQLite BLOB storage is bounded, and the WebSocket hub supports the existing single-coordinator process model. Unreported CPU utilization is null, not fabricated. The live browser test project has no enrolled agent; its device count is correctly zero. A member can create a separate owned project under the existing model without gaining host rights elsewhere.

## Publication

Application, tests, docs and required image assets are committed only after the checks above. Databases, secrets, runtime logs, dependencies and installed design-tool caches are excluded. The exact commit ID and actual `origin/main` push result are supplied in the final delivery response. No reset, rebase or force push is used.
