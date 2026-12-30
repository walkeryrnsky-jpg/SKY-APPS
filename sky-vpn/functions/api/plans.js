/**
 * SKY VPN test catalogue.
 * Only the K1 offer has a clearly confirmed data and duration rule so far.
 * Do not infer the remaining K2-K100 terms or activate paid service here.
 */
const plans = [
  { amount_zmw: 1, data_gb: 1, duration_days: 1, status: "confirmed_test_rule" }
];

export async function onRequestGet() {
  return Response.json({
    currency: "ZMW",
    mode: "test",
    payments_enabled: false,
    note: "Only confirmed package rules are listed. Other K2-K100 offers need explicit terms before activation.",
    plans
  }, {
    headers: {
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*"
    }
  });
}
