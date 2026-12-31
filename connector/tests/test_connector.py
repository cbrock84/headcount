"""Tests for the Headcount MCP server.

The calculator cases are the skills' own `--self-test` cases, run again through `tools/call`, so the
tool interface is checked against answers the scripts already prove. The last class starts the
local server and talks to it over HTTP, the way a client would.

    python3 connector/tests/test_connector.py
"""
import asyncio
import importlib
import json
import os
import sys
import threading
import tomllib
import types
import unittest
from unittest import mock
import urllib.error
import urllib.request

CONNECTOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CONNECTOR, "src"))
sys.path.insert(0, CONNECTOR)

import headcount_mcp as mcp  # noqa: E402

EXPECTED_TOOLS = {
    "calculate_unit_economics", "calculate_runway", "calculate_test_sample_size", "estimate_three_point",
    "calculate_quota_capacity", "calculate_queue_staffing", "find_headcount_department",
}


def call(name, arguments, identifier=1):
    reply = mcp.handle({"jsonrpc": "2.0", "id": identifier, "method": "tools/call",
                        "params": {"name": name, "arguments": arguments}})
    return reply["result"]


def ok(name, arguments):
    outcome = call(name, arguments)
    assert outcome["isError"] is False, outcome
    assert json.loads(outcome["content"][0]["text"]) == outcome["structuredContent"]
    return outcome["structuredContent"]


class Protocol(unittest.TestCase):
    def test_initialize_echoes_a_supported_version(self):
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "test", "version": "0"}}})
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(reply["result"]["serverInfo"]["name"], "headcount")
        self.assertIn("tools", reply["result"]["capabilities"])

    def test_initialize_offers_the_newest_for_an_unknown_version(self):
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "1999-01-01"}})
        self.assertEqual(reply["result"]["protocolVersion"], mcp.PROTOCOL_VERSIONS[0])

    def test_notification_gets_no_reply(self):
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_ping(self):
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 7, "method": "ping"}),
                         {"jsonrpc": "2.0", "id": 7, "result": {}})

    def test_unknown_method(self):
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "resources/list"})["error"]["code"],
                         -32601)

    def test_unknown_tool(self):
        reply = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                            "params": {"name": "run_shell", "arguments": {}}})
        self.assertEqual(reply["error"]["code"], -32602)

    def test_tool_name_must_be_text(self):
        for name in (None, 7, ["calculate_runway"], {"name": "calculate_runway"}):
            reply = mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": name}})
            self.assertEqual(reply["error"]["code"], -32602, name)

    def test_bad_bodies(self):
        self.assertEqual(mcp.handle_body("{not json")[1]["error"]["code"], -32700)
        self.assertEqual(mcp.handle_body("[]")[1]["error"]["code"], -32600)
        self.assertEqual(mcp.handle({"id": 1, "method": "ping"})["error"]["code"], -32600)

    def test_domain_check(self):
        path = "/.well-known/openai-apps-challenge"
        # No token yet: the path does not exist.
        self.assertEqual(mcp.respond("GET", path, "")[0], 404)
        self.assertEqual(mcp.respond("GET", path, "", challenge="")[0], 404)
        # With one, the body is the token alone, as plain text.
        status, headers, text = mcp.respond("GET", path, "", challenge=" abc123\n")
        self.assertEqual((status, text), (200, "abc123"))
        self.assertTrue(headers["Content-Type"].startswith("text/plain"))
        self.assertEqual(mcp.respond("POST", path, "", challenge="abc123")[0], 404)
        # The token changes nothing else.
        self.assertEqual(mcp.respond("GET", "/", "", challenge="abc123")[2], mcp.HOME)

    def test_a_body_too_large_to_be_a_message_is_refused(self):
        self.assertEqual(mcp.respond("POST", "/mcp", " " * 1_000_001)[0], 413)
        self.assertTrue(mcp.too_deep("[" * 51))
        self.assertFalse(mcp.too_deep("[" * 50 + "]" * 50 + "[]" * 100))
        # Brackets inside text do not count, whatever is escaped around them.
        self.assertFalse(mcp.too_deep(json.dumps(['"' + "[" * 60, "\\" + "{" * 60, '\\"[' * 60])))
        self.assertTrue(mcp.too_deep(json.dumps("\\") + "[" * 51))
        self.assertEqual(mcp.handle_body('{"a":' * 51)[1]["error"]["code"], -32600)
        # The largest message the tools accept is well inside both limits.
        items = [{"name": '[phase "' + "x" * 100, "optimistic": 1, "most_likely": 2, "pessimistic": 3}] * 500
        status, reply = mcp.handle_body(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "estimate_three_point", "arguments": {"items": items}}}))
        self.assertEqual((status, reply["result"]["isError"]), (200, False))

    def test_batches_only_in_the_version_that_has_them(self):
        # 2025-03-26 requires a server to accept them, and its clients send no version header.
        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        note = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        for version in (None, "2025-03-26"):
            status, reply = mcp.handle_body(json.dumps([ping, note, dict(ping, id=2)]), version)
            self.assertEqual((status, [r["id"] for r in reply]), (200, [1, 2]))
            self.assertEqual(mcp.handle_body(json.dumps([note]), version), (202, None))
        self.assertEqual(mcp.handle_body(json.dumps([ping]), "2025-11-25")[0], 400)
        self.assertEqual(mcp.handle_body(json.dumps([ping] * 21))[0], 400)


class ToolList(unittest.TestCase):
    def setUp(self):
        self.tools = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]

    def test_exactly_the_seven_tools(self):
        self.assertEqual({t["name"] for t in self.tools}, EXPECTED_TOOLS)

    def test_every_tool_declares_it_only_reads(self):
        # OpenAI's review requires all three hints on every tool, set to what the tool does.
        for t in self.tools:
            hints = t["annotations"]
            self.assertIs(hints["readOnlyHint"], True, t["name"])
            self.assertIs(hints["destructiveHint"], False, t["name"])
            self.assertIs(hints["openWorldHint"], False, t["name"])

    def test_schemas_are_closed_and_described(self):
        for t in self.tools:
            schema = t["inputSchema"]
            self.assertFalse(schema["additionalProperties"], t["name"])
            self.assertTrue(set(schema["required"]) <= set(schema["properties"]), t["name"])
            self.assertTrue(t["description"] and t["title"], t["name"])
            for name, prop in schema["properties"].items():
                self.assertIn("description", prop, f"{t['name']}.{name}")


class Calculators(unittest.TestCase):
    """Each case is one from the script's own self-test."""

    def test_unit_economics(self):
        r = ok("calculate_unit_economics", {"price": 100, "variable_cost": 20, "cac": 400,
                                            "monthly_churn": 0.0, "horizon_months": 12})
        self.assertEqual(r["contribution_per_month"], 80)
        self.assertEqual(r["payback_months_ignoring_churn"], 5.0)
        self.assertEqual(r["payback_months_with_churn"], 5)
        self.assertEqual(r["lifetime_value_within_horizon"], 960)
        self.assertEqual(r["ltv_to_cac"], 2.4)
        r = ok("calculate_unit_economics", {"price": 100, "variable_cost": 0, "cac": 150,
                                            "monthly_churn": 0.5, "horizon_months": 3})
        self.assertEqual(r["expected_paying_months_within_horizon"], 1.8)
        self.assertEqual(r["lifetime_value_within_horizon"], 175)
        self.assertEqual(r["payback_months_with_churn"], 2)
        r = ok("calculate_unit_economics", {"price": 100, "variable_cost": 0, "cac": 250, "monthly_churn": 0.5})
        self.assertIsNone(r["payback_months_with_churn"])
        self.assertEqual(r["horizon_months"], 36)

    def test_runway(self):
        r = ok("calculate_runway", {"cash": 1000, "monthly_revenue": 100, "monthly_costs": 200,
                                    "downside_revenue_cut": 0.5})
        self.assertEqual((r["runway_months_plan"], r["runway_months_downside"]), (10, 6))
        self.assertIsNone(ok("calculate_runway", {"cash": 1000, "monthly_revenue": 200, "monthly_costs": 100,
                                                  "downside_revenue_cut": 0})["runway_months_plan"])
        self.assertEqual(ok("calculate_runway", {"cash": 1000, "monthly_revenue": 0, "monthly_costs": 100,
                                                 "cost_growth": 1.0, "downside_revenue_cut": 0})
                         ["runway_months_plan"], 3)

    def test_sample_size(self):
        r = ok("calculate_test_sample_size", {"baseline": 0.10, "relative_lift": 0.10, "daily_visitors": 4000})
        self.assertEqual(r["visitors_per_variant"], 14751)
        self.assertEqual((r["visitors_total"], r["weeks_to_run"], r["days_to_run"]), (29502, 2, 14))
        r = ok("calculate_test_sample_size", {"baseline": 0.10, "relative_lift": 0.10, "variants": 3})
        self.assertEqual(r["visitors_total"], 3 * 14751)
        self.assertNotIn("weeks_to_run", r)
        self.assertIn("note", r)

    def test_three_point(self):
        r = ok("estimate_three_point", {"items": [
            {"name": "a", "optimistic": 1, "most_likely": 2, "pessimistic": 3},
            {"name": "b, with a comma", "optimistic": 4, "most_likely": 5, "pessimistic": 12}]})
        self.assertEqual(r["items"][0], {"item": "a", "expected": 2.0, "deviation": 0.33})
        self.assertEqual(r["items"][1]["item"], "b, with a comma")
        self.assertEqual(r["expected_total"], 8.0)
        self.assertEqual(r["if_overruns_are_unrelated"]["p80"], 9.16)
        self.assertEqual(r["if_overruns_move_together"]["p80"], 9.4)

    def test_quota_capacity(self):
        r = ok("calculate_quota_capacity", {"target": 6_000_000, "ramped_reps": 6, "ramping_reps": 2,
                                            "quota_per_rep": 1_000_000, "expected_attainment": 0.75})
        self.assertEqual(r["expected_bookings"], 5_250_000)
        self.assertEqual(r["gap_to_target"], 750_000)
        self.assertEqual(r["ramped_reps_needed_at_this_quota"], 8)
        self.assertEqual(r["attainment_needed_from_this_team"], 0.86)

    def test_queue_staffing(self):
        r = ok("calculate_queue_staffing", {"contacts_per_hour": 200, "handle_seconds": 180,
                                            "answer_within_seconds": 20, "service_level": 0.8,
                                            "shrinkage": 0.3, "max_occupancy": 1.0})
        self.assertEqual((r["workload_erlangs"], r["people_working_at_once"], r["people_to_schedule"]),
                         (10.0, 14, 20))
        self.assertEqual(ok("calculate_queue_staffing", {"contacts_per_hour": 200, "handle_seconds": 180,
                                                         "answer_within_seconds": 20, "service_level": 0.8,
                                                         "shrinkage": 0.0, "max_occupancy": 0.5})
                         ["people_working_at_once"], 20)


class WholeNumbers(unittest.TestCase):
    """Float error must not push an answer that is exactly a whole number to the next one."""

    def test_people(self):
        # 15.3 erlangs at 85% busy is 18 people. 21 people with 30% shrinkage is 30 to schedule.
        base = {"handle_seconds": 180, "answer_within_seconds": 60, "service_level": 0.5}
        r = ok("calculate_queue_staffing", dict(base, contacts_per_hour=306, shrinkage=0, max_occupancy=0.85))
        self.assertEqual(r["people_working_at_once"], 18)
        r = ok("calculate_queue_staffing", dict(base, contacts_per_hour=336, shrinkage=0.3, max_occupancy=0.8))
        self.assertEqual((r["people_working_at_once"], r["people_to_schedule"]), (21, 30))

    def test_reps(self):
        # 700,000 at 70% is 490,000 a rep, and 25 of them make 12,250,000.
        r = ok("calculate_quota_capacity", {"target": 12_250_000, "quota_per_rep": 700_000,
                                            "expected_attainment": 0.7, "ramped_reps": 20})
        self.assertEqual(r["ramped_reps_needed_at_this_quota"], 25)

    def test_weeks_of_a_test(self):
        # 17,136 visitors at 163.2 a day is 105 days.
        r = ok("calculate_test_sample_size", {"baseline": 0.08, "relative_lift": 0.15, "daily_visitors": 163.2})
        self.assertEqual((r["visitors_total"], r["weeks_to_run"]), (17136, 15))

    def test_months_of_runway(self):
        # 175,000 less 30% is 122,500, so 27,500 a month goes out and 1,100,000 lasts 40 months.
        r = ok("calculate_runway", {"cash": 1_100_000, "monthly_revenue": 175_000, "monthly_costs": 150_000,
                                    "downside_revenue_cut": 0.3})
        self.assertEqual(r["runway_months_downside"], 40)

    def test_months_to_payback(self):
        r = ok("calculate_unit_economics", {"price": 9.90, "variable_cost": 5.00, "cac": 39.20, "monthly_churn": 0})
        self.assertEqual((r["payback_months_ignoring_churn"], r["payback_months_with_churn"]), (8.0, 8))
        # 50 a month at 5% churn adds up to 1,000 but never reaches it.
        r = ok("calculate_unit_economics", {"price": 50, "variable_cost": 0, "cac": 1000, "monthly_churn": 0.05})
        self.assertIsNone(r["payback_months_with_churn"])


class BadInput(unittest.TestCase):
    """Bad input comes back as a tool error the model can read, never as a crash."""

    def error_text(self, name, arguments):
        outcome = call(name, arguments)
        self.assertTrue(outcome["isError"], outcome)
        return outcome["content"][0]["text"]

    def test_missing_argument(self):
        self.assertIn("monthly_churn", self.error_text("calculate_unit_economics",
                                                       {"price": 1, "variable_cost": 0, "cac": 1}))

    def test_unknown_argument(self):
        self.assertIn("unknown", self.error_text("calculate_runway", {
            "cash": 1, "monthly_revenue": 1, "monthly_costs": 1, "downside_revenue_cut": 0, "command": "x"}))

    def test_wrong_types(self):
        self.assertIn("number", self.error_text("calculate_test_sample_size", {"baseline": "ten", "relative_lift": 1}))
        self.assertIn("number", self.error_text("calculate_test_sample_size", {"baseline": True, "relative_lift": 1}))
        self.assertIn("whole", self.error_text("calculate_test_sample_size",
                                               {"baseline": 0.1, "relative_lift": 0.1, "variants": 2.5}))

    def test_out_of_range_and_calculator_rules(self):
        self.assertIn("at most", self.error_text("calculate_runway", {
            "cash": 1, "monthly_revenue": 1, "monthly_costs": 1, "downside_revenue_cut": 2}))
        # 1.0 passes the schema; the calculator's own rule rejects it.
        self.assertIn("churn", self.error_text("calculate_unit_economics",
                                               {"price": 1, "variable_cost": 0, "cac": 1, "monthly_churn": 1.0}))
        self.assertIn("pessimistic", self.error_text("estimate_three_point", {"items": [
            {"name": "x", "optimistic": 3, "most_likely": 2, "pessimistic": 1}]}))
        self.assertIn("finite", self.error_text("calculate_runway", {
            "cash": float("inf"), "monthly_revenue": 1, "monthly_costs": 1, "downside_revenue_cut": 0}))

    def test_growth_cannot_take_away_more_than_everything(self):
        flat = {"cash": 1000, "monthly_revenue": 0, "monthly_costs": 100, "downside_revenue_cut": 0}
        self.assertIn("at least -1", self.error_text("calculate_runway", dict(flat, cost_growth=-3)))
        self.assertIn("at least -1", self.error_text("calculate_runway", dict(flat, revenue_growth=-1.5)))
        self.assertIsNone(ok("calculate_runway", dict(flat, cost_growth=-1))["runway_months_plan"])

    def test_numbers_past_what_can_be_computed(self):
        runway = {"cash": 10 ** 400, "monthly_revenue": 1, "monthly_costs": 1, "downside_revenue_cut": 0}
        item = {"name": "x", "optimistic": 0, "most_likely": 0}
        queue = {"handle_seconds": 3600, "answer_within_seconds": 20, "service_level": 0.8, "shrinkage": 0.3}
        for name, arguments in (
                ("calculate_queue_staffing", dict(queue, contacts_per_hour=1e308)),
                ("calculate_runway", runway),
                ("calculate_test_sample_size", {"baseline": 0.1, "relative_lift": 1e-17}),
                ("calculate_quota_capacity", {"target": 1e308, "quota_per_rep": 1e-300, "expected_attainment": 1,
                                              "ramped_reps": 1}),
                ("calculate_unit_economics", {"price": 1e308, "variable_cost": 0, "cac": 1, "monthly_churn": 0}),
                ("estimate_three_point", {"items": [dict(item, pessimistic=1e300)]}),
                ("estimate_three_point", {"items": [dict(item, pessimistic=1e308), dict(item, pessimistic=1e308)]})):
            self.assertIn("too large or too small", self.error_text(name, arguments))
        self.assertIn("no staffing level", self.error_text(
            "calculate_queue_staffing", dict(queue, contacts_per_hour=1e12)))

    def test_item_name_must_be_text(self):
        self.assertIn("name", self.error_text("estimate_three_point", {"items": [
            {"name": ["x"], "optimistic": 1, "most_likely": 2, "pessimistic": 3}]}))

    def test_empty_question(self):
        self.assertIn("words", self.error_text("find_headcount_department", {"question": "the and of"}))


class Finder(unittest.TestCase):
    def top(self, question):
        return ok("find_headcount_department", {"question": question})["matches"][0]

    def test_routes_common_questions(self):
        self.assertEqual(self.top("set sales quotas and territories for next year")["department"], "revenue")
        self.assertEqual(self.top("how many months of cash runway do we have")["department"], "finance")
        self.assertEqual(self.top("plan an A/B test for the signup page")["department"], "demand-generation")

    def test_plurals_find_what_the_singular_finds(self):
        for one, many in (("database", "databases"), ("purchase", "purchases"), ("employee", "employees"),
                          ("warehouse", "warehouses"), ("service", "services"), ("process", "processes"),
                          ("analysis", "analyses"), ("tax", "taxes"), ("policy", "policies"), ("quota", "quotas")):
            self.assertEqual(self.top(one)["department"], self.top(many)["department"], many)

    def test_short_names(self):
        for question, department in (("HR", "people"), ("hr policy", "people"), ("PR", "marketing"),
                                     ("UX", "product"), ("I need help with IT", "it-operations")):
            self.assertEqual(self.top(question)["department"], department, question)
        self.assertTrue(self.top("AI")["skills"])
        # In lower case "it" is the pronoun, so it decides nothing.
        self.assertEqual(mcp.terms("is it a good quota"), mcp.terms("a good quota"))

    def test_match_shape(self):
        match = self.top("unit economics and customer lifetime value")
        self.assertTrue(match["claude_code_install"].startswith("/plugin install "))
        self.assertTrue(match["page"].startswith(mcp.DIRECTORY))
        self.assertTrue(all(s["skill"].startswith(match["department"] + ":") for s in match["skills"]))

    def test_limit_and_no_match(self):
        self.assertLessEqual(len(ok("find_headcount_department",
                                    {"question": "budget forecast hiring", "limit": 1})["matches"]), 1)
        self.assertEqual(ok("find_headcount_department", {"question": "zxqv plorb"})["matches"], [])

    def test_every_department_is_present(self):
        self.assertEqual(len(mcp.departments()["departments"]), 16)


class OverHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import serve
        cls.server = serve.make_server(0, quiet=True)
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, method, path, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={"Content-Type": "application/json",
                                              "Accept": "application/json, text/event-stream", **headers})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, response.headers, response.read().decode()
        except urllib.error.HTTPError as failure:
            return failure.code, failure.headers, failure.read().decode()

    def test_a_client_session(self):
        status, headers, text = self.request("POST", "/mcp", {
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(json.loads(text)["result"]["protocolVersion"], "2025-06-18")
        status, _, text = self.request("POST", "/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual((status, text), (202, ""))
        status, _, text = self.request("POST", "/mcp", {
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "calculate_runway", "arguments": {
                "cash": 1000, "monthly_revenue": 0, "monthly_costs": 100, "downside_revenue_cut": 0}}})
        self.assertEqual(json.loads(text)["result"]["structuredContent"]["runway_months_plan"], 10)

    def test_protocol_version_header(self):
        # The specification: 400 for a version the server does not speak. A client that starts with a
        # newer version reads that as "fall back to initialize", which carries its own version.
        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        self.assertEqual(self.request("POST", "/mcp", ping, **{"MCP-Protocol-Version": "2025-11-25"})[0], 200)
        status, _, text = self.request("POST", "/mcp", ping, **{"MCP-Protocol-Version": "2026-07-28"})
        self.assertEqual((status, json.loads(text)["error"]["code"]), (400, -32600))
        status, _, text = self.request("POST", "/mcp", {
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2026-07-28"}},
            **{"MCP-Protocol-Version": "2026-07-28"})
        self.assertEqual((status, json.loads(text)["result"]["protocolVersion"]), (200, mcp.PROTOCOL_VERSIONS[0]))

    def test_other_routes(self):
        self.assertEqual(self.request("GET", "/mcp")[0], 405)
        self.assertEqual(self.request("GET", "/")[0], 200)
        self.assertEqual(self.request("GET", "/elsewhere")[0], 404)
        self.assertEqual(self.request("POST", "/mcp", None)[0], 400)


class Worker(unittest.TestCase):
    """The Cloudflare side, checked without its runtime."""

    def fetch(self, body, size=None, method="POST", path="/mcp", env=None, **headers):
        """What entry.py answers, with stand-ins for the `workers` module and its request.

        A missing header comes back as a falsy object that is not None, as JavaScript's `null` does
        once Pyodide hands it to Python (`JsNull`)."""
        read = []

        async def text():
            read.append(True)
            return body

        class Response:
            def __init__(self, body=None, status=200, headers=None):
                self.body, self.status = body, status
        workers = types.SimpleNamespace(Response=Response, WorkerEntrypoint=object)
        class JsNull:
            def __bool__(self):
                return False

        class Headers(dict):
            def get(self, name, default=None):
                return dict.get(self, name, JsNull())
        request = types.SimpleNamespace(
            method=method, url=f"https://example.com{path}?x=1", text=text,
            headers=Headers({"Content-Length": str(len(body) if size is None else size), **headers}))
        with mock.patch.dict(sys.modules, workers=workers):
            sys.modules.pop("entry", None)
            worker = importlib.import_module("entry").Default()
            # The runtime sets `env`. A variable that is not set reads as missing.
            worker.env = types.SimpleNamespace(**(env or {}))
            response = asyncio.run(worker.fetch(request))
        return response.status, response.body, bool(read)

    def test_entry_point(self):
        ping = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(self.fetch(ping), (200, '{"jsonrpc": "2.0", "id": 1, "result": {}}', True))
        self.assertEqual(self.fetch(ping, **{"MCP-Protocol-Version": "2026-07-28"})[0], 400)
        self.assertEqual(self.fetch(ping, **{"MCP-Protocol-Version": "2025-06-18"})[0], 200)
        # A body over the limit is refused by its stated size, without being read.
        self.assertEqual(self.fetch(ping, size=1_000_001), (413, None, False))

    def test_domain_check_token_comes_from_the_worker_variable(self):
        path = "/.well-known/openai-apps-challenge"
        self.assertEqual(self.fetch("", method="GET", path=path)[0], 404)
        self.assertEqual(self.fetch("", method="GET", path=path, env={"OPENAI_APPS_CHALLENGE": "tok"})[:2],
                         (200, "tok"))

    def test_every_data_file_is_uploaded(self):
        # Wrangler uploads the Python files by itself, and any other file only when a rule names it.
        with open(os.path.join(CONNECTOR, "wrangler.toml"), "rb") as handle:
            named = {glob for rule in tomllib.load(handle).get("rules", []) for glob in rule["globs"]}
        source = os.path.join(CONNECTOR, "src")
        data = {f for f in os.listdir(source) if os.path.isfile(os.path.join(source, f)) and not f.endswith(".py")}
        self.assertEqual(data, named)


if __name__ == "__main__":
    unittest.main()
