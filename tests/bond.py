#!/usr/bin/env python3
"""A coin that has traded for hours must not be announced as 'just bonded'."""
import os
import sys
import time
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config/includes/usr/lib/pumpos"))
try:
    import gi  # noqa: F401
except ImportError:
    for m in ("gi", "gi.repository", "cairo"):
        sys.modules[m] = MagicMock()
import trader  # noqa: E402

bad = 0
for name, age, dex, want in (("fresh pool", 60, "pumpswap", True), ("old coin used as a pair", 90000, "pumpswap", False), ("still on the curve", 60, "pumpfun", False)):
    said = []
    trader.time = MagicMock(time=time.time, monotonic=time.monotonic, sleep=lambda s: None)
    trader.GLib = MagicMock(idle_add=said.append)
    trader.feed = MagicMock(prices=lambda cas: {"x": {"mc": 1, "dex": dex, "born": time.time() - age}})
    trader.Trader.bonded_coin(MagicMock(conf={"live": True}), "x")
    ok = bool(said) == want
    bad += not ok
    print("ok  " if ok else "FAIL", name)
sys.exit(bad)
