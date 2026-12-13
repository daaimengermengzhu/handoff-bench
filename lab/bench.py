"""Run against a local OpenAI-compatible Qwen server. No customer data or credentials in the output."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from itertools import permutations
from pathlib import Path
from random import Random
import re

from capture import MODEL, finish, initialize
from controls import sample
from orders import make_orders, MODES, oracle
from worker import measure

SEED = 22


def schedule(orders):
    # Every mode occupies each turn six times. Interleave modes per case.
    cases = sorted(orders)
    Random(20261213).shuffle(cases)
    perms = list(permutations(MODES))
    return [(key, mode) for i, key in enumerate(cases) for mode in perms[i % len(perms)]]


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18489)
    parser.add_argument("--batch", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S"))
    parser.add_argument("--send", action="store_true", help="Export synthetic spans to your SENTRY_DSN")
    parser.add_argument("--only", nargs="+", help="For a pilot, e.g. A11")
    parser.add_argument("--modes", nargs="+", choices=MODES)
    parser.add_argument("--controls", action="store_true", help="Use twelve alternate routing prompts")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,36}", args.batch):
        parser.error("Use a short nonpersonal batch name")
    orders = make_orders()
    if args.only and (set(args.only) - orders.keys()):
        parser.error("Unknown case")
    todo = [(k, m) for k, m in schedule(orders) if
            (not args.only or k in args.only) and (not args.modes or m in args.modes)]
    controls = list(sample(orders)) if args.controls else []
    if controls:
        if args.only or args.modes:
            parser.error("Controls are a single block")
        todo = [(c["id"], "dispatch") for c, *_ in controls]
    if args.out.exists():
        parser.error("Choose a fresh output")
    root = Path(__file__).resolve().parent
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (root / f for f in ["orders.py", "worker.py", "capture.py", "bench.py", "controls.py"])}
    meta = {"model": MODEL, "seed": SEED, "batch": args.batch, "send": args.send, "sources": hashes,
            "started": datetime.now(timezone.utc).isoformat(), "schedule": todo}
    initialize(args.send)
    traces = set()
    with args.out.open("x", encoding="utf-8", newline="\n") as file:
        def record(data):
            print(json.dumps(data, ensure_ascii=False, separators=(",", ":")), file=file, flush=True)
        record(meta)
        for i, (key, mode) in enumerate(todo, start=1):
            ticket = orders[key]
            truth = oracle(ticket)
            if controls:
                _, route, question, target = controls[i - 1]
                row = measure(ticket, mode, args.batch, args.port, SEED, target, question=question)
                row.update(question=question, route=route)
            else:
                row = measure(ticket, mode, args.batch, args.port, SEED, truth)
            if row["trace"] in traces:
                raise RuntimeError("A trace was reused")
            traces.add(row["trace"])
            record(row)
            chats = [e for e in row["events"] if e["op"] == "chat"]
            print(i, key, mode, "OK" if row["exact"] else "MISS", row.get("route") or row["answer"] or row["error"],
                  len(chats), sum(e["input"]+e["output"] for e in chats), round(row["ms"]), flush=True)


if __name__ == "__main__":
    try:
        run()
    finally:
        finish()
