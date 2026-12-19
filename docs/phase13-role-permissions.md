# Role permissions and API contracts

Authentication continues to use Argon2 password hashes, expiring JWTs and revoked-token records. Roles belong to project memberships, not the login form. `GET /api/v1/projects/{project_id}/workspace` validates the membership and returns its current role with a typed `WorkspaceOut` projection. Its OpenAPI schema is published by FastAPI at `/openapi.json`.

| Operation | Host | Developer / QA |
| --- | --- | --- |
| Workspace snapshot | All production devices/tasks/workloads | Own devices and assigned tasks/items |
| Connectivity / LAN configuration information | Allowed | 403 |
| Member invitations and history/revocation | Allowed | 403 |
| Add/remove members, change roles | Allowed, only-host protection | 403 |
| Agent setup code | Own account | Own account |
| Device list | Project-wide | Owned devices only |
| Revoke enrollment | Project-wide | Own credential only; no other device access |
| Task creation/assignment/edit/approval/completion | Allowed | 403 |
| Accept/reject/start/progress/submit task | Own assignment if applicable | Own assignment only |
| Task details, history, artifacts | All project tasks | Assigned task only; otherwise 404 |
| Workload creation/upload/start/cancel/ZIP | Allowed | 403 |
| Workload details | Entire workload | Assigned items, owned worker information and outputs |
| Workload execution | Credential-bound permitted local handler | Same; a browser cannot execute arbitrary commands |
| File downloads | Project authorized inventory | Own task or assigned work-item inventory |
| Agent events/Git reports/workspaces | Project-wide | Own user/device only |
| Code reviews/comments | All project reviews | Own authored reviews |
| Review decisions/Git integration authorization | Host; author cannot approve own review | 403 |
| Project diagnostics/conflicts/validation registry | Host | 403; assigned agent validation protocol remains available |
| Approved shared context/contracts | Existing approval rules retained | Existing approved-context access retained |

Members can create a separate project under the established ownership model. Doing so never grants a host role in an existing project. Existing role choices appear only in the host's member-management form; role mutation is checked again on the coordinator.

## New contracts

- `GET /api/v1/projects/{project_id}/workspace`: role, user/project IDs, scoped devices/members/tasks/workloads/activity, actual metrics. CPU utilization is null when not reported; stale hardware capacity is omitted. Enrolled = online + offline; revoked registrations do not inflate enrolled/offline totals.
- `GET /api/v1/projects/{project_id}/connectivity`: host-only private IPv4 candidates, actual configured coordinator port, coordinator/frontend URLs, current coordinator health and LAN listener mode. This is local configuration evidence, not proof of another laptop's reachability.
- `POST /api/v1/tasks/{task_id}/member-action`: validated accept/reject/start/progress/submit actions. Progress cannot regress or claim completion. Submission requires a persisted PASSED validation for the task and an owned assigned device. It does not manufacture validation or run a remote command.
- `GET /api/v1/projects/{project_id}/artifacts` and `GET .../artifacts/{kind}/{artifact_id}`: task and workload inventories with checksums; scoped downloads verify stored content against its checksum.
- Workload creation accepts optional `eligible_device_ids` from this project. The existing pull scheduler honors them and enforces the worker's project boundary. Empty selection retains automatic eligible scheduling.

Existing `/api/v1` resource URLs and agent endpoints remain. Read responses are intentionally narrowed for members; frontend filters are not used as authorization. Member browser WebSockets receive `workspace.updated` invalidations instead of project event metadata, then fetch their authorized resources. Existing agent notification shapes are retained; other users' file/workspace event metadata is not relayed to workers.

SQLite DATETIME storage is unchanged. The ORM restores UTC offsets when reading dates so API timestamps are serialized with offsets rather than interpreted as browser-local timestamps. No table/column migration is required.

Tests in `tests/test_role_workspaces.py` exercise direct member API denials, scoped artifact/workload reads, personal stream invalidation, single-use/revoked invitations, validation-gated submission, and scheduler project/worker selection boundaries.
