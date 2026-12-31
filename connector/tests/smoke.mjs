// Talk to a running connector over HTTP the way an MCP client does, and check the answers.
//
//     node connector/tests/smoke.mjs http://127.0.0.1:8787
//     node connector/tests/smoke.mjs https://mcp.chrisbrockllc.com
//
// Works against `wrangler dev`, `serve.py`, or the deployed Worker. Reads nothing and changes
// nothing: every request is one the public would send.
const base = (process.argv[2] || "http://127.0.0.1:8787").replace(/\/+$/, "");
const checks = [];

async function post(message, headers = {}) {
  const response = await fetch(`${base}/mcp`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", ...headers },
    body: JSON.stringify({ jsonrpc: "2.0", ...message }),
  });
  const text = await response.text();
  return { status: response.status, type: response.headers.get("content-type") || "", body: text ? JSON.parse(text) : null };
}

async function check(label, run) {
  let ok = false;
  let detail = "";
  try {
    [ok, detail] = await run();
  } catch (error) {
    detail = String(error);
  }
  checks.push(ok);
  console.log(`${ok ? "ok  " : "FAIL"} ${label}${detail ? `: ${detail}` : ""}`);
}

const version = { "MCP-Protocol-Version": "2025-06-18" };
await check("initialize", async () => {
  const r = await post({ id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {},
    clientInfo: { name: "headcount-smoke", version: "1" } } });
  return [r.status === 200 && r.type.startsWith("application/json") && r.body.result.serverInfo.name === "headcount",
    `${r.status} ${r.body?.result?.protocolVersion}`];
});
await check("notifications/initialized", async () => {
  const r = await post({ method: "notifications/initialized" }, version);
  return [r.status === 202, String(r.status)];
});
await check("tools/list", async () => {
  const r = await post({ id: 2, method: "tools/list" }, version);
  const tools = r.body.result.tools;
  const hints = tools.every((t) => t.annotations.readOnlyHint === true && t.annotations.destructiveHint === false
    && t.annotations.openWorldHint === false);
  return [r.status === 200 && tools.length === 7 && hints, `${tools.length} tools, hints ${hints ? "set" : "missing"}`];
});
const calls = [
  ["calculate_unit_economics", { price: 100, variable_cost: 20, cac: 400, monthly_churn: 0, horizon_months: 12 },
    (s) => s.lifetime_value_within_horizon === 960],
  ["calculate_runway", { cash: 1000, monthly_revenue: 100, monthly_costs: 200, downside_revenue_cut: 0.5 },
    (s) => s.runway_months_plan === 10 && s.runway_months_downside === 6],
  ["calculate_test_sample_size", { baseline: 0.1, relative_lift: 0.1, daily_visitors: 4000 },
    (s) => s.visitors_per_variant === 14751 && s.weeks_to_run === 2],
  ["estimate_three_point", { items: [{ name: "a", optimistic: 1, most_likely: 2, pessimistic: 3 },
    { name: "b", optimistic: 4, most_likely: 5, pessimistic: 12 }] }, (s) => s.expected_total === 8],
  ["calculate_quota_capacity", { target: 6000000, ramped_reps: 6, ramping_reps: 2, quota_per_rep: 1000000,
    expected_attainment: 0.75 }, (s) => s.gap_to_target === 750000],
  ["calculate_queue_staffing", { contacts_per_hour: 200, handle_seconds: 180, answer_within_seconds: 20,
    service_level: 0.8, shrinkage: 0.3, max_occupancy: 1 }, (s) => s.people_working_at_once === 14],
  ["find_headcount_department", { question: "set sales quotas and territories" },
    (s) => s.matches[0].department === "revenue"],
];
let id = 10;
for (const [name, args, test] of calls) {
  await check(`tools/call ${name}`, async () => {
    const r = await post({ id: id++, method: "tools/call", params: { name, arguments: args } }, version);
    return [r.status === 200 && r.body.result.isError === false && test(r.body.result.structuredContent), String(r.status)];
  });
}
await check("bad input is a tool error", async () => {
  const r = await post({ id: 90, method: "tools/call", params: { name: "calculate_runway", arguments: { cash: -1 } } }, version);
  return [r.status === 200 && r.body.result.isError === true, r.body?.result?.content?.[0]?.text || ""];
});
await check("GET /mcp is refused", async () => {
  const r = await fetch(`${base}/mcp`);
  return [r.status === 405, String(r.status)];
});

const failed = checks.filter((ok) => !ok).length;
console.log(`\nsmoke: ${checks.length} checks against ${base}, ${failed} problems`);
process.exit(failed ? 1 : 0);
