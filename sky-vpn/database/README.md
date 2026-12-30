# SKY VPN Stage 4 — account and quota data model

This migration defines the backend data model for user profiles, gateways, package entitlements, Android devices and gateway usage events.

## Safety model
- Row Level Security is enabled on every table.
- Customers can read only their own profile, entitlements, devices and usage.
- Customers cannot create or modify entitlements, gateway records, device peers or usage counters from the client.
- Privileged operations belong in a trusted server-side control plane.
- No payment details or real payment integrations are included.
- This migration is committed for review; it has not been applied to a Supabase project.

## Package policy
Only the confirmed test rule K1 = 1 GB for 1 day is established at this stage. The schema supports amounts K1-K100, but this does not define or activate the other package terms.

## Usage accounting
The WireGuard gateway must report monotonically increasing byte counters to a trusted ingestion service. The server must calculate deltas, reject stale/replayed counters, enforce quota and expiry, and revoke peers when a package is exhausted or expires. Do not trust usage values submitted by the Android client.

## Kalabo / nationwide
Gateway selection is not restricted to Lusaka. Record each gateway's measured health and validate routing from Kalabo on Airtel and MTN before production.
