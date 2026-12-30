# SKY VPN deployment trigger

This file records the deployment workflow trigger for the `vpn-test-build` branch.

The GitHub Actions workflow `.github/workflows/deploy-sky-vpn-pages.yml` deploys this folder to the `sky-vpn-test` Cloudflare Pages project whenever files under `sky-vpn/` change.

A successful workflow run confirms deployment of the Pages site and Functions. It does not provision a VPN gateway or activate a live VPN tunnel.
