const HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff"
};

function reply(status, body) {
  return new Response(JSON.stringify(body), { status, headers: HEADERS });
}

function isUuid(value) {
  return typeof value === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

function toHex(buffer) {
  return Array.from(new Uint8Array(buffer), b => b.toString(16).padStart(2, "0")).join("");
}

async function hmacHex(secret, message) {
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]
  );
  return toHex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(message)));
}

function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

export async function onRequestPost({ request, env }) {
  if (!env.SKY_GATEWAY_ID || !env.SKY_GATEWAY_HMAC_SECRET ||
      !env.SUPABASE_URL || !env.SUPABASE_SERVICE_ROLE_KEY) {
    return reply(503, { ok: false, code: "GATEWAY_INGESTION_NOT_CONFIGURED" });
  }

  const gatewayId = request.headers.get("X-SKY-Gateway-ID") || "";
  const timestamp = request.headers.get("X-SKY-Timestamp") || "";
  const signature = request.headers.get("X-SKY-Signature") || "";
  if (gatewayId !== env.SKY_GATEWAY_ID || !/^\d{10}$/.test(timestamp) || !/^[a-f0-9]{64}$/.test(signature)) {
    return reply(401, { ok: false, code: "GATEWAY_AUTH_FAILED" });
  }

  const now = Math.floor(Date.now() / 1000);
  if (Math.abs(now - Number(timestamp)) > 300) {
    return reply(401, { ok: false, code: "GATEWAY_TIMESTAMP_EXPIRED" });
  }

  const contentType = request.headers.get("Content-Type") || "";
  if (!contentType.toLowerCase().includes("application/json")) {
    return reply(415, { ok: false, code: "JSON_REQUIRED" });
  }

  const raw = await request.text();
  if (!raw || raw.length > 4096) return reply(413, { ok: false, code: "INVALID_BODY_SIZE" });

  const expected = await hmacHex(env.SKY_GATEWAY_HMAC_SECRET, timestamp + "\n" + raw);
  if (!safeEqual(signature, expected)) {
    return reply(401, { ok: false, code: "GATEWAY_SIGNATURE_INVALID" });
  }

  let event;
  try { event = JSON.parse(raw); }
  catch { return reply(400, { ok: false, code: "INVALID_JSON" }); }

  if (!isUuid(event.event_id) || !isUuid(event.device_id) ||
      !Number.isSafeInteger(event.sequence) || event.sequence < 1 ||
      !Number.isSafeInteger(event.rx_total_bytes) || event.rx_total_bytes < 0 ||
      !Number.isSafeInteger(event.tx_total_bytes) || event.tx_total_bytes < 0 ||
      typeof event.observed_at !== "string" || !Number.isFinite(Date.parse(event.observed_at))) {
    return reply(400, { ok: false, code: "INVALID_USAGE_EVENT" });
  }

  let supabase;
  try { supabase = new URL(env.SUPABASE_URL); }
  catch { return reply(503, { ok: false, code: "BACKEND_NOT_CONFIGURED" }); }
  if (supabase.protocol !== "https:") return reply(503, { ok: false, code: "BACKEND_NOT_CONFIGURED" });

  let upstream;
  try {
    upstream = await fetch(new URL("/rest/v1/rpc/sky_vpn_record_gateway_usage", supabase), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "apikey": env.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": "Bearer " + env.SUPABASE_SERVICE_ROLE_KEY
      },
      body: JSON.stringify({
        p_event_id: event.event_id,
        p_gateway_id: gatewayId,
        p_device_id: event.device_id,
        p_sequence: event.sequence,
        p_rx_total_bytes: event.rx_total_bytes,
        p_tx_total_bytes: event.tx_total_bytes,
        p_observed_at: event.observed_at
      }),
      signal: AbortSignal.timeout(10000)
    });
  } catch {
    return reply(503, { ok: false, code: "USAGE_BACKEND_UNAVAILABLE" });
  }

  const responseText = await upstream.text();
  if (!upstream.ok) {
    // Do not leak Supabase error details or privileged response content.
    return reply(upstream.status === 401 || upstream.status === 403 ? 503 : 409, {
      ok: false, code: "USAGE_RECORD_REJECTED"
    });
  }

  let result;
  try { result = JSON.parse(responseText); }
  catch { return reply(502, { ok: false, code: "USAGE_BACKEND_BAD_RESPONSE" }); }
  const row = Array.isArray(result) ? result[0] : result;
  if (!row || typeof row.accepted !== "boolean" || typeof row.duplicate !== "boolean") {
    return reply(502, { ok: false, code: "USAGE_BACKEND_BAD_RESPONSE" });
  }

  return reply(200, {
    ok: true,
    accepted: row.accepted,
    duplicate: row.duplicate,
    entitlement_status: row.entitlement_status || null,
    revoke_queued: row.revoke_queued === true
  });
}

export async function onRequestOptions() {
  return new Response(null, { status: 204, headers: { "Allow": "POST, OPTIONS", "Cache-Control": "no-store" } });
}
