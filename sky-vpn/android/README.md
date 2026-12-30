# SKY VPN Android client

This is the native Android client foundation for SKY VPN.

## Current state

- Kotlin Android application shell with a mobile-friendly vertically scrollable home screen so diagnostics and controls remain reachable on smaller phones.
- Gateway availability panel clearly reports the Western Zambia / Kalabo test target as not configured; it does not offer fake server choices or claim a tunnel is connected. Airtel and MTN are planned for local field checks, followed by wider Zambia coverage testing.
- Android can request the read-only `/api/gateways` registry using a build-time HTTPS API base URL. The URL is supplied with Gradle property `SKY_VPN_API_BASE_URL`; when omitted, the app clearly reports that the endpoint is not configured.
- Registry health is informational only; it does not provision peers or establish a WireGuard tunnel.
- Free, read-only network diagnostics that automatically identify mobile data, Wi-Fi, Ethernet, connectivity validation, and whether Android reports the active connection as metered.
- No bundle balance, SIM subscription, or mobile-data plan details are requested or read.
- A lightweight five-request HTTPS baseline test reports success rate and response-time range without downloading large test files or reading bundle balances. It is a Cloudflare endpoint check, not a VPN throughput measurement.
- Official WireGuard Android tunnel library is included.
- `WireGuardTunnelController` parses a server-issued WireGuard configuration and asks the official userspace backend to connect or disconnect.
- Android VPN consent must be granted before connecting.

- A pure `GatewaySelector` policy ranks only registry candidates marked online and only when at least three valid latency samples are supplied. It uses median latency, rejects invalid/out-of-range samples, and returns an explicit unavailable reason instead of guessing. This is selection logic only: live per-gateway probing and UI integration wait until the registry can safely provide probe targets and a real gateway exists.
- Payments remain disabled.
- No production gateway, authenticated config endpoint, or usage enforcement is connected yet.

## Security requirements

- A WireGuard config contains a client private key. Fetch it only after user authentication over HTTPS.
- Never hardcode, commit, log, or send private keys to analytics.
- Never connect using a sample or fabricated configuration.
- The backend must create unique client keys/peers, enforce entitlement and expiry, and meter usage on the gateway. Do not trust usage totals reported only by the Android client.
- The controller is an integration layer; it does not provision servers or issue credentials.

## Build requirements

- Android Gradle Plugin 8.7.3
- Kotlin 2.0.21
- JDK 17
- Android SDK 35
- Minimum Android API 26

The official WireGuard tunnel library is consumed from Maven Central. Upstream documents embedding and Java desugaring:
https://github.com/WireGuard/wireguard-android#embedding

## Not yet tested

No APK has been built or run on a physical phone in this workspace. Before a field test in Kalabo, connect the authenticated config API to a provisioned gateway, build and install a debug APK, then test separately on Airtel and MTN. Do not advertise a live VPN until routing, DNS, IPv4/IPv6 leak protection, reconnect behavior, and gateway accounting have passed.

## Configure the API address for an Android build
Pass the deployed SKY VPN Pages base URL as a Gradle property named `SKY_VPN_API_BASE_URL` (HTTPS only). Do not put secrets in this property. If the property is omitted, the app remains safe and reports that the registry endpoint is not configured. The API domain must be confirmed from the actual Cloudflare Pages deployment before setting it.
