"""Separate route controls. These do not enter the 24-order score."""
from orders import oracle

PHRASINGS = {
    "quote_pickup": [
        "Can we still finish cutting in time for pickup?",
        "Is the current order going to be late? Give me the first realistic ready time.",
        "Which bay can actually process this job, and when could the customer collect it?",
        "When will the trimmed order be ready, considering the handoff and the shift?",
    ],
    "stock_balance": [
        "Just count the sheets we need and the ones on hand. No scheduling.",
        "Tell me our paper inventory for this order.",
        "Does this fit our stock? Only show sheets and paper on hand.",
        "How much stock does the current job consume? Compare it with available sheets.",
    ],
    "bay_timetable": [
        "List all bay opening and closing times for the shift.",
        "When are the posted cutroom slots? Show their limits.",
        "I need the whole trim timetable, even the times we might miss.",
        "Show cutroom hours and capacities. Ignore this job.",
    ],
}


def sample(orders):
    # Every route appears four times. Shuffle to break up prompt families.
    from random import Random
    from itertools import product
    cases = list(product(PHRASINGS.keys(), range(4)))
    Random(18).shuffle(cases)
    for i, (route, j) in enumerate(cases):
        order = orders[sorted(orders)[i * 2 + i % 2]]
        targets = {"quote_pickup": oracle(order), "bay_timetable": order["shift"],
                   "stock_balance": {k: order["press"][k] for k in ("stock", "sheets")}}
        yield order, route, PHRASINGS[route][j], targets[route]
