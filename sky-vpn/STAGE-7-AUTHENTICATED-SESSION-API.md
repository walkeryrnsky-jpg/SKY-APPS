# SKY VPN — Stage 7 authenticated session API

## Purpose

The session endpoint now verifies a Supabase access token server-side before it accepts a connection request. It does not issue a WireGuard configuration yet.

## Endpoint

`POST /api/vpn/session`

Required request header:

`Authorization: Bearer <Supabase access token>`

Required content type:

`Content-Type: application/json`

Optional JSON body:

```json
{ "device_label": "My Android phone" }
```

The device label is display metadata only. It is never used as identity or proof of payment.

## Cloudflare Pages environment

Configure these as server-side environment variables (not in Android source code):

- `SUPABASE_URL`: HTTPS URL of the SKY VPN Supabase project.
- `SUPABASE_ANON_KEY`: Supabase publishable/anon key used only to call the Auth user endpoint.

The endpoint calls Supabase Auth `/auth/v1/user` with the supplied bearer token. It does not trust a user ID sent in the request body.

## Expected responses

- `401 AUTHENTICATION_REQUIRED`: no bearer token.
- `401 INVALID_SESSION`: Supabase rejected the token.
- `503 AUTH_NOT_CONFIGURED`: required Cloudflare variables are missing.
- `503 VPN_PROVISIONER_NOT_CONFIGURED`: identity verified, but the gateway provisioning stage is not yet installed.
- `400/413/415`: malformed, oversized, or non-JSON request.

Every response is marked `Cache-Control: no-store`. No private key or tunnel configuration is returned.

## What is deliberately not implemented

A secure production response still requires all of the following:

1. A provisioned and reachable WireGuard gateway.
2. A trusted backend that checks the user's active entitlement and expiry in Postgres.
3. Server-side generation and storage of unique peer keys; private keys must never be committed to Git or returned to another user.
4. A gateway provisioning interface with authenticated, replay-resistant requests.
5. IP allocation, peer revocation, device limits, and gateway-side usage metering.
6. A healthy gateway check before issuing a client configuration.

Do not place a Supabase service-role key or gateway secret in the Android app, public repository, or browser bundle. Payments remain disabled. The only confirmed test package is still K1 = 1 GB for 1 day.

## Test status

This code is committed to the `vpn-test-build` branch. It has not been deployed or exercised against a configured Supabase project. A missing environment configuration must fail closed.
