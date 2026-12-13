"""A bounded read-only tool agent. The held-out evaluator is not part of the loop."""
import json
from urllib.request import Request, urlopen

from capture import MODEL, Run, chat_attrs, compact, tool_attrs
from orders import read, receipt

SYSTEM = """You are a print shop pickup planner. All times are same-day HH:MM. Use tools only.
Read the press ticket and the cutting timetable for the current job. Read each source once.
If required sheets exceed stock, report NO_STOCK. Otherwise take the earliest valid bay.
A bay starts exactly at its listed start. The job must ARRIVE by then, and the bay limit must cover the sheets.
Duration = setup_minutes + ceil(sheets / sheets_per_minute). Finish by the bay end (equality is OK).
If no bay fits, report NO_SLOT. Otherwise report MEETS if ready by pickup (including equality), else LATE.
The 'checked' field, when present, is the shop's calculated receipt. Use it verbatim.
Finish by calling report_pickup with the status and the start and ready times, or '-' for both times if blocked.
Do not book anything."""
QUESTION = "Can we make pickup? Check the current job and give the earliest feasible start and ready time."
DESCRIPTIONS = {
    "read_press": "Read this job's press ticket with stock, sheet count, arrival and pickup.",
    "read_shift": "Read the current trim shift with rate, setup and available bays.",
    "read_order": "Read this job's press ticket and the current trim shift together.",
    "report_pickup": "Return your final pickup assessment without making a reservation.",
    "quote_pickup": "Assess whether the current order can meet pickup and return the earliest start and ready time.",
    "stock_balance": "Report required and available sheets only, without checking the schedule.",
    "bay_timetable": "List all posted bay windows and their limits, without checking the order.",
}
STATES = ("MEETS", "LATE", "NO_STOCK", "NO_SLOT")
ANSWER = {"status": {"type": "string", "enum": list(STATES)},
          "start": {"type": "string", "description": "HH:MM or -"},
          "ready": {"type": "string", "description": "HH:MM or -"}}


def schema(name):
    fields = ANSWER if name == "report_pickup" else {}
    return {"type": "function", "function": {
        "name": name, "description": DESCRIPTIONS[name],
        "parameters": {"type": "object", "properties": fields, "required": list(fields),
                       "additionalProperties": False}}}


def wire(messages):
    """Convert synthetic, closed-world requests to the SDK's normalized format."""
    result = []
    for msg in messages:
        role, content = msg["role"], msg.get("content")
        if role == "system":
            continue
        if role == "tool":
            parts = [{"type": "tool_call_response", "id": msg["tool_call_id"],
                      "name": msg["name"], "response": content}]
        elif role == "assistant":
            parts = [{"type": "tool_call", "id": call["id"], "name": call["function"]["name"],
                      "arguments": parse(call["function"]["arguments"])}
                     for call in msg["tool_calls"]]
        else:
            parts = [{"type": "text", "content": content}]
        result.append({"role": role, "parts": parts})
    return compact(result)


def parse(s):
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return None


def ask(messages, tools, port, seed):
    payload = {"model": MODEL, "messages": messages, "tools": tools, "tool_choice": "required",
               "temperature": 0, "max_tokens": 350, "seed": seed, "cache_prompt": False,
               "stream": False}
    req = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                  data=compact(payload).encode(), headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=100) as f:
        return json.load(f)


def model_step(run, messages, tools, port, seed, turn, invoke):
    with run.span("chat", MODEL, **chat_attrs()) as (span, event):
        span.set_attribute("gen_ai.input.messages", wire(messages))
        span.set_attribute("gen_ai.tool.definitions", compact([t["function"] for t in tools]))
        response = invoke(messages, tools, port, seed)
        choice = response["choices"][0]
        message = choice["message"]
        usage = response["usage"]
        calls = message.get("tool_calls") or []
        if len(calls) > 5 or any(c.get("function", {}).get("name") not in DESCRIPTIONS for c in calls):
            return [], "unexpected call"
        item = {"role": "assistant", "content": message.get("content") or "", "tool_calls": calls}
        messages.append(item)
        inp, out = usage["prompt_tokens"], usage["completion_tokens"]
        event.update(input=inp, output=out, calls=[c["function"]["name"] for c in calls],
                     cached=usage.get("prompt_tokens_details", {}).get("cached_tokens"))
        span.set_attributes({
            "gen_ai.usage.input_tokens": inp, "gen_ai.usage.output_tokens": out,
            "gen_ai.usage.total_tokens": inp + out,
            "gen_ai.output.messages": wire([item]), "gen_ai.response.model": response["model"],
            "gen_ai.response.finish_reasons": compact([choice["finish_reason"]]), "bench.step": turn + 1,
        })
        if event["cached"] is not None:
            span.set_attribute("gen_ai.usage.cache_read.input_tokens", event["cached"])
        if not calls:
            return [], "no call"
        return calls, None


def converse(run, ticket, port, seed, invoke=ask):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": QUESTION}]
    pending = ["read_press", "read_shift"] if run.mode == "split" else ["read_order"]
    # Typed read tools first. Once evidence arrives, enable only the report tool.
    # The agent can request multiple reads in one completion.
    for turn in range(4):
        tools = [schema(k) for k in (pending or ["report_pickup"])]
        calls, error = model_step(run, messages, tools, port, seed, turn, invoke)
        if error:
            return None, error
        for call in calls:
            name = call["function"]["name"]
            args = parse(call["function"]["arguments"])
            with run.span("execute_tool", name, **tool_attrs(name, call["id"])) as (span, event):
                if name == "report_pickup":
                    if pending or len(calls) != 1 or not isinstance(args, dict) or set(args) != set(ANSWER):
                        return None, "malformed report"
                    if not all(isinstance(v, str) and len(v) < 20 for v in args.values()):
                        return None, "malformed fields"
                    event["result"] = args
                    span.set_attributes({"gen_ai.tool.call.arguments": compact(args),
                                         "gen_ai.tool.call.result": "Recorded for evaluation only",
                                         "bench.report": compact(args)})
                    return args, None
                if args != {} or name not in pending:
                    return None, "duplicate or malformed read"
                data = read(ticket, run.mode, name)
                pending.remove(name)
                event["result"] = data
                span.set_attributes({"gen_ai.tool.call.arguments": "{}",
                                     "gen_ai.tool.call.result": compact(data)})
                messages.append({"role": "tool", "name": name, "content": compact(data),
                                 "tool_call_id": call["id"]})
    return None, "turn limit"


ROUTES = ("stock_balance", "bay_timetable", "quote_pickup")
ROUTER = """You are a print shop service desk. Pick exactly one tool matching the user's request.
Every tool uses the current job. Its result is displayed directly. Never book a job."""


def dispatch(run, ticket, port, seed, invoke=ask, question=QUESTION):
    messages = [{"role": "system", "content": ROUTER}, {"role": "user", "content": question}]
    # Rotate display order by the ticket, not by the intended tool.
    offset = sum(map(ord, ticket["id"])) % 3
    tools = [schema(name) for name in ROUTES[offset:] + ROUTES[:offset]]
    calls, error = model_step(run, messages, tools, port, seed, 0, invoke)
    if error or len(calls) != 1 or calls[0]["function"]["name"] not in ROUTES:
        return None, error or "expected one route"
    call = calls[0]
    name = call["function"]["name"]
    if parse(call["function"]["arguments"]) != {}:
        return None, "malformed route"
    with run.span("execute_tool", name, **tool_attrs(name, call["id"])) as (span, event):
        if name == "quote_pickup":
            answer, reasons = receipt(ticket["press"], ticket["shift"])
            data = {"quote": answer, "reasons": reasons}
        elif name == "stock_balance":
            answer = {k: ticket["press"][k] for k in ("stock", "sheets")}
            data = answer
        else:
            answer = ticket["shift"]
            data = answer
        event["result"] = data
        span.set_attributes({"gen_ai.tool.call.arguments": "{}", "gen_ai.tool.call.result": compact(data)})
    return answer, None


def measure(ticket, mode, batch, port, seed, truth, invoke=ask, question=QUESTION):
    r = Run(ticket["id"], mode, batch)
    with r.span("invoke_agent", r.agent) as (span, event):
        span.set_attribute("gen_ai.input.messages", wire([{"role": "user", "content": question}]))
        if mode == "dispatch":
            answer, problem = dispatch(r, ticket, port, seed, invoke, question)
        else:
            answer, problem = converse(r, ticket, port, seed, invoke)
        exact = answer == truth
        keys = [k for k in truth if not answer or answer.get(k) != truth[k]]
        status = answer.get("status", "OTHER_TOOL") if answer else "NO_REPORT"
        span.set_attributes({
            "bench.exact": exact, "bench.expected": compact(truth), "bench.verdict": status,
            "bench.mismatch": problem or ",".join(keys) or "none",
            "bench.false_promise": status == "MEETS" and truth.get("status") != "MEETS",
            "gen_ai.output.messages": compact([{"role": "assistant", "parts": [
                {"type": "text", "content": compact(answer) if answer else problem}]}]),
        })
    return {"case": r.case, "mode": mode, "trace": r.trace, "root": event["span"],
            "ms": event["ms"], "events": r.events, "answer": answer, "error": problem,
            "exact": exact, "mismatch": keys}
