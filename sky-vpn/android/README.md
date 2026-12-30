# SKY VPN Android client — Stage 5 foundation

This folder starts the native Android client. It is deliberately a safe test shell: it can request Android VPN permission and display honest gateway status, but it does not establish a tunnel until the authenticated control plane and WireGuard gateway are ready.

## Build
Open this folder as an Android Studio project. Use a current stable Android Gradle Plugin and Kotlin version compatible with your Android Studio installation. The project targets Android 8.0+ (API 26+).

## Current behavior
- SKY VPN branded Android app shell.
- Android VPN permission consent flow.
- Test-mode messaging and connection status.
- No payment collection.
- No fake "connected" state.
- No hardcoded server or private keys.

## Not implemented yet
A production tunnel requires adding the maintained WireGuard Android tunnel library, retrieving a per-device configuration from an authenticated backend, validating the signed/authorized entitlement, and securely applying/revoking the tunnel. Never embed server private keys or service-role credentials in the APK.

## Next integration gates
1. Provision a VPS gateway and verify WireGuard from Kalabo on Airtel and MTN.
2. Build authenticated peer provisioning API and device registration.
3. Add the WireGuard tunnel library and secure configuration lifecycle.
4. Add gateway-side byte accounting and enforce quota/expiry.
5. Test reconnect, roaming, DNS, IPv4/IPv6 leak protection and battery use.
