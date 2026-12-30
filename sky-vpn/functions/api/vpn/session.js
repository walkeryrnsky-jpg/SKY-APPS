/**
 * Safe placeholder for future VPN session provisioning.
 * No keys are generated and no tunnel is represented as connected until
 * a real, authenticated WireGuard gateway and usage meter are integrated.
 */
export async function onRequestPost() {
  return Response.json({
    ok: false,
    code: "VPN_GATEWAY_NOT_CONFIGURED",
    message: "SKY VPN is in test mode. Real VPN connections are not available yet."
  }, {
    status: 503,
    headers: {
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*"
    }
  });
}
