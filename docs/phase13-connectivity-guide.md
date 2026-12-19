# Host and member connectivity

## Host startup

From the repository root:

```powershell
./scripts/start-host.ps1 -Lan
```

The existing script applies Alembic migrations, detects the private host IPv4, starts the coordinator/frontend hidden, and checks both services. Defaults are API port 8000 and web port 5173. For multiple adapters set `MESHMIND_HOST_IP` explicitly. Existing `MESHMIND_API_PORT`, `MESHMIND_WEB_PORT`, `MESHMIND_API_URL` and `MESHMIND_PUBLIC_APP_URL` overrides are supported. Tokens, databases, logs and service state stay under ignored `.runtime`.

Sign in as an existing project host or create a project. Open **Connectivity** to see the actual host addresses, ports, frontend address and health. Multiple displayed IPv4s are detected adapter candidates; use the host address printed at startup. A local health response does not prove that another laptop's firewall/network path works.

Generate a single-use invitation and copy its link. History displays expiry, use count and ACTIVE/USED/EXPIRED/REVOKED state. Revoke an unused invitation when it is no longer needed. Only its newly issued link contains the code; history does not expose raw invitation secrets.

## Member onboarding

1. Open the invitation on the member laptop against the same running host frontend. Register or sign in using the member's own account.
2. Accept the invitation. The coordinator assigns DEVELOPER or QA from the invitation; there is no client role selector.
3. Open **My Device**, generate an account-bound one-time setup code, and run `scripts/setup-agent.ps1` on that laptop with the host coordinator URL, project ID and a unique device name. See [the existing setup guide](phase12-second-laptop-setup.md) for the exact script arguments and credential ACL handling.
4. Start the agent with `scripts/start-agent.ps1`. Existing development HTTP setup on a trusted private LAN requires its explicit `-AllowInsecureLan` option. A browser login alone does not create a connected worker.
5. Verify My Device shows real enrollment, connection, capacity and contact time. The host can see the same device in Devices/Live Monitoring. The `image.resize.v1` handler remains executed by the local agent with the existing limits and integrity checks.
6. Use My Tasks to accept/reject/start/report progress and submit evidence-backed work. Assigned Workloads shows the member's assigned image batches; My Artifacts provides only authorized files.

## Reconnection and shutdown

Use `scripts/check-connection.ps1` on the member laptop with the actual host coordinator address. Restart the agent with its existing credential file; create a new setup code only if credentials expire or are revoked. WebSocket reconnection and bounded polling recover UI updates. Expired/revoked invitations must be replaced by the host.

```powershell
./scripts/stop-host.ps1
```

Startup does not change Windows Firewall. Review `scripts/firewall-lan.ps1` for explicit Private-profile/LocalSubnet rules. Do not expose these development services to the public internet. Physical second-laptop, firewall and Wi-Fi interruption tests remain distinct from same-host automated agent integration tests.

## Production versus compatibility demonstrations

Browser computation and Network Lab components are stored under `apps/web/src/prototypes` and are absent from production navigation. Their existing fixed-operation backend endpoints/tests remain for compatibility. Enroll real agents for production image workloads; no prototype data is substituted when a coordinator request fails.
