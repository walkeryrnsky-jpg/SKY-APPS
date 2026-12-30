# SKY VPN — Stage 2 control-plane foundation

## Current state
- Cloudflare Pages website remains in test mode.
- Payments remain disabled.
- Health endpoint reports website/API availability separately from VPN gateway availability.
- The package endpoint publishes only the one confirmed rule: K1 = 1 GB for 1 day.
- Session provisioning safely returns 503 until a real gateway is connected.

## Required production architecture
1. Android client using the Android VPNService API and a maintained WireGuard implementation.
2. A dedicated Linux gateway/VPS with a public IP, WireGuard, firewall rules, IPv4/IPv6 forwarding, and adequate bandwidth.
3. An authenticated control plane to issue and revoke per-user WireGuard peer configurations.
4. A trusted usage meter at the gateway to account for actual bytes transferred and enforce data caps.
5. A database for accounts, package entitlements, device peers, usage counters, expiry, and audit events.
6. Payment verification only after the test flow is proven; never trust screenshots or client-side payment claims.

## Important
Cloudflare Pages hosts the web portal and API endpoints; it does not carry users' VPN traffic. A real gateway and bandwidth provider are required. Do not deploy private keys or gateway credentials in this repository or browser code.

## Test endpoints
- GET /api/health
- GET /api/plans
- POST /api/vpn/session (expected 503 until gateway integration)


## Zambia-wide access and Kalabo validation
- The first gateway must use a public endpoint reachable from across Zambia; it must not be restricted to Lusaka.
- Kalabo is the primary field-test location supplied by the project owner. Test from Kalabo on Airtel and MTN before claiming nationwide performance.
- Johannesburg is only a candidate gateway location, not a confirmed best route. Compare latency, packet loss, throughput, and evening congestion from Kalabo against other available hosting locations before selecting production.
- Design the control plane so additional regional gateways can be added later and users can be assigned to the healthiest reachable gateway.
- A single gateway can be reachable nationwide, but actual speed and reliability depend on each carrier's backhaul and routing. Do not promise identical speed everywhere.
