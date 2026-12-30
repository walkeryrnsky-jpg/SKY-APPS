/**
 * Public, read-only gateway readiness endpoint.
 *
 * A gateway is only listed as available when an operator configures the
 * HTTPS health URL and code as Cloudflare Pages environment variables.
 * This endpoint never returns WireGuard keys, private addresses or secrets.
 */
export async function onRequestGet({ env }) {
  const code = env.SKY_VPN_GATEWAY_CODE;
  const healthUrl = env.SKY_VPN_GATEWAY_HEALTH_URL;

  if (!code || !healthUrl) {
    return Response.json({
      mode: "test",
      gateways: [],
      available_count: 0,
      status: "not_configured",
      message: "No VPN gateway has been configured yet."
    }, {
      headers: {
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*"
      }
    });
  }

  let parsed;
  try {
    parsed = new URL(healthUrl);
  } catch {
    return Response.json({
      mode: "test",
      gateways: [],
      available_count: 0,
      status: "configuration_error",
      message: "Gateway health URL is invalid."
    }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }

  if (parsed.protocol !== "https:") {
    return Response.json({
      mode: "test",
      gateways: [],
      available_count: 0,
      status: "configuration_error",
      message: "Gateway health checks must use HTTPS."
    }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }

  try {
    const response = await fetch(parsed.toString(), {
      method: "GET",
      headers: { "Accept": "application/json" },
      signal: AbortSignal.timeout(4000),
      redirect: "error"
    });
    if (!response.ok) throw new Error("health_check_failed");
    const payload = await response.json();
    if (payload.status !== "online" || payload.wireguard_ready !== true) {
      throw new Error("gateway_not_ready");
    }

    return Response.json({
      mode: "test",
      gateways: [{
        code,
        region: "Western Zambia",
        country: "ZM",
        status: "available"
      }],
      available_count: 1,
      status: "available",
      message: "Gateway health check passed. Tunnel provisioning must still be verified separately."
    }, {
      headers: {
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*"
      }
    });
  } catch {
    return Response.json({
      mode: "test",
      gateways: [{
        code,
        region: "Western Zambia",
        country: "ZM",
        status: "unavailable"
      }],
      available_count: 0,
      status: "unavailable",
      message: "The configured gateway did not pass its health check."
    }, {
      status: 503,
      headers: { "Cache-Control": "no-store", "Access-Control-Allow-Origin": "*" }
    });
  }
}
