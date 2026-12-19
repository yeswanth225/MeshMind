# Phase 13 audit and implementation plan

## Audit before implementation

The repository is a React/Vite web app, a modular FastAPI/SQLAlchemy coordinator, and a Node/TypeScript agent. SQLite migrations are managed by Alembic. Production handlers and prototype handlers share one API process and authentication database. Existing uncommitted pixel-office work is present on main and will be preserved.

Reusable production features: Argon2 password hashing, expiring JWTs with logout revocation, project memberships (HOST/DEVELOPER/QA), hashed single-use member invitations and agent enrollment codes, credential-bound agent WebSockets, fresh heartbeat-based presence, registered workspaces, task acceptance/rejection/progress/submission, approval and review history, bounded checksum-verified artifacts, image.resize.v1 leases/retries/verified aggregation, and safe agent validation/Git integration.

The current frontend mixes BrowserGuest/Browser demo/NetworkLab prototypes with production routes. TaskBoard is mounted twice through separate navigation paths. AgentActivity duplicates shell polling/WebSockets. Connectivity/invitations are embedded inside Devices. Main navigation is identical for hosts and members. PixelOffice uses real values, not random charts; historical artwork experiments remain as unused assets. Hardware utilization is not supplied as a CPU percentage by current agents; unavailable values must be labelled.

Authorization gaps: several project-member read routes return all project devices, tasks, events, Git reports, workload items, review details and artifacts. Membership alone is insufficient for the requested personal workspace. Existing write routes generally enforce HOST; agent endpoints already bind actions to credential/device/assignee and must be retained. Project-wide WebSocket payloads also require filtering.

Prototype browser/LAN fixed-command APIs and their tests are retained for compatibility but quarantined from production navigation. Shared Context, Prompts, Conflicts and Code Reviews remain accessible as tools under Task Management, with their existing approval/validation logic.

## Implementation sequence

1. Add shared backend scope checks, personal projections, scoped real-time events, and a typed role-aware workspace snapshot. Preserve database schemas and agent execution protocol.
2. Add host-only connectivity and enrolled-member/device controls using existing invitation and enrollment implementations. Add personal task actions that preserve evidence-based submission rules.
3. Replace the mixed shell with backend-derived per-project Host and Member navigation; reuse TaskBoard, DistributedExecution, CodeReviews, FilesArtifacts, context and prompt tools.
4. Use backend snapshot metrics for host and personal dashboards, retain the supplied office artwork, and provide truthful unavailable hardware readings and explicit refresh/error/loading states.
5. Add role isolation/direct-request tests and frontend role navigation tests. Run every backend, agent and frontend suite and both production builds. Verify the live app when browser access permits.
6. Write permissions, connectivity, verification and final reports. Commit only application/docs/assets required for this delivery; exclude databases, runtime files, secrets and installed design-tool caches. Push verified changes to origin/main without force if access permits.

## Target navigation

Host: Dashboard; Live Monitoring; Devices; Connectivity; Task Management; Task Distribution; Files & Artifacts; Activity History; Host Settings.

Member: My Dashboard; My Activity; My Device; My Tasks; Assigned Workloads; My Artifacts; Account Settings.

Roles come from the current authenticated membership returned by the coordinator, never a client-selected role. A member may own a separate project under the existing project model; this does not grant HOST in another project.


## Installed versions observed during this audit

Coordinator: FastAPI 0.141.1, Pydantic 2.13.5, SQLAlchemy 2.0.30, Alembic 1.19.1, PyJWT 2.15.1, pwdlib 0.4.2, Pytest 8.4.2, HTTPX 0.28.1.

Web: React/React DOM 19.3.1, Vite 8.4.4, Tailwind 4.3.5, TypeScript 7.1.2, Vitest 5.1.2, Testing Library React 16.3.3, jsdom 31.3.0. Agent: TypeScript 5.9.3, ws 8.23.4, chokidar 6.0.1. No package upgrades were made. Existing package.json latest ranges remain technical debt; package-lock.json is the installed dependency record.

## Final implementation notes

Production snapshots use the established models and service functions. The scheduler now checks project and optional eligible-worker boundaries before granting leases. Member resource reads are narrowed, artifact downloads check ownership and stored checksums, and single-use invitation consumption uses a conditional transaction. Restoring UTC offsets at the ORM boundary fixes browser-local reinterpretation without changing SQL storage types. The prior prototype sources remain under src/prototypes, and older visual verification reports are archived separately from current acceptance evidence.
