"""The Headcount MCP server, independent of where it runs.

`handle(message)` takes one parsed JSON-RPC message and returns the reply as a dict, or None for a
notification. It reads nothing, stores nothing and calls nothing outside this package, so the same
code serves the Cloudflare Worker (`entry.py`), the local server (`../serve.py`) and the tests.

Seven tools, all read-only. Six run the calculators that ship inside the skills, copied here by
`connector/build.py`. The seventh finds which department and skills own a question, from the same
manifests and skill descriptions.
"""
import json
import math
import os
import re

from calculators import queue_staffing, quota_capacity, runway, sample_size, three_point, unit_economics

SERVER = {"name": "headcount", "title": "Headcount", "version": "1.0.0"}
# Newest first. A client asking for one of these gets it back; anything else gets the newest.
PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
DIRECTORY = "https://cbrock84.github.io/headcount/skills"
INSTRUCTIONS = (
    "Headcount is a set of company departments as skills. These tools do the arithmetic those "
    "skills call for, from numbers the user supplies, and find which department owns a question. "
    "Nothing is stored and no outside service is called."
)
# Every tool only computes from its arguments.
ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False, "idempotentHint": True}


def number(description, minimum=None, maximum=None):
    schema = {"type": "number", "description": description}
    if minimum is not None:
        schema["minimum"] = minimum
    if maximum is not None:
        schema["maximum"] = maximum
    return schema


def integer(description, minimum=None, maximum=None):
    schema = number(description, minimum, maximum)
    schema["type"] = "integer"
    return schema


def tool(name, title, description, properties, required):
    return {
        "name": name,
        "title": title,
        "description": description,
        "inputSchema": {"type": "object", "properties": properties, "required": required,
                        "additionalProperties": False},
        "annotations": dict(ANNOTATIONS, title=title),
    }


# --- The calculators ---------------------------------------------------------------------------

def run_unit_economics(a):
    return unit_economics.compute(a["price"], a["variable_cost"], a["cac"], a["monthly_churn"],
                                  a.get("horizon_months", 36))


def run_runway(a):
    result = runway.compute(a["cash"], a["monthly_revenue"], a["monthly_costs"], a.get("revenue_growth", 0.0),
                            a.get("cost_growth", 0.0), a["downside_revenue_cut"])
    result["note"] = f"A runway of null means the cash lasts more than {runway.LIMIT} months."
    return result


def run_sample_size(a):
    variants = a.get("variants", 2)
    result = sample_size.compute(a["baseline"], a["relative_lift"], a.get("daily_visitors", 0),
                                 a.get("alpha", 0.05), a.get("power", 0.80), variants)
    if variants > 2:
        result["note"] = ("With more than two variants, also correct the significance level for the "
                          "number of comparisons.")
    return result


def run_three_point(a):
    items = []
    for item in a["items"]:
        if not isinstance(item, dict) or set(item) - {"name", "optimistic", "most_likely", "pessimistic"}:
            raise ValueError("each item has name, optimistic, most_likely and pessimistic")
        try:
            figures = [item[k] for k in ("optimistic", "most_likely", "pessimistic")]
            name = item["name"]
        except KeyError as missing:
            raise ValueError(f"an item is missing {missing.args[0]}") from None
        if not isinstance(name, str):
            raise ValueError("an item's name must be text")
        if not all(is_number(f) and math.isfinite(f) for f in figures):
            raise ValueError(f"the three figures for {name!r} must be finite numbers")
        # The script's own parser holds the rule for a valid item, so it is used rather than repeated.
        items.append(three_point.parse_item(",".join([name] + [repr(float(f)) for f in figures])))
    return three_point.compute(items)


def run_quota_capacity(a):
    return quota_capacity.compute(a["target"], a.get("ramped_reps", 0), a.get("ramping_reps", 0),
                                  a["quota_per_rep"], a["expected_attainment"], a.get("ramp_factor", 0.5))


def run_queue_staffing(a):
    return queue_staffing.compute(a["contacts_per_hour"], a["handle_seconds"], a["answer_within_seconds"],
                                  a["service_level"], a["shrinkage"], a.get("max_occupancy", 0.85))


# --- The department finder ---------------------------------------------------------------------

STOP = set("""a about an and any are as at be been but by can could do does for from get had has have how
i if in into is it its me my no not of on or our should so than that the their them then there these
they this to us was we what when where which who why will with would you your also more most want
need help make use using""".split())
# Two-letter names people use for a department or field; other words that short are skipped. "IT"
# counts only in capitals, since in lower case it is the pronoun.
SHORT = {"AI": "ai", "HR": "people hiring", "IT": "it", "ML": "ml", "PR": "pr", "UX": "ux"}
WORD = re.compile(r"[A-Za-z0-9]+")
_DEPARTMENTS = None


def departments():
    global _DEPARTMENTS
    if _DEPARTMENTS is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "departments.json"),
                  encoding="utf-8") as handle:
            _DEPARTMENTS = json.load(handle)
    return _DEPARTMENTS


def stem(word):
    """The word without a plural, -ing or -ed ending, so that "leases" and "leasing" match "lease"."""
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith(("sis", "sses", "xes", "ches", "shes", "uses")):
        word = word[:-2]  # analysis (as in analyses), processes, taxes, statuses
    elif word.endswith("s") and not word.endswith(("ss", "us")) and len(word) > 3:
        word = word[:-1]
    for suffix in ("ing", "ed"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            break
    # Dropped from every word, since -ing and -ed have already taken it from some.
    return word.rstrip("e") if len(word.rstrip("e")) > 2 else word


def terms(text):
    found = set()
    for word in WORD.findall(text):
        lower = word.lower()
        if word == "IT" or (lower != "it" and word.upper() in SHORT):
            found.update(stem(w) for w in SHORT[word.upper()].split())
        elif len(word) > 2 and lower not in STOP:
            found.add(stem(lower))
    return found


_INDEX = None


def index():
    """Each skill's terms, and how rare each term is across all skills and departments."""
    global _INDEX
    if _INDEX is None:
        data = departments()
        documents, rows = [], []
        for row in data["departments"]:
            head = terms(row["department"].replace("-", " ") + " " + row["title"] + " " + row["description"])
            skills = []
            for skill in row["skills"]:
                name = terms(skill["name"].replace("-", " "))
                text = terms(skill["description"]) | name
                skills.append((name, text, skill))
                documents.append(text)
            documents.append(head)
            rows.append((row, head, skills))
        frequency = {}
        for document in documents:
            for term in document:
                frequency[term] = frequency.get(term, 0) + 1
        weight = {term: math.log(len(documents) / count) for term, count in frequency.items()}
        _INDEX = (rows, weight)
    return _INDEX


def run_find_department(a):
    question = a["question"].strip()
    if not question:
        raise ValueError("question is empty")
    limit = a.get("limit", 3)
    wanted = terms(question)
    if not wanted:
        raise ValueError("the question has no words to match on; describe the task in a few words")
    rows, weight = index()

    def worth(found):
        return sum(weight.get(term, 0.0) for term in found)

    ranked = []
    for row, head, skills in rows:
        # A term that appears in nearly every skill ("customer", "business") says little; a rare one
        # ("quota", "erlang") says a lot. A skill's own name counts again on top of its description.
        scored = sorted(((worth(wanted & text) + worth(wanted & name), skill) for name, text, skill in skills),
                        key=lambda pair: -pair[0])
        scored = [pair for pair in scored if pair[0] > 0]
        best = [s for s, _ in scored[:2]]
        score = worth(wanted & head) * 0.5 + (best[0] if best else 0) + (best[1] * 0.5 if len(best) > 1 else 0)
        if score > 0:
            ranked.append((round(score, 2), row, scored[:3]))
    ranked.sort(key=lambda entry: -entry[0])
    data = departments()
    matches = []
    for score, row, skills in ranked[:limit]:
        slug = row["department"]
        matches.append({
            "department": slug,
            "title": row["title"],
            "covers": row["description"],
            "skills": [{"skill": f"{slug}:{s['name']}", "description": s["description"],
                        "page": f"{DIRECTORY}/{slug}/{s['name']}/"} for _, s in skills],
            "page": f"{DIRECTORY}/{slug}/",
            "claude_code_install": f"/plugin install {slug}@{data['marketplace']}",
            "score": score,
        })
    return {
        "question": question,
        "matches": matches,
        "note": ("Matches are ranked by the words the question shares with each department and its "
                 "skills, with rarer words counting for more. No match means no department's "
                 "description uses those words; try naming the task differently. Every department "
                 "is included in the Headcount plugin in ChatGPT."),
        "all_departments": f"{DIRECTORY}/",
    }


TOOLS = [
    (tool("calculate_unit_economics", "Unit economics",
          "Contribution, payback (with and without churn), lifetime value and LTV to CAC for one "
          "customer or unit, from numbers the user supplies. All figures are per unit per month. "
          "Lifetime value is counted only within the horizon given, never beyond it.",
          {"price": number("Revenue per unit per month.", 0),
           "variable_cost": number("Costs that vary with the unit, per month.", 0),
           "cac": number("Fully loaded cost to acquire one unit.", 0),
           "monthly_churn": number("Fraction of units lost each month, e.g. 0.026.", 0, 1),
           "horizon_months": integer("Months to count lifetime value over. Default 36. Do not exceed the "
                                     "data the user actually has.", 1, 1200)},
          ["price", "variable_cost", "cac", "monthly_churn"]), run_unit_economics),
    (tool("calculate_runway", "Cash runway",
          "Months of cash left under the plan and under a downside case that cuts revenue by a stated "
          "share from month one. Walks the balance forward month by month; revenue and costs can each "
          "grow at a monthly rate.",
          {"cash": number("Cash available today.", 0),
           "monthly_revenue": number("Cash collected per month.", 0),
           "monthly_costs": number("Cash paid out per month.", 0),
           "downside_revenue_cut": number("Share of revenue lost in the downside case, e.g. 0.2.", 0, 1),
           "revenue_growth": number("Monthly revenue growth rate, e.g. 0.03. Default 0.", -1),
           "cost_growth": number("Monthly cost growth rate, e.g. 0.01. Default 0.", -1)},
          ["cash", "monthly_revenue", "monthly_costs", "downside_revenue_cut"]), run_runway),
    (tool("calculate_test_sample_size", "A/B test sample size",
          "Visitors needed per variant for an A/B test on a conversion rate, by the two-proportion "
          "formula with a two-sided test, and how many whole weeks that takes at the given traffic.",
          {"baseline": number("Current conversion rate, e.g. 0.04 for 4%.", 0, 1),
           "relative_lift": number("Smallest relative improvement worth detecting, e.g. 0.10 for 10%.", 0),
           "daily_visitors": number("Visitors entering the test per day across all variants. Default 0, "
                                    "which skips the duration.", 0),
           "alpha": number("Significance level, two-sided. Default 0.05.", 0, 1),
           "power": number("Statistical power. Default 0.80.", 0, 1),
           "variants": integer("Number of variants including the control. Default 2.", 2, 100)},
          ["baseline", "relative_lift"]), run_sample_size),
    (tool("estimate_three_point", "Three-point estimate",
          "Rolls optimistic, most likely and pessimistic estimates for each work item into an expected "
          "total with P50, P80 and P90 figures, two ways: as if overruns were unrelated, and as if they "
          "moved together. Units are whatever the user gives: days, dollars, points.",
          {"items": {"type": "array", "minItems": 1, "maxItems": 500,
                     "description": "The work items.",
                     "items": {"type": "object", "additionalProperties": False,
                               "required": ["name", "optimistic", "most_likely", "pessimistic"],
                               "properties": {"name": {"type": "string"},
                                              "optimistic": number("Best case.", 0),
                                              "most_likely": number("Most likely.", 0),
                                              "pessimistic": number("Worst case.", 0)}}}},
          ["items"]), run_three_point),
    (tool("calculate_quota_capacity", "Quota capacity",
          "Whether the sales quotas planned can produce the bookings target: expected bookings from "
          "assigned quota times historical attainment, with ramping hires counted at a fraction, the "
          "gap to target, and the reps or attainment needed to close it.",
          {"target": number("Bookings the plan must produce in the period.", 0),
           "quota_per_rep": number("Quota for one fully ramped rep.", 0),
           "expected_attainment": number("Average share of quota reps actually hit, from history, e.g. 0.75.", 0, 2),
           "ramped_reps": number("Reps productive for the full period. Default 0.", 0),
           "ramping_reps": number("Reps hired into the period. Default 0.", 0),
           "ramp_factor": number("Share of a full period a ramping rep produces. Default 0.5.", 0, 1)},
          ["target", "quota_per_rep", "expected_attainment"]), run_quota_capacity),
    (tool("calculate_queue_staffing", "Queue staffing",
          "People needed to answer calls, chats or live tickets within a target time, by the Erlang C "
          "formula, plus the headcount to schedule after shrinkage. Not for email or batch work.",
          {"contacts_per_hour": number("Arrivals in the hour being staffed.", 0),
           "handle_seconds": number("Average time to handle one, including wrap-up, in seconds.", 0),
           "answer_within_seconds": number("The wait the target allows, in seconds.", 0),
           "service_level": number("Share to answer within that wait, e.g. 0.8.", 0, 1),
           "shrinkage": number("Share of paid time not on the queue, e.g. 0.3.", 0, 1),
           "max_occupancy": number("Highest share of time people should be busy. Default 0.85.", 0, 1)},
          ["contacts_per_hour", "handle_seconds", "answer_within_seconds", "service_level", "shrinkage"]),
     run_queue_staffing),
    (tool("find_headcount_department", "Find a department",
          "Finds which Headcount department and skills own a business question or task, such as "
          "'set sales quotas' or 'respond to a security questionnaire', with links to each skill's page.",
          {"question": {"type": "string", "minLength": 1, "maxLength": 2000,
                        "description": "The question or task, in the user's words."},
           "limit": integer("Most departments to return. Default 3.", 1, 16)},
          ["question"]), run_find_department),
]
HANDLERS = {definition["name"]: handler for definition, handler in TOOLS}
DEFINITIONS = {definition["name"]: definition for definition, _ in TOOLS}


# --- Argument checking -------------------------------------------------------------------------

def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check(schema, value, where):
    kind = schema.get("type")
    if kind == "number" and not is_number(value):
        return f"{where} must be a number"
    if kind == "integer" and not (is_number(value) and float(value).is_integer()):
        return f"{where} must be a whole number"
    if kind == "string" and not isinstance(value, str):
        return f"{where} must be text"
    if kind == "array" and not isinstance(value, list):
        return f"{where} must be a list"
    if kind in ("number", "integer"):
        if not math.isfinite(value):
            return f"{where} must be a finite number"
        if "minimum" in schema and value < schema["minimum"]:
            return f"{where} must be at least {schema['minimum']}"
        if "maximum" in schema and value > schema["maximum"]:
            return f"{where} must be at most {schema['maximum']}"
    if kind == "string" and len(value) > schema.get("maxLength", len(value)):
        return f"{where} is longer than {schema['maxLength']} characters"
    if kind == "array":
        if len(value) < schema.get("minItems", 0):
            return f"{where} needs at least {schema['minItems']} entries"
        if len(value) > schema.get("maxItems", len(value)):
            return f"{where} has more than {schema['maxItems']} entries"
    return None


def arguments_problem(definition, arguments):
    schema = definition["inputSchema"]
    if not isinstance(arguments, dict):
        return "arguments must be an object"
    unknown = sorted(set(arguments) - set(schema["properties"]))
    if unknown:
        return "unknown arguments: " + ", ".join(unknown)
    missing = [name for name in schema["required"] if name not in arguments]
    if missing:
        return "missing required arguments: " + ", ".join(missing)
    for name, value in arguments.items():
        problem = check(schema["properties"][name], value, name)
        if problem:
            return problem
    return None


def coerce(definition, arguments):
    """Whole numbers where the calculator counts in whole units."""
    out = dict(arguments)
    for name, schema in definition["inputSchema"]["properties"].items():
        if schema.get("type") == "integer" and name in out:
            out[name] = int(out[name])
    return out


# --- JSON-RPC ----------------------------------------------------------------------------------

def result(identifier, value):
    return {"jsonrpc": "2.0", "id": identifier, "result": value}


def error(identifier, code, message):
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def tool_error(message):
    return {"content": [{"type": "text", "text": message}], "isError": True}


OUT_OF_RANGE = "a number is too large or too small to compute with; check the inputs"


def call_tool(params):
    name = params.get("name")
    definition = DEFINITIONS.get(name) if isinstance(name, str) else None
    if definition is None:
        return None
    arguments = params.get("arguments") or {}
    try:
        problem = arguments_problem(definition, arguments)
        if problem:
            return tool_error(problem)
        value = HANDLERS[name](coerce(definition, arguments))
    except ValueError as reason:
        return tool_error(str(reason))
    except ArithmeticError:  # Overflow, or a divisor that rounded to zero.
        return tool_error(OUT_OF_RANGE)
    try:
        text = json.dumps(value, indent=1, allow_nan=False)
    except ValueError:  # Infinity or NaN, which JSON has no way to write.
        return tool_error(OUT_OF_RANGE)
    return {"content": [{"type": "text", "text": text}], "structuredContent": value, "isError": False}


def handle(message):
    """Reply to one JSON-RPC message. Returns None for a notification or a response."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return error(None, -32600, "not a JSON-RPC 2.0 message")
    method = message.get("method")
    identifier = message.get("id")
    if not isinstance(method, str):
        # A response from the client, or nothing we can answer.
        return None if "id" in message and ("result" in message or "error" in message) \
            else error(identifier, -32600, "no method")
    if "id" not in message:
        return None  # Notifications, including notifications/initialized, need no reply.
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return error(identifier, -32602, "params must be an object")
    if method == "initialize":
        asked = params.get("protocolVersion")
        return result(identifier, {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER,
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return result(identifier, {})
    if method == "tools/list":
        return result(identifier, {"tools": [definition for definition, _ in TOOLS]})
    if method == "tools/call":
        reply = call_tool(params)
        if reply is None:
            name = params.get("name")
            return error(identifier, -32602,
                         f"unknown tool: {name}" if isinstance(name, str) else "the tool name must be text")
        return result(identifier, reply)
    return error(identifier, -32601, f"method not found: {method}")


# The most bytes, and the most levels of lists and objects, in one body. No tool comes near either.
LIMIT = 1_000_000
MOST_LEVELS = 50
# Only this version of the protocol has batches, and it is the one a request without a version means.
BATCH_VERSION = "2025-03-26"
MOST_BATCHED = 20


def too_deep(body):
    """Whether a JSON text nests past MOST_LEVELS, told without parsing it."""
    # A bracket inside quotes is text. With escapes gone, every quote left opens or closes a string.
    outside = "".join(body.replace("\\\\", "").replace('\\"', "").split('"')[::2])
    level = 0
    for mark in re.findall(r"[][{}]", outside):
        level += 1 if mark in "[{" else -1
        if level > MOST_LEVELS:
            return True
    return False


def handle_body(body, version=None):
    """Reply to a raw HTTP body. `version` is the MCP-Protocol-Version header, if there was one.

    Returns (status, reply or None)."""
    if too_deep(body):
        return 400, error(None, -32600, f"the message nests more than {MOST_LEVELS} levels")
    try:
        message = json.loads(body)
    except (ValueError, TypeError):
        return 400, error(None, -32700, "the body is not valid JSON")
    # A client agrees on a version through `initialize`, so that request may name any version.
    starting = isinstance(message, dict) and message.get("method") == "initialize"
    if version is not None and version not in PROTOCOL_VERSIONS and not starting:
        return 400, error(None, -32600, "unsupported MCP-Protocol-Version; this server speaks "
                          + ", ".join(PROTOCOL_VERSIONS))
    if isinstance(message, list):
        if (version or BATCH_VERSION) != BATCH_VERSION:
            return 400, error(None, -32600, f"protocol version {version} has no batches")
        if not 1 <= len(message) <= MOST_BATCHED:
            return 400, error(None, -32600, f"a batch holds from 1 to {MOST_BATCHED} messages")
        replies = [reply for reply in map(handle, message) if reply is not None]
        return (200, replies) if replies else (202, None)
    reply = handle(message)
    return (202, None) if reply is None else (200, reply)


# --- HTTP --------------------------------------------------------------------------------------

MCP_PATH = "/mcp"
# OpenAI checks that the server's domain is ours by fetching this path. It must answer with the token
# from the plugin portal and nothing else. Until a token is set, the path does not exist.
CHALLENGE_PATH = "/.well-known/openai-apps-challenge"
CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Protocol-Version, Mcp-Session-Id",
}
HOME = (
    "Headcount MCP server. Send MCP requests with POST to /mcp (streamable HTTP, no sign-in).\n"
    "Nothing is stored and no outside service is called.\n"
    "Skills: https://cbrock84.github.io/headcount/skills/\n"
)


def respond(method, path, body, version=None, challenge=None):
    """Answer one HTTP request. `version` is its MCP-Protocol-Version header. `challenge` is the
    domain check token from OpenAI's plugin portal, or None before there is one.

    Returns (status, headers, body text)."""
    path = path.rstrip("/") or "/"
    if path == CHALLENGE_PATH and challenge and method in ("GET", "HEAD"):
        return 200, {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"}, challenge.strip()
    if path == MCP_PATH:
        if method == "OPTIONS":
            return 204, dict(CORS), ""
        if method != "POST":
            # Stateless: no server-to-client stream to open with GET, no session to end with DELETE.
            return 405, dict(CORS, Allow="POST, OPTIONS"), ""
        if len(body) > LIMIT:
            return 413, dict(CORS), ""
        status, reply = handle_body(body, version)
        if reply is None:
            return status, dict(CORS), ""
        return status, dict(CORS, **{"Content-Type": "application/json"}), json.dumps(reply)
    if path == "/" and method in ("GET", "HEAD"):
        return 200, {"Content-Type": "text/plain; charset=utf-8"}, HOME
    return 404, {"Content-Type": "text/plain; charset=utf-8"}, "Not found. The MCP endpoint is /mcp.\n"
