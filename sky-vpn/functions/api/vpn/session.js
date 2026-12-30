/**
 * SKY VPN authenticated session boundary.
 *
 * This endpoint deliberately does not issue WireGuard credentials yet.
 * It verifies the caller with Supabase Auth, then fails closed until a
 * trusted gateway provisioner and entitlement lookup are configured.
 *
 * Required Cloudflare Pages environment variables:
 *   SUPABASE_URL
 *   SUPABASE_PUBLISHABLE_KEY (preferred) or SUPABASE_ANON_KEY (legacy)
 *
 * Do not put the Supabase service-role key or gateway private credentials here
 * until a reviewed server-side provisioning implementation is added.
 */
const JSON_HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store, no-cache, must-revalidate",
  "Pragma": "no-cache",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer"
};

function reply(status, payload) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: JSON_HEADERS
  });
}

function getBearerToken(request) {
  const header = request.headers.get("Authorization") || "";
  const match = /^Bearer ([A-Za-z0-9._~+/-]+=*)$/i.exec(header);
  return match ? match[1] : null;
}

async function authenticateWithSupabase(token, env) {
  const apiKey = env.SUPABASE_PUBLISHABLE_KEY || env.SUPABASE_ANON_KEY;
  if (!env.SUPABASE_URL || !apiKey) {
    return { ok: false, unavailable: true };
  }

  let base;
  try {
    base = new URL(env.SUPABASE_URL);
    if (base.protocol !== "https:") return { ok: false, unavailable: true };
  } catch {
    return { ok: false, unavailable: true };
  }

  const response = await fetch(new URL("/auth/v1/user", base), {
    method: "GET",
    headers: {
      "apikey": apiKey,
      "Authorization": `Bearer ${token}`,
      "Accept": "application/json"
    },
    signal: AbortSignal.timeout(8000)
  });

  if (response.status === 401 || response.status === 403) {
    return { ok: false, unauthorized: true };
  }
  if (!response.ok) return { ok: false, unavailable: true };

  const user = await response.json();
  if (!user || typeof user.id !== "string" || !user.id) {
    return { ok: false, unauthorized: true };
  }
  return { ok: true, userId: user.id };
}

export async function onRequestPost({ request, env }) {
  const token = getBearerToken(request);
  if (!token) {
    return reply(401, {
      ok: false,
      code: "AUTHENTICATION_REQUIRED",
      message: "Sign in to SKY VPN before requesting a connection."
    });
  }

  let auth;
  try {
    auth = await authenticateWithSupabase(token, env);
  } catch {
    return reply(503, {
      ok: false,
      code: "AUTH_SERVICE_UNAVAILABLE",
      message: "Secure sign-in verification is temporarily unavailable."
    });
  }

  if (auth.unavailable) {
    return reply(503, {
      ok: false,
      code: "AUTH_NOT_CONFIGURED",
      message: "SKY VPN sign-in verification has not been configured."
    });
  }
  if (!auth.ok) {
    return reply(auth.unauthorized ? 401 : 503, {
      ok: false,
      code: auth.unauthorized ? "INVALID_SESSION" : "AUTH_SERVICE_UNAVAILABLE",
      message: auth.unauthorized
        ? "Your sign-in session is invalid or expired. Please sign in again."
        : "Secure sign-in verification is temporarily unavailable."
    });
  }

  // Parse and validate a small optional device label. It is not trusted as
  // an identity, entitlement, quota, gateway choice, or peer configuration.
  const contentType = request.headers.get("Content-Type") || "";
  if (!contentType.toLowerCase().includes("application/json")) {
    return reply(415, {
      ok: false,
      code: "JSON_REQUIRED",
      message: "Send the device details as JSON."
    });
  }

  let body;
  try {
    const raw = await request.text();
    if (raw.length > 2048) {
      return reply(413, {
        ok: false,
        code: "REQUEST_TOO_LARGE",
        message: "The connection request is too large."
      });
    }
    body = raw ? JSON.parse(raw) : {};
  } catch {
    return reply(400, {
      ok: false,
      code: "INVALID_REQUEST",
      message: "The connection request is not valid JSON."
    });
  }

  const label = typeof body.device_label === "string"
    ? body.device_label.trim().replace(/[\u0000-\u001f\u007f]/g, "").slice(0, 48)
    : "Android device";

  // Stage 7 establishes authenticated identity only. It intentionally does
  // not fabricate a session or expose any key until entitlement checks,
  // server-side peer creation, and gateway health checks are implemented.
  return reply(503, {
    ok: false,
    code: "VPN_PROVISIONER_NOT_CONFIGURED",
    authenticated: true,
    device_label: label || "Android device",
    message: "Your account was verified, but SKY VPN connection provisioning is not ready yet. No tunnel has been created."
  });
}

export async function onRequestOptions() {
  return new Response(null, {
    status: 204,
    headers: {
      "Allow": "POST, OPTIONS",
      "Cache-Control": "no-store"
    }
  });
}
