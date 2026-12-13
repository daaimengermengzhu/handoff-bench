"""Rebuild the static reader's dataset from two append-only inference runs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median

from bench import schedule
from controls import sample
from orders import MODES, make_orders, oracle, receipt


def load_log(path):
    data = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta, rows = data[0], data[1:]
    if [[r["case"], r["mode"]] for r in rows] != meta["schedule"]:
        raise ValueError("Incomplete run or unexpected row order")
    for name, digest in meta["sources"].items():
        if name not in ("worker.py", "orders.py", "capture.py", "controls.py", "bench.py"):
            raise ValueError("Unexpected lab source reference")
        if hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Lab has changed since measurement: {name}")
    return meta, rows


def inspect(row, expected, traces):
    if row["trace"] in traces:
        raise ValueError("Repeated trace ID")
    traces.add(row["trace"])
    if row["exact"] != (row["answer"] == expected):
        raise ValueError("The recorded score and independent replay disagree")
    spans = row["events"]
    if not spans or len({s["span"] for s in spans}) != len(spans):
        raise ValueError("Malformed span list")
    if any(s["ms"] < 0 or s["at"] < 0 for s in spans):
        raise ValueError("Malformed timing")
    chats = [s for s in spans if s["op"] == "chat"]
    row["input"] = sum(s["input"] for s in chats)
    row["output"] = sum(s["output"] for s in chats)
    row["calls"] = len(chats)
    row["tools"] = len(spans) - len(chats)
    row["promise"] = (row["answer"] or {}).get("status") == "MEETS" and expected.get("status") != "MEETS"


def aggregate(rows, orders):
    samples = {r["case"]: r for r in rows}
    both = [samples[k]["exact"] and samples[k[:-1] + "1"]["exact"] for k in orders if k.endswith("0")]
    return dict(n=len(rows), exact=sum(r["exact"] for r in rows), pairs=sum(both),
                falsePromises=sum(r["promise"] for r in rows), medianMs=round(median(r["ms"] for r in rows), 3),
                **{k: sum(r[k] for r in rows) for k in ("input", "output", "calls", "tools")})


def rebuild(primary, control):
    main, rows = load_log(primary)
    aux, controls = load_log(control)
    orders = make_orders()
    if main["sources"] != aux["sources"] or main["model"] != aux["model"]:
        raise ValueError("Mismatch between source versions")
    if main["schedule"] != [list(s) for s in schedule(orders)]:
        raise ValueError("Not the full paired block")
    traces = set()
    for o in orders.values():
        o["target"] = oracle(o)
        computed, o["why"] = receipt(o["press"], o["shift"])
        if computed != o["target"]:
            raise ValueError("Receipt differs from independent replay")
    for r in rows:
        inspect(r, orders[r["case"]]["target"], traces)
    for r, (o, route, question, target) in zip(controls, sample(orders), strict=True):
        if [r["case"], r["route"], r["question"]] != [o["id"], route, question]:
            raise ValueError("Different routing check")
        inspect(r, target, traces)
        r["selected"] = next((e["name"] for e in r["events"] if e["op"] == "execute_tool"), None)
    summary = {m: aggregate([r for r in rows if r["mode"] == m], orders) for m in MODES}
    print(json.dumps(summary, indent=2))
    print("Route controls:", dict(Counter((r["route"], r["selected"]) for r in controls)))
    print("Unique trace IDs:", len(traces), "All spans:", sum(1+len(r["events"]) for r in rows+controls))
    return {"orders": orders, "summary": summary, "rows": rows, "controls": controls,
            "primary": main, "additional": aux}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("primary", type=Path)
    parser.add_argument("controls", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    data = rebuild(args.primary, args.controls)
    # One static payload. Works through file:// without XMLHttpRequest or a server.
    s = json.dumps(data, separators=(",", ":"), sort_keys=True, ensure_ascii=True)
    args.destination.write_text("globalThis.HANDOFF = " + s + ";\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
