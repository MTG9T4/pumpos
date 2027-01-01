#!/usr/bin/env python3
"""The dump alarm must fire on a rug and stay quiet otherwise. Run on PumpOS, or anywhere with PyGObject."""
import os
import sys
from unittest.mock import MagicMock

here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config/includes/usr/lib/pumpos")
sys.path.insert(0, here)
try:
    import gi  # noqa: F401
except ImportError:
    for m in ("gi", "gi.repository", "cairo"):
        sys.modules[m] = MagicMock()
import trader  # noqa: E402

CASES = [  # name, steps of (seconds later, price, money in pool, pool), should it alarm
    ("liquidity pulled", [(10, 1, 20000, "a"), (10, 1, 5000, "a")], True),
    ("price halves fast", [(10, 1, 20000, "a"), (10, .45, 15000, "a")], True),
    ("curve coin crashes", [(10, 1, 0, "a"), (10, .3, 0, "a")], True),
    ("slow bleed", [(100, 1 - .05 * i, 20000 * (1 - .05 * i), "a") for i in range(8)], False),
    ("bonded to a new pool", [(10, 1, 20000, "a"), (10, .9, 4000, "b")], False),
    ("normal dip", [(10, 1, 20000, "a"), (10, .75, 17000, "a")], False),
]
bad = 0
for name, steps, want in CASES:
    shell, said, clock = MagicMock(), [], [1000.0]
    shell.past, shell.alarmed = {}, {}
    shell.tell = lambda *a, **k: said.append(a[1])
    trader.time = MagicMock(time=lambda: clock[0], monotonic=lambda: clock[0])
    for wait, price, liq, pair in steps:
        clock[0] += wait
        trader.Trader.danger(shell, {"ca": "x", "symbol": "T", "mc": 1, "image": "", "price": price, "liq": liq, "pair": pair})
    ok = bool(said) == want
    bad += not ok
    print("ok  " if ok else "FAIL", name)
sys.exit(bad)
