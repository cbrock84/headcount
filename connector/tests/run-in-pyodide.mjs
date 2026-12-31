// Run the connector under Pyodide, the Python that Cloudflare Workers runs, from Node.
//
//     npm install --no-save pyodide && node connector/tests/run-in-pyodide.mjs
//
// The Workers runtime itself needs Cloudflare's Pyodide bundle, downloaded on first start. Where
// that download is not possible, this is the nearest check: the same interpreter compiled to
// WebAssembly, running the test suite and then entry.py against a request built in JavaScript, so
// the calls into the request object cross the same Python-to-JavaScript boundary they cross in a
// Worker. The `workers` module is a stand-in; Cloudflare supplies the real one.
//
// Not run by check-all.sh: it downloads Pyodide from npm, and every other check is offline.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const connector = join(dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(join(process.cwd(), "noop.js"));
const { loadPyodide } = require("pyodide");

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (name === "__pycache__") return [];
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const pyodide = await loadPyodide();
const root = "/home/pyodide/connector";
for (const path of files(connector)) {
  const target = join(root, relative(connector, path));
  pyodide.FS.mkdirTree(dirname(target));
  pyodide.FS.writeFile(target, readFileSync(path));
}
console.log(`Pyodide ${pyodide.version}, Python ${pyodide.runPython("import sys; sys.version.split()[0]")}`);

// 1. The test suite, less two things Pyodide in Node cannot do: start a local HTTP server (threads
//    and sockets; that class tests serve.py, not the Worker) and block on a coroutine with
//    asyncio.run (no stack switching in Node). Step 2 covers entry.py instead.
const suite = pyodide.runPython(`
import os, sys, unittest
os.chdir("${root}")
sys.path[:0] = ["${root}/src", "${root}", "${root}/tests"]
import test_connector
loader = unittest.TestLoader()
tests = unittest.TestSuite()
for case in unittest.defaultTestLoader.loadTestsFromModule(test_connector):
    for test in case:
        # The Worker tests that call entry.py through asyncio.run; step 2 makes the same requests.
        awaits = {"test_entry_point", "test_domain_check_token_comes_from_the_worker_variable"}
        if type(test).__name__ != "OverHttp" and test.id().split(".")[-1] not in awaits:
            tests.addTest(test)
result = unittest.TextTestRunner(verbosity=1).run(tests)
f"{result.testsRun} {len(result.failures) + len(result.errors)}"
`);
const [ran, broken] = suite.split(" ").map(Number);

// 2. entry.py with a request object made in JavaScript.
pyodide.runPython(`
import sys, types
class Response:
    def __init__(self, body=None, status=200, headers=None):
        self.body, self.status, self.headers = body, status, headers or {}
sys.modules["workers"] = types.SimpleNamespace(Response=Response, WorkerEntrypoint=object)
sys.modules.pop("entry", None)
import entry
`);
function request(method, path, body, headers = {}) {
  const all = new Map(Object.entries({ "Content-Length": String(body ? body.length : 0), ...headers }));
  return {
    method,
    url: `https://mcp.example.test${path}`,
    headers: { get: (name) => all.get(name) ?? null },
    text: async () => body ?? "",
  };
}
// The runtime hands the Worker its variables as a JavaScript object in `env`.
const start = pyodide.runPython(`
def start(request, env):
    worker = entry.Default()
    worker.env = env
    return worker.fetch(request)
start
`);
const fetch = (request, env = {}) => start(request, env);
const checks = [];
async function expect(label, req, test, env) {
  const response = await fetch(req, env);
  const status = response.status;
  const body = response.body ?? "";
  let ok;
  try {
    ok = test(status, body);
  } catch {
    ok = false;
  }
  checks.push(ok);
  console.log(`${ok ? "ok  " : "FAIL"} ${label}: ${status}`);
}
const rpc = (message) => JSON.stringify({ jsonrpc: "2.0", ...message });
await expect("initialize", request("POST", "/mcp", rpc({ id: 1, method: "initialize", params: { protocolVersion: "2025-06-18" } })),
  (s, b) => s === 200 && JSON.parse(b).result.serverInfo.name === "headcount");
await expect("notification", request("POST", "/mcp", rpc({ method: "notifications/initialized" })), (s) => s === 202);
await expect("tools/list", request("POST", "/mcp", rpc({ id: 2, method: "tools/list" })),
  (s, b) => s === 200 && JSON.parse(b).result.tools.length === 7);
await expect("tools/call runway", request("POST", "/mcp", rpc({ id: 3, method: "tools/call", params: {
  name: "calculate_runway", arguments: { cash: 1000, monthly_revenue: 0, monthly_costs: 100, downside_revenue_cut: 0 } } }),
  { "MCP-Protocol-Version": "2025-06-18" }),
  (s, b) => s === 200 && JSON.parse(b).result.structuredContent.runway_months_plan === 10);
await expect("tools/call finder", request("POST", "/mcp", rpc({ id: 4, method: "tools/call", params: {
  name: "find_headcount_department", arguments: { question: "set sales quotas" } } })),
  (s, b) => s === 200 && JSON.parse(b).result.structuredContent.matches[0].department === "revenue");
await expect("GET /mcp", request("GET", "/mcp"), (s) => s === 405);
await expect("GET /", request("GET", "/"), (s) => s === 200);
await expect("tools/call with no version header", request("POST", "/mcp", rpc({ id: 5, method: "tools/call", params: {
  name: "calculate_test_sample_size", arguments: { baseline: 0.1, relative_lift: 0.1 } } })),
  (s, b) => s === 200 && JSON.parse(b).result.structuredContent.visitors_per_variant === 14751);
await expect("unsupported version header", request("POST", "/mcp", rpc({ id: 6, method: "ping" }), { "MCP-Protocol-Version": "1999-01-01" }),
  (s) => s === 400);
await expect("oversized body", request("POST", "/mcp", "x", { "Content-Length": "100000000" }), (s) => s === 413);
const challenge = "/.well-known/openai-apps-challenge";
await expect("domain check, no token set", request("GET", challenge), (s) => s === 404);
await expect("domain check, token set", request("GET", challenge),
  (s, b) => s === 200 && b === "tok-123", { OPENAI_APPS_CHALLENGE: "tok-123" });

const failed = broken + checks.filter((ok) => !ok).length;
console.log(`\npyodide: ${ran} tests and ${checks.length} worker requests, ${failed} problems`);
process.exit(failed ? 1 : 0);
