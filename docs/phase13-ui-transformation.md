# Phase 13 UI transformation plan

## Frontend audit

- **Framework:** React 19, TypeScript, Vite, Tailwind CSS 4. Existing UI code lives in `apps/web/src`; Vite is the production and development server.
- **Entry and shell:** `main.tsx` mounts `App.tsx`. The app owns authentication, project selection, invitations, page navigation, theme, summary polling, and a project WebSocket. The current six navigation choices render Dashboard, Devices, Task Distribution, Activity Logs, Project Workspace, and Settings.
- **Existing data/API:** `api.ts` centralizes REST calls and typed records for devices, tasks, activity, artifacts, workload summaries/details, and project members. The backend has authenticated device/task/workload endpoints and broadcasts `task.updated`, `event`, `demo.update`, and `workload.updated`. The existing UI polls as a fallback; agent activity also connects to the project WebSocket.
- **Reusable UI:** `DeviceStatusList`, `WorkloadStatusList`, `DistributedExecution`, `TaskBoard`, `AgentActivity`, `NetworkLab`, `SharedContext`, `PromptGenerator`, `Conflicts`, and `CodeReviews` already contain real API-backed features. Task details include artifact downloads. These remain the source of functionality for their new navigation destinations.
- **Existing visual state:** `styles.css` and `dashboard.css` are legacy, dense one-line styles for a dark green card dashboard with Inter/system fonts. There are no pixel-office assets under `apps/web/public` and no canvas/game renderer dependency. Auth, invite join, light/dark theme, and live project refresh are implemented in `App.tsx`.
- **Testing:** Vitest with jsdom and Testing Library. Existing app tests mock the API; the device lifecycle component has real-data-shaped fixtures. Production build uses TypeScript project checks plus Vite.

## Visual direction

Use the supplied Munder Difflin reference and screenshot for the broad composition: a quiet navigation rail, one large legible virtual-office canvas, contextual selection, and a compact command/composer dock. MeshMind gets an original five-station software office, not copied reference artwork. Use a restrained dark slate frame with warm wood, brass, teal monitor light, crisp pixel proportions, and a readable pixel-art display face with a practical UI sans font for controls. The office is the home view; the sidebar owns navigation. Keep the character scale small enough that device names and state remain readable.

## Implementation sequence

1. Keep the repository's current shell and route components; rename/reorganize navigation to Virtual Office, Live Monitoring, Devices, Task Distribution, Task Board, Activity History, Files & Artifacts, Project Workspace, and Settings.
2. Add a responsive, original SVG pixel-office with exactly five visible workstations (coordinator plus four member stations), five small character sprites, selection, state labels, keyboard access, pixel crispness, and reduced-motion support. Unoccupied member bays are explicitly labelled empty; they are never presented as connected devices.
3. Add a live-data hook to load actual enrolled agent devices, project tasks, workload summaries, members and activity. Reuse the project's existing WebSocket; refresh the affected project snapshot on real events and poll at a bounded interval as recovery. Keep browser-only demo sessions distinguishable from worker agents.
4. Derive workstation states from current connection/capacity/task/workload records. Trigger a task packet/return animation only when a real assignment/status/workload event is observed. Show actual progress and validation/review/blocked states; never create random success activity.
5. Add a deterministic command dock. Read-only status questions use loaded real data; navigation helpers open the relevant existing feature. Commands that require task execution route users to the existing workflow and explicitly wait for a successful API action before reporting completion.
6. Reuse existing device, task, activity, distribution, context, prompt, conflict, review and artifact components on the new navigation pages. Keep authentication/project/invitation behavior intact. Create frontend tests for station mapping, empty/offline/busy states, command behavior, and event-triggered transitions.
7. Verify responsive layout, reduced-motion handling, all existing pages/features, frontend tests and production build. Record actual runtime/screenshot evidence and any limits in `docs/phase13-ui-verification.md` and `docs/phase13-final-report.md`.

## Constraints and acceptance

- No API/database/agent/workload rewrite and no new rendering dependency.
- Exactly five visible computer stations, all interactive; each member station represents an actual agent or an explicitly empty slot.
- Live device/task/workload/member values come from the coordinator. Browser tabs are not mislabeled as agent workers.
- Animation is a view of a confirmed event or persisted state, not evidence that work completed.
- Existing authentication, invitations, task distribution, progress, and output downloads remain available.
- Desktop is primary. Tablet/narrow windows retain access to navigation and detail information; reduce scene scale or allow panning without clipping essential content.
