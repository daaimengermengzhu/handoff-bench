"""Sentry SDK 3.1 manual agent spans. Only public, synthetic bench data can leave."""
import json
import os
from contextlib import contextmanager
from time import perf_counter

import sentry_sdk
import sentry_sdk.ai
from sentry_sdk.transport import HttpTransport, Transport

MODEL = "Qwen3-4B-Instruct-2507"
KEEP = {"sentry.op", "sentry.environment", "sentry.origin", "sentry.platform", "sentry.release",
        "sentry.sdk.name", "sentry.sdk.version", "sentry.trace_lifecycle"}
# Do not send application logs, local paths, command lines, hostnames or exceptions.
def scrub(span, hint):
    attrs = span["attributes"]
    if not any(k.startswith("bench.") for k in attrs):
        return None
    span["attributes"] = {k: v for k, v in attrs.items() if k in KEEP or
                           k.startswith(("gen_ai.", "bench.", "sentry.segment."))}
    return span


def drop(*args):
    return None


class LocalOnly(Transport):
    def capture_envelope(self, envelope):
        pass


class CheckedTransport(HttpTransport):
    """Reject silent delivery failures without recording credentials or request bodies."""
    def __init__(self, options):
        super().__init__(options)
        self.codes = []
        self.errors = []

    def _request(self, *args, **kwargs):
        try:
            result = super()._request(*args, **kwargs)
            self.codes.append(result.status)
            return result
        except Exception as exc:
            self.errors.append(type(exc).__name__)
            raise


def initialize(send):
    if send and not os.environ.get("SENTRY_DSN"):
        raise SystemExit("Sending requested. Set SENTRY_DSN for your own test project.")
    sentry_sdk.init(
        dsn=os.environ["SENTRY_DSN"] if send else "https://demo@example.invalid/1",
        transport=CheckedTransport if send else LocalOnly,
        traces_sample_rate=1.0, auto_session_tracking=False, send_client_reports=False,
        trace_propagation_targets=[], default_integrations=False, auto_enabling_integrations=False,
        before_send=drop, before_send_log=drop, before_send_metric=drop, before_send_span=scrub,
        environment="bench", release="handoff@1.0.0", server_name="bench",
    )


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class Run:
    def __init__(self, case, mode, batch):
        self.case = case
        self.mode = mode
        self.agent = "Handoff " + mode
        self.batch = batch
        self.conversation = f"{batch}-{case}-{mode}"
        self.events = []
        self.origin = perf_counter()
        self.trace = ""

    def elapsed(self):
        return round(1000*(perf_counter()-self.origin), 3)

    @contextmanager
    def span(self, op, name, **extra):
        attrs = {
            "sentry.op": "gen_ai." + op, "gen_ai.operation.name": op,
            "gen_ai.agent.name": self.agent, "gen_ai.conversation.id": self.conversation,
            "bench.case": self.case, "bench.mode": self.mode, "bench.batch": self.batch,
            **extra,
        }
        event = {"op": op, "name": name, "at": self.elapsed()}
        if op == "invoke_agent":
            sentry_sdk.new_trace()
            sentry_sdk.ai.set_conversation_id(self.conversation)
        else:
            self.events.append(event)
        with sentry_sdk.start_span(name=f"{op} {name}", attributes=attrs) as span:
            if op == "invoke_agent":
                self.trace = span.trace_id
            elif self.trace != span.trace_id:
                raise RuntimeError("Orphan span")
            event["span"] = span.span_id
            try:
                yield span, event
            finally:
                event["ms"] = round(self.elapsed()-event["at"], 3)


def chat_attrs():
    return {"gen_ai.provider.name": "llama.cpp", "gen_ai.request.model": MODEL,
            "gen_ai.request.temperature": 0, "gen_ai.request.max_tokens": 350}


def tool_attrs(name, ident):
    return {"gen_ai.tool.name": name, "gen_ai.tool.type": "function", "gen_ai.tool.call.id": ident}


def finish():
    sentry_sdk.flush(timeout=30)
    transport = sentry_sdk.get_client().transport
    if isinstance(transport, CheckedTransport):
        summary = {k: transport.codes.count(k) for k in sorted(set(transport.codes))}
        print("Sentry envelope responses:", summary, "transport errors:", sorted(set(transport.errors)))
        if not summary or transport.errors or any(not 200 <= k < 300 for k in summary):
            raise RuntimeError("Check delivery in Sentry")
