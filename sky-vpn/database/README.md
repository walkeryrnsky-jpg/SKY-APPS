# SKY VPN database — account, entitlement and usage model

## Stage 4 foundation
The initial schema defines user profiles, gateways, package entitlements, Android devices and usage events. Row Level Security is enabled. Customers can read only their own records; privileged writes belong to a trusted server-side control plane.

## Stage 9 usage accounting
Migration `002_usage_accounting.sql` adds:
- A one-to-one device-to-entitlement link.
- A per-device cumulative counter cursor and strictly increasing gateway sequence.
- Unique gateway event IDs and device/sequence pairs to prevent duplicate or replayed snapshots.
- An atomic database routine that calculates byte deltas, records usage, caps displayed entitlement usage at its quota, marks an active entitlement exhausted/expired, and queues a peer-revocation command.
- A private command outbox for a separate gateway worker.

The routine uses `SECURITY INVOKER` and is executable only by `service_role`. The trusted ingestion service must authenticate the gateway before calling it. Never expose the service-role key or gateway authentication secret to Android, browser JavaScript, or GitHub.

## Important enforcement boundary
The SQL routine does not receive HTTP requests, authenticate a gateway by itself, poll WireGuard, or disconnect a peer. A separate authenticated ingestion service and gateway worker still need to be built and deployed. Until that worker consumes revoke commands, quota exhaustion is recorded but an already connected tunnel may remain active.

The gateway must report monotonically increasing cumulative RX/TX byte counters with a persistent sequence. If counters reset or decrease, ingestion rejects the snapshot rather than undercounting. Usage events preserve the observed delta, including a final delta larger than the remaining quota; the entitlement's displayed `used_bytes` is capped at `quota_bytes`.

## Package policy
Only K1 = 1 GB for 1 day is confirmed. Other K1–K100 package terms remain undefined and must not be activated.

## Deployment status
These migrations are repository files for review. They have not been applied to Supabase. No VPS, gateway agent, ingestion endpoint, live tunnel, or payment integration is deployed by this stage.

## Kalabo / nationwide test gate
Gateway choice must be based on actual latency, packet loss and throughput tests from Kalabo on Airtel and MTN—not on a Lusaka-only assumption. Validate DNS, IPv4/IPv6 leak protection, handshake, reconnect, quota enforcement and revocation before customer release.
