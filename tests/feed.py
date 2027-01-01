#!/usr/bin/env python3
"""Offline tests for coin data: fake pools, curve, addresses and hostile names."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config/includes/usr/lib/pumpos"))
import pumpfeed as f  # noqa: E402

CA = "6Hk8DBCo4XBVBVQSCcLEDZfTqU6bRdP6GxL5pVtVpump"
def pool(dex, price, liq, mc, quote=f.WSOL):
    return {"chainId": "solana", "dexId": dex, "baseToken": {"address": CA, "name": "x", "symbol": "X"}, "quoteToken": {"address": quote},
            "priceNative": str(price), "priceUsd": str(price * 60), "liquidity": {"usd": liq}, "marketCap": mc, "pairAddress": CA}
def fake(*pools):
    f.get = lambda *a, **k: json.dumps(list(pools)).encode()

fake(pool("raydium", 9, 9e9, 9e12), pool("pumpfun", 3e-8, None, 1800))
c = f.prices({CA})[CA]
usdc = f._pair(pool("pumpfun", 3e-6, None, 1800, "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"))
TESTS = [
    ("a fake pool elsewhere can't replace pump.fun's", c["dex"] == "pumpfun" and c["mc"] == 1800),
    ("curve starts at 0", f.curve({"dex": "pumpfun", "sol": 900 / 32.19}) == 0),
    ("curve is half way at 72.5 SOL", round(f.curve({"dex": "pumpfun", "sol": 72.5 ** 2 / 32.19})) == 50),
    ("no curve claim for USDC pairs", f.curve(usdc) is None),
    ("no curve once bonded", f.curve({"dex": "pumpswap", "sol": 500}) is None),
    ("finds a CA in a message", f.find_ca(f"ape {CA} now") == CA),
    ("ignores a private key", f.find_ca(CA + CA) is None),
    ("ignores two addresses", f.find_ca(f"{CA} {f.WSOL}") is None),
    ("a name can't send terminal codes", "\x1b" not in f.clean("\x1b[31mred") and "\u202e" not in f.clean("a\u202eb")),
    ("market cap input", (f.parse_mc("1.5m"), f.parse_mc("$250k"), f.parse_mc("moon")) == (1.5e6, 2.5e5, 0)),
]
for name, ok in TESTS:
    print("ok  " if ok else "FAIL", name)
sys.exit(sum(not ok for _, ok in TESTS))
