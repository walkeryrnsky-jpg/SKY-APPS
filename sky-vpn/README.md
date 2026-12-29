# SKY VPN — Test Lab

This is a prototype for the SKY VPN service. It is intentionally isolated from live payments.

## Current scope
- Mobile-friendly test portal
- Local-only test profile (browser storage)
- Package simulator: K1–K100 where price = GB = days
- Simulated quota consumption and expiry display
- Explicit demo-only connection check

## Important
This prototype does **not** create a VPN tunnel, route device traffic, or meter real network traffic. Those require a separately provisioned VPN gateway/server with authorized upstream connectivity and a native Android VPN client using Android's VPN APIs. No payment credentials or real customer data belong in this test build.

## Run
Serve this folder as a static website. Payments are disabled.
