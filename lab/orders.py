"""A finite, wholly fictional pickup desk. Every pair differs by one unit."""
from copy import deepcopy
from itertools import product

# A second shift moves the clock, so success cannot depend on one literal answer.
PAIRS = (
    ("transfer", "Transfer", "Courier ride", "min", 4, 5),
    ("pickup", "Pickup", "Pickup deadline", "min", 70, 69),
    ("capacity", "Capacity", "Second bay limit", "sheets", 55, 54),
    ("duration", "Duration", "Second bay closes", "min", 71, 70),
    ("paper", "Paper", "Requested pieces", "pieces", 1050, 1051),
    ("last", "Final bay", "Last bay limit", "sheets", 57, 56),
)
MODES = ("split", "joined", "receipt", "dispatch")


def clock(n):
    assert 0 <= n < 1440
    return f"{n // 60:02d}:{n % 60:02d}"


def minute(t):
    hh, mm = map(int, t.split(':'))
    return hh * 60 + mm


def make_orders():
    orders = {}
    for shift, row, bit in product(("A", "B"), PAIRS, (0, 1)):
        field, title, label, unit, a, b = row
        val = (a, b)[bit]
        start = 780 if shift == "A" else 487
        due = {"transfer": 60, "pickup": val, "last": 105}.get(field, 90)
        quantity = {"capacity": 1155, "duration": 1029, "paper": val, "last": 1197}.get(field, 1000)
        sheet_count = (quantity + 20) // 21
        stock = 50 if field == "paper" else 65
        transfer = val if field == "transfer" else 15
        done = start + 10 + (sheet_count + 2) // 3
        windows = [(30, 50, 60), (50, val if field == "duration" else 75, val if field == "capacity" else 55),
                   (80, 110, val if field == "last" else 90)]
        case = f"{shift}{PAIRS.index(row)+1}{bit}"
        caption = clock(start + val) if field in ("pickup", "duration") else f"{val:,} {unit}"
        orders[case] = {
            "id": case, "pair": field, "title": title, "change": label, "value": caption,
            "press": {"pieces": quantity, "pieces_per_sheet": 21, "sheets": sheet_count,
                      "stock": stock, "printed": clock(done), "ride_minutes": transfer,
                      "arrives": clock(done + transfer), "pickup": clock(start + due)},
            "shift": {"setup_minutes": 8, "sheets_per_minute": 4,
                      "bays": [{"start": clock(start+s), "end": clock(start+e), "limit": cap}
                               for s, e, cap in windows]},
        }
    return orders


def receipt(press, shift):
    """Tool-side calculation. Times are on a single local shop day."""
    sheets = press["sheets"]
    rate = shift["sheets_per_minute"]
    duration = shift["setup_minutes"] + (sheets + rate - 1)//rate
    if sheets > press["stock"]:
        return {"status": "NO_STOCK", "start": "-", "ready": "-"}, ["Stock short"]
    why = []
    for bay in shift["bays"]:
        ready = minute(bay["start"]) + duration
        if press["arrives"] > bay["start"]:
            why.append("Missed start")
        elif sheets > bay["limit"]:
            why.append("Over limit")
        elif ready > minute(bay["end"]):
            why.append("Too short")
        else:
            why.append("Fits")
            return {"status": "MEETS" if ready <= minute(press["pickup"]) else "LATE",
                    "start": bay["start"], "ready": clock(ready)}, why
    return {"status": "NO_SLOT", "start": "-", "ready": "-"}, why


def oracle(order):
    """Independent replay. Count individual minutes and consume one batch per tick."""
    p, q = order["press"], order["shift"]
    pieces = p["pieces"]
    sheets = 0
    while pieces > 0:
        sheets += 1
        pieces -= p["pieces_per_sheet"]
    if sheets > p["stock"]:
        return dict(status="NO_STOCK", start="-", ready="-")
    t = minute(p["printed"])
    for _ in range(p["ride_minutes"]):
        t += 1
    for slot in sorted(q["bays"], key=lambda w: minute(w["start"])):
        if minute(slot["start"]) < t or slot["limit"] < sheets:
            continue
        pending = sheets
        setup = q["setup_minutes"]
        for tick in range(minute(slot["start"]), minute(slot["end"])):
            if setup:
                setup -= 1
            else:
                pending -= q["sheets_per_minute"]
            if pending <= 0:
                return dict(status="LATE" if tick + 1 > minute(p["pickup"]) else "MEETS",
                            start=slot["start"], ready=clock(tick + 1))
    return dict(status="NO_SLOT", start="-", ready="-")


def read(order, mode, name):
    if name == "read_press" and mode == "split":
        return deepcopy(order["press"])
    if name == "read_shift" and mode == "split":
        return deepcopy(order["shift"])
    if name == "read_order" and mode in {"joined", "receipt"}:
        out = {k: deepcopy(order[k]) for k in ("press", "shift")}
        if mode == "receipt":
            out["checked"], out["reasons"] = receipt(out["press"], out["shift"])
        return out
    raise ValueError(name)


if __name__ == "__main__":
    for case in make_orders().values():
        answer = oracle(case)
        assert answer == receipt(case["press"], case["shift"])[0]
        print(case["id"], case["title"], case["value"], *answer.values())
