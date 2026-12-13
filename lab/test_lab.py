import json
import random
from collections import Counter
import unittest

from bench import schedule
from capture import initialize, scrub, finish, LocalOnly, sentry_sdk
from controls import sample
from orders import oracle, make_orders, clock, minute, MODES, receipt, read
from worker import measure, MODEL


def setUpModule():
    initialize(False)


def tearDownModule():
    finish()


def fake(*turns):
    steps = iter(turns)
    def respond(*unused):
        step = next(steps)
        calls = [{"id": f"x{i}", "type": "function",
                  "function": {"name": name, "arguments": json.dumps(args)}}
                 for i, (name, args) in enumerate(step)]
        return {"model": MODEL, "usage": {"prompt_tokens": 10, "completion_tokens": 4},
                "choices": [{"message": {"tool_calls": calls}, "finish_reason": "tool_calls"}]}
    return respond


class TestLab(unittest.TestCase):
    orders = make_orders()

    def test_dataset(self):
        for key, o in self.orders.items():
            want = oracle(o)
            self.assertEqual(receipt(o["press"], o["shift"])[0], want)
            twin = self.orders[key[:2] + str(1-int(key[2]))]
            self.assertNotEqual(want["status"], oracle(twin)["status"])
        self.assertEqual(Counter(oracle(o)["status"] for o in self.orders.values()),
                         Counter(MEETS=12, LATE=8, NO_STOCK=2, NO_SLOT=2))

    def test_boundary(self):
        self.assertEqual(oracle(self.orders["A10"]), dict(status="MEETS", start="13:30", ready="13:50"))
        self.assertEqual(oracle(self.orders["A11"]), dict(status="LATE", start="13:50", ready="14:10"))

    def test_minute_replay(self):
        rng = random.Random(1051)
        for _ in range(10000):
            o = read(self.orders["A40"], "joined", "read_order")
            p, q = o["press"], o["shift"]
            p.update(pieces=rng.randint(1, 2000), stock=rng.randint(40, 110), ride_minutes=rng.randint(0, 64),
                     pickup=clock(rng.randint(780, 960)))
            p["printed"] = clock(rng.randint(780, 810))
            p["sheets"] = (p["pieces"] + 20) // 21
            p["arrives"] = clock(minute(p["printed"]) + p["ride_minutes"])
            q.update(setup_minutes=rng.randint(0, 15), sheets_per_minute=rng.randint(1, 18))
            self.assertEqual(oracle(o), receipt(p, q)[0])

    def test_rotation(self):
        planned = schedule(self.orders)
        self.assertEqual(len(set(planned)), 96)
        for i in range(4):
            self.assertEqual(Counter(m for k, m in planned[i::4]), {m: 6 for m in MODES})
        controls = list(sample(self.orders))
        self.assertEqual(len(set(o["id"] for o, *_ in controls)), 12)
        self.assertEqual(set(Counter(x[1] for x in controls).values()), {4})

    def test_direct_is_not_a_grade_override(self):
        o = self.orders["A11"]
        row = measure(o, "dispatch", "dry", 1, 1, oracle(o), fake([("stock_balance", {})]))
        self.assertFalse(row["exact"])
        self.assertEqual(row["answer"], {"stock": 65, "sheets": 48})
        check = measure(o, "dispatch", "dry", 1, 1, {}, fake([("quote_pickup", {})]))
        self.assertEqual(check["answer"]["status"], "LATE")
        self.assertFalse(check["exact"])
        self.assertNotEqual(row["trace"], check["trace"])

    def test_bad_read(self):
        o = self.orders["A11"]
        for turn in [[], [("report_pickup", oracle(o))], [("bogus", {})],
                     [("read_order", {}), ("read_order", {})]]:
            row = measure(o, "joined", "dry", 1, 1, oracle(o), fake(turn))
            self.assertIsNotNone(row["error"])

    def test_verbatim_scoring(self):
        o = self.orders["A11"]
        wrong = {**oracle(o), "start": "13:30"}
        row = measure(o, "split", "dry", 1, 1, oracle(o),
                      fake([("read_shift", {}), ("read_press", {})], [("report_pickup", wrong)]))
        self.assertEqual(row["mismatch"], ["start"])
        self.assertEqual(len(row["events"]), 5)

    def test_telemetry(self):
        self.assertIsInstance(sentry_sdk.get_client().transport, LocalOnly)
        x = {"attributes": {"process.command_args": "s", "server.address": "s", "gen_ai.agent.name": "a",
                            "sentry.segment.id": "x", "bench.case": "A11"}}
        self.assertEqual(set(scrub(x, {})["attributes"]), {"gen_ai.agent.name", "sentry.segment.id", "bench.case"})
        self.assertIsNone(scrub({"attributes": {"other": 1}}, {}))


if __name__ == "__main__":
    unittest.main()
