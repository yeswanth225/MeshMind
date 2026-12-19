# Supplied-art pixel office

## Implemented

- The original uploaded JPEG is copied without re-encoding to `apps/web/public/office/office-reference.jpg`. Source and destination SHA-256 both equal `1FB7ABCCF1C441BB7C1AAF46BD4036BF7A3E76E3E7CD727D4B4A1B28B97A729E`.
- The upload is a 1079 × 673 full application screenshot, including its original UI, people and speech bubbles. It is contained without cropping or stretching inside a responsive 16:9 stage. Those embedded contents are static artwork, explicitly labelled as such below the scene.
- Four original character PNGs are copied directly into `public/office`. SVG color-key filters remove the surrounding plain background during rendering; original pixels and files are retained. View boxes exclude excess margins and long ground lines. No generated character sheet is used: the image tool's cutout attempt changed details and was rejected.
- Five keyboard-accessible workstation overlays use measured screenshot coordinates. The host uses the striped character; four member slots use the four supplied references in a fixed order. Unregistered slots are explicitly OPEN, never online devices.
- Clicking a workstation selects its real device/member details, agent status, heartbeat, assigned tasks and reported progress. Existing workload detail endpoints supply assigned work items, execution units, and verified-result counts. Worker progress is distinguished from coordinator-verified results.
- Fixed completed-task state detection and task ordering. Workload completion notifications no longer invent an arbitrary busy member as the sender.
- Existing navigation, APIs, distributed execution controls and backend code are retained.

## Verification

| Check | Result | Evidence / limit |
| --- | --- | --- |
| Original background file preserved | PASS | SHA-256 matches source |
| Five interactive workstations | PASS, component test | Every overlay can be selected; keyboard Enter selects host |
| Original image and five character overlays wired | PASS, component test | Original asset URL and five overlays asserted |
| Device/member/task details | PASS, component test | Supplied API-shaped fixtures; not proof of live integration |
| Offline state | PASS, component test | Disconnection overrides stale busy/task data |
| Completed task and reported progress | PASS, component test | Coordinator task state and progress drive UI |
| Distributed workload progress | PASS, component test | 3/10 execution units remain 0/1 verified results |
| Task notification | PASS, component test | Real-data-shaped prop changes trigger assignment notification |
| Frontend tests | PASS | 3 files passed, 1 skipped; 10 tests passed, 1 skipped |
| Production frontend build | PASS | TypeScript and Vite: 32 modules transformed |
| Service startup | PASS | `scripts/start-host.ps1 -Lan` passed coordinator and frontend health checks |
| Rendered background and transparent characters | NOT TESTED | Browser helper initially failed; recovery succeeded, but user stopped computer control with Escape while opening MeshMind |
| Final workstation alignment / responsive layout | NOT TESTED visually | Anchors measured from supplied screenshot; no final browser screenshot |
| Authenticated real device/workload execution | NOT TESTED in this pass | No fake devices or activity inserted; component fixtures are not runtime evidence |
| Existing sidebar navigation | Preserved, NOT TESTED in browser | Page definitions and handlers retained |

An initial build after adding tests detected an incomplete TypeScript fixture; it was replaced with a complete workload contract fixture and the production build then passed.

## Running application

- Frontend: `http://192.168.10.118:5173`
- Coordinator health: `http://192.168.10.118:8000/api/health`
- Startup: `./scripts/start-host.ps1 -Lan`
- Services left running. No local agent execution or important repository changes were performed during this artwork update.

## Changed files in this update

- `apps/web/src/PixelOffice.tsx`
- `apps/web/src/ReferenceOfficeScene.tsx`
- `apps/web/src/PixelOffice.test.tsx`
- `apps/web/src/dashboard.css`
- `apps/web/public/office/office-reference.jpg`
- `apps/web/public/office/character-purple.png`
- `apps/web/public/office/character-checkered.png`
- `apps/web/public/office/character-striped.png`
- `apps/web/public/office/character-cap.png`
- This verification document.

## Background replacement

The active scene now uses the subsequently supplied `zzlo2dzu2aog1.png`, copied unchanged to `apps/web/public/office/office-background.png`. Source and destination SHA-256: `7AD3A3544E2648587A8CCCB8343402F69CDB8C1FFAC311F939F40C259E0A3103`. The 1600 × 900 image fills the 16:9 scene without letterboxing, cropping or stretching. Host and four member overlays were repositioned to the new desks and resized proportionally. The older JPEG remains available but is no longer rendered. The static screenshot notice was replaced with workstation selection guidance.

Verification after replacement: production build passed; frontend suite passed (10 passed, 1 skipped). Final browser alignment was not visually checked during this replacement.
