# SKY VPN — Cloudflare Pages deployment

## Current deployment method
The Pages Git integration endpoint returned a Cloudflare-side error while attempting to connect the GitHub repository. To avoid blocking deployment on that integration, this project uses GitHub Actions with the official `cloudflare/wrangler-action@v4` to deploy the existing Pages Direct Upload project.

Workflow:
`.github/workflows/deploy-sky-vpn-pages.yml`

Target:
- Cloudflare Pages project: `sky-vpn-test`
- Branch: `vpn-test-build`
- Deploy directory: `sky-vpn/`
- Public site: `https://sky-vpn-test.pages.dev`

The workflow deploys the full `sky-vpn/` directory so Wrangler can package the `functions/` Pages Functions alongside the static site. A dashboard-only Direct Upload does not deploy Pages Functions.

## One-time GitHub setup — required before automatic deployment
In GitHub, open the repository:
`https://github.com/walkeryrnsky-jpg/SKY-APPS`

Go to **Settings → Secrets and variables → Actions → New repository secret** and add:

1. `CLOUDFLARE_ACCOUNT_ID` — the Cloudflare account ID.
2. `CLOUDFLARE_API_TOKEN` — create a scoped Cloudflare API token with **Account → Cloudflare Pages → Edit** permission for the SKY VPN account.

Do not paste the API token into chat, source files, commits, or the Android app. Store it only as the GitHub Actions secret.

After adding both secrets, use **Actions → Deploy SKY VPN to Cloudflare Pages → Run workflow** on branch `vpn-test-build`, or push a new commit touching `sky-vpn/**`.

## Server-side Pages environment variables
After the first Functions deployment, configure the following on the Cloudflare Pages project for both Production and Preview as appropriate:

- `SUPABASE_URL` = `https://ioolwrukacxerdrqpgle.supabase.co`
- `SUPABASE_PUBLISHABLE_KEY` = the SKY-VPN project's publishable key. This is the public/publishable key, not the service-role key.

Only after reviewing the gateway ingestion and command endpoints and creating the gateway HMAC secret should these be configured:
- `SUPABASE_SERVICE_ROLE_KEY` (secret)
- `SKY_GATEWAY_ID` = the provisioned gateway UUID
- `SKY_GATEWAY_HMAC_SECRET` (secret)

Never place service-role or HMAC secrets in GitHub source, HTML, browser JavaScript or Android code. The first two variables are enough for authenticated sign-in verification; they do not enable VPN provisioning.

## Expected checks after deployment
- `GET /api/health` reports the control API is online but tunnel is not ready.
- `GET /api/plans` lists only the confirmed K1 = 1 GB for 1 day rule.
- `POST /api/vpn/session` fails closed until entitlement checks and gateway provisioning are ready.
- Gateway endpoints remain unavailable until their server-side secrets are set.
- Payments remain disabled.

A successful Pages deployment proves only that the portal and API functions are hosted. It does not prove a WireGuard tunnel exists or that VPN traffic is routed.
