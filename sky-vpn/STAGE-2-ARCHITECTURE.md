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
- GET /api/gateways (returns no available gateways until the operator configures `SKY_VPN_GATEWAY_CODE` and an HTTPS `SKY_VPN_GATEWAY_HEALTH_URL` in Cloudflare Pages)
- GET /api/plans
- POST /api/vpn/session (expected 503 until gateway integration)


## Zambia-wide access and Kalabo validation
- The first gateway must use a public endpoint reachable from across Zambia; it must not be restricted to Lusaka.
- Kalabo is the primary field-test location supplied by the project owner. Test from Kalabo on Airtel and MTN before claiming nationwide performance.
- Johannesburg is only a candidate gateway location, not a confirmed best route. Compare latency, packet loss, throughput, and evening congestion from Kalabo against other available hosting locations before selecting production.
- Design the control plane so additional regional gateways can be added later and users can be assigned to the healthiest reachable gateway.
- A single gateway can be reachable nationwide, but actual speed and reliability depend on each carrier's backhaul and routing. Do not promise identical speed everywhere.

## Gateway health registry (test foundation)
- `GET /api/gateways` is a read-only endpoint. It never returns WireGuard keys or secrets.
- With no gateway environment variables, it explicitly returns `not_configured` and an empty gateway list.
- When configured, it checks the operator-supplied HTTPS health URL with a four-second timeout. The upstream must return JSON with `status: "online"` and `wireguard_ready: true` before the gateway is marked available.
- A successful health response is not proof that client provisioning, DNS, routing, IPv6 leak protection, quota enforcement, or carrier performance work. Those require separate end-to-end tests.
- Do not set these environment variables until a real gateway health endpoint exists and has been secured. No gateway is currently configured.
