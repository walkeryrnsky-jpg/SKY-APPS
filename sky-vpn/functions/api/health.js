/**
 * SKY VPN control-plane health endpoint.
 * This endpoint deliberately does not claim that a VPN tunnel is online.
 * The WireGuard gateway must be provisioned and configured separately.
 */
export async function onRequestGet() {
  return Response.json({
    service: "SKY VPN control plane",
    status: "online",
    mode: "test",
    payments: "disabled",
    vpn_gateway: "not_configured",
    tunnel_ready: false,
    message: "Website API is reachable. A real VPN gateway has not been connected yet."
  }, {
    headers: {
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*"
    }
  });
}
