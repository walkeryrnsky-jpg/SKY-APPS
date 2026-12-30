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
function hex(buffer) {
  return Array.from(new Uint8Array(buffer), b => b.toString(16).padStart(2, "0")).join("");
}
async function sign(secret, message) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(message)));
}
function equal(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
async function backend(env, path, init = {}) {
  const base = new URL(env.SUPABASE_URL);
  if (base.protocol !== "https:") throw new Error("HTTPS backend required");
  return fetch(new URL(path, base), {
    ...init,
    headers: {
      "apikey": env.SUPABASE_SERVICE_ROLE_KEY,
      "Authorization": "Bearer " + env.SUPABASE_SERVICE_ROLE_KEY,
      "Content-Type": "application/json",
      ...(init.headers || {})
    },
    signal: AbortSignal.timeout(10000)
  });
}

export async function onRequestPost({ request, env }) {
  if (!env.SKY_GATEWAY_ID || !env.SKY_GATEWAY_HMAC_SECRET ||
      !env.SUPABASE_URL || !env.SUPABASE_SERVICE_ROLE_KEY) {
    return reply(503, { ok: false, code: "GATEWAY_COMMANDS_NOT_CONFIGURED" });
  }
  const gatewayId = request.headers.get("X-SKY-Gateway-ID") || "";
  const timestamp = request.headers.get("X-SKY-Timestamp") || "";
  const signature = request.headers.get("X-SKY-Signature") || "";
  if (gatewayId !== env.SKY_GATEWAY_ID || !/^\d{10}$/.test(timestamp) ||
      !/^[a-f0-9]{64}$/.test(signature)) {
    return reply(401, { ok: false, code: "GATEWAY_AUTH_FAILED" });
  }
  if (Math.abs(Math.floor(Date.now() / 1000) - Number(timestamp)) > 300) {
    return reply(401, { ok: false, code: "GATEWAY_TIMESTAMP_EXPIRED" });
  }
  if (!(request.headers.get("Content-Type") || "").toLowerCase().includes("application/json")) {
    return reply(415, { ok: false, code: "JSON_REQUIRED" });
  }
  const raw = await request.text();
  if (!raw || raw.length > 2048) return reply(413, { ok: false, code: "INVALID_BODY_SIZE" });
  const expected = await sign(env.SKY_GATEWAY_HMAC_SECRET, timestamp + "\n" + raw);
  if (!equal(signature, expected)) return reply(401, { ok: false, code: "GATEWAY_SIGNATURE_INVALID" });

  let body;
  try { body = JSON.parse(raw); }
  catch { return reply(400, { ok: false, code: "INVALID_JSON" }); }

  try {
    if (body.action === "poll") {
      const selected = await backend(env,
        "/rest/v1/sky_vpn_gateway_commands?gateway_id=eq." + encodeURIComponent(gatewayId) +
        "&status=eq.pending&command_type=eq.revoke_peer&select=id,device_id,command_type,reason,created_at&order=created_at.asc&limit=20",
        { method: "GET" });
      if (!selected.ok) return reply(503, { ok: false, code: "COMMAND_STORE_UNAVAILABLE" });
      const commands = await selected.json();
      if (!Array.isArray(commands)) return reply(502, { ok: false, code: "INVALID_COMMAND_STORE_RESPONSE" });
      const claimed = [];
      for (const command of commands) {
        if (!isUuid(command.id) || !isUuid(command.device_id) || command.command_type !== "revoke_peer") continue;
        const claim = await backend(env,
          "/rest/v1/sky_vpn_gateway_commands?id=eq." + encodeURIComponent(command.id) +
          "&gateway_id=eq." + encodeURIComponent(gatewayId) + "&status=eq.pending&select=id",
          { method: "PATCH", headers: { "Prefer": "return=representation" },
            body: JSON.stringify({ status: "processing" }) });
        if (!claim.ok) return reply(503, { ok: false, code: "COMMAND_CLAIM_FAILED" });
        const rows = await claim.json();
        if (Array.isArray(rows) && rows.length === 1) {
          claimed.push({ id: command.id, device_id: command.device_id,
            command_type: command.command_type, reason: command.reason });
        }
      }
      return reply(200, { ok: true, commands: claimed });
    }

    if (body.action === "complete" || body.action === "retry") {
      if (!isUuid(body.command_id)) return reply(400, { ok: false, code: "INVALID_COMMAND_ID" });
      const status = body.action === "complete" ? "completed" : "pending";
      const patch = await backend(env,
        "/rest/v1/sky_vpn_gateway_commands?id=eq." + encodeURIComponent(body.command_id) +
        "&gateway_id=eq." + encodeURIComponent(gatewayId) + "&status=eq.processing&select=id,status",
        { method: "PATCH", headers: { "Prefer": "return=representation" },
          body: JSON.stringify({ status, completed_at: status === "completed" ? new Date().toISOString() : null }) });
      if (!patch.ok) return reply(503, { ok: false, code: "COMMAND_UPDATE_FAILED" });
      const rows = await patch.json();
      if (!Array.isArray(rows) || rows.length !== 1) return reply(409, { ok: false, code: "COMMAND_NOT_CLAIMED" });
      return reply(200, { ok: true, status });
    }

    return reply(400, { ok: false, code: "UNKNOWN_COMMAND_ACTION" });
  } catch {
    return reply(503, { ok: false, code: "COMMAND_BACKEND_UNAVAILABLE" });
  }
}

export async function onRequestOptions() {
  return new Response(null, { status: 204, headers: { "Allow": "POST, OPTIONS", "Cache-Control": "no-store" } });
}
