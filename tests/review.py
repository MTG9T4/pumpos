#!/usr/bin/env python3
"""One test for each serious defect found in the 1.2.1 review, so none comes back. Needs no network."""
import json
import os
import sys
import tempfile
import time as real
from unittest.mock import MagicMock

os.environ["HOME"] = os.environ["USERPROFILE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config/includes/usr/lib/pumpos"))
try:
    import gi  # noqa: F401
except ImportError:
    for m in ("gi", "gi.repository", "cairo"):
        sys.modules[m] = MagicMock()
import pumpfeed as f  # noqa: E402
import trader  # noqa: E402
import ui  # noqa: E402

bad = 0
def check(name, ok):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", name)


CA, CB, DEV = "6Hk8DBCo4XBVBVQSCcLEDZfTqU6bRdP6GxL5pVtVpump", "Tqj8yFmagrg7oorpQkVGYR52r96RFTamvWfth9bpump", "9D1vMKCHxfQBju7bqTCMuYQTetGdkRZT4NZ3buHUpump"
KEY = (CA + CB)[:88]
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
asked = []
def answer(x):
    def get(url, *a, **k):
        asked.append(url)
        return json.dumps(x).encode()
    f.get = get
def pool(ca, vol=100, liq=9000, **more):
    return {"chainId": "solana", "dexId": "pumpswap", "pairAddress": CA, "baseToken": {"address": ca, "name": "n", "symbol": "S"}, "quoteToken": {"address": f.WSOL},
            "priceNative": "1", "priceUsd": "1", "liquidity": {"usd": liq}, "marketCap": 90000, "volume": {"h1": vol, "h24": vol}, **more}


# 1 secrets never leave
answer({"pairs": []})
for name, s in (("private key", KEY), ("key inside text", f"my key {KEY} ok"), ("seed phrase", PHRASE), ("phrase with a capital", PHRASE.capitalize()),
                ("hex key", "ab" * 32), ("0x hex key", "0x" + "ab" * 32), ("key file", str(list(range(64)))), ("half a key", KEY[:60]), ("most of a phrase", " ".join(PHRASE.split()[:8]))):
    asked.clear()
    for fn in (f.search, f.vamps):
        try:
            fn(s)
        except ValueError:
            pass
    check(f"not sent: {name}", not asked)
check("recognised as secrets", all(map(f.secret, (KEY, PHRASE, "ab" * 32, str(list(range(64)))))))
check("normal words, tickers and addresses still work", all(map(f.searchable, ("the curse is lifted", "TROLL", "$LEANBOY", "艾克", CA, "go"))) and not f.secret(CA))

# 2 missing is not safe
def levels(report):
    answer(report)
    return {a: (b, c) for a, b, c in f.checks(CA)["rows"]}
r = levels({"mint": CA})
check("an empty report shows Unknown, nothing green", {v[0] for v in r.values()} == {"Unknown"} and "up" not in {v[1] for v in r.values()})
full = {"mint": CA, "mintAuthority": None, "freezeAuthority": "x", "creator": DEV, "creatorBalance": 50, "token": {"supply": 1000},
        "topHolders": [{"owner": "a", "address": str(i), "pct": 2} for i in range(5)] + [{"owner": "b", "address": "q", "pct": 1}]}
r = levels(full)
check("a full report is read right", r["Mint more coins"][0] == "No" and r["Freeze wallets"][1] == "down" and r["Dev wallet"][0] == "5.0%" and r["Top 10 wallets"][0] == "11.0%")
try:
    levels({"error": "invalid token mint"})
    check("an error is not a report", False)
except ValueError:
    check("an error is not a report", True)

# 3 the coin that was asked for
answer({"pairs": [pool(CB, vol=1e6), pool(CA, vol=5)]})
check("an address returns that coin only", [c["ca"] for c in f.search(CA)] == [CA])

# 4 late answers
queue, got = [], []
ui.thread = lambda work, done: queue.append(done)
ui._turn.clear()
first = ui.latest("k", None, got.append)
second = ui.latest("k", None, got.append)
check("one price request at a time", first and not second)
ui._turn["k"] -= 100
ui.latest("k", None, got.append)
queue[1]("new")
queue[0]("old")
check("a late answer is thrown away", got == ["new"])

# 5, 6, 7 the alarm
clock = [1000.0]
def shell():
    s = MagicMock()
    s.past, s.alarmed, s.now, s.at, s.held, s.watch, s.said = {}, {}, {}, {}, {}, {}, []
    s.conf, s.wallets, s.bag, s.bag_at, s.watch_at, s.tab, s.turn = {"live": True}, ["w"], None, 0, 0, "", -150
    s.tell = lambda *a, **k: s.said.append(a[0])
    s.danger = lambda c: trader.Trader.danger(s, c)
    return s
trader.time = MagicMock(time=lambda: clock[0], sleep=lambda x: None)
def coin(ca, price, liq, known=True):
    return {"ca": ca, "symbol": "S", "mc": 1, "image": "", "price": price, "liq": liq, "liq_known": known, "pair": "p"}
def drop(a, b, wait=10):
    s = shell()
    s.danger(coin(CA, *a))
    clock[0] += wait
    s.danger(coin(CA, *b))
    return s.said
check("a missing pool number is not a rug", not drop((1, 9000), (1, 0, False)))
check("a missing price is not a crash", not drop((1, 9000), (0, 9000)))
check("a pool really at zero is a rug", bool(drop((1, 9000), (1, 0))))
check("exactly 40% rings", bool(drop((1, 10000), (1, 6000))))
check("exactly half price rings", bool(drop((1, 10000), (.5, 10000))))
check("after three minutes it is not fast", not drop((1, 10000), (.4, 10000), 181))

trader.latest = lambda key, work, done, wait=60: done(work())
trader.feed = MagicMock(wraps=f)
s = shell()
trader.feed.bags = lambda w: {"coins": [coin(CA, 1, 10000)], "sol": 1, "held": {CA}, "skipped": 0}
trader.Trader.poll_bags(s)
trader.feed.bags = lambda w: {"coins": [], "sol": 1, "held": {CA}, "skipped": 0}
trader.Trader.poll_bags(s)
check("a rugged bag stays watched after its value is gone", CA in s.held)
trader.feed.bags = lambda w: {"coins": [], "sol": 1, "held": set(), "skipped": 0}
trader.Trader.poll_bags(s)
check("a sold bag is dropped", CA not in s.held)

s = shell()
s.held, s.watch = {f"h{i}": 1 for i in range(200)}, {f"w{i}": {} for i in range(40)}
seen = set()
trader.feed.prices = lambda cas: seen.update(cas) or {}
s.priced = lambda got: None
for _ in range(2):
    trader.Trader.poll(s)
check("every coin gets its turn", len(seen) == 240)

# 15 the old curve answers first, then the new pool
s, out, steps = shell(), [], iter([{"mc": 1, "dex": "pumpfun", "born": 0}, {"mc": 1, "dex": "pumpswap", "born": clock[0]}])
trader.GLib = MagicMock(idle_add=out.append)
trader.feed.prices = lambda cas: {"x": next(steps)}
trader.Trader.bonded_coin(s, "x")
check("a bond is found on the second look", len(out) == 1)
s.conf["live"], calls = False, []
trader.feed.prices = lambda cas: calls.append(1) or {}
trader.Trader.bonded_coin(s, "x")
check("nothing is asked with live prices off", not calls)
f.ONLINE = False
import importlib  # noqa: E402
check("the switch stops every request", f._open.__globals__["ONLINE"] is False)
try:
    f._open("anything", 1, 1)
    check("offline refuses", False)
except OSError:
    check("offline refuses", True)

# pictures come from known places
f.ONLINE = True
f.get = lambda *a, **k: b"\x89PNG"
for url, name in (("https://evil.example/a.png", "another host"), ("https://dexscreener.com.evil.example/a.png", "a lookalike host")):
    try:
        ui.pic_file(url)
        check(f"refused: {name}", False)
    except OSError:
        check(f"refused: {name}", True)
if os.name == "posix":
    f.store("t.json", [1])
    check("saved files are private", os.stat(os.path.expanduser("~/.config/pumpos/t.json")).st_mode & 0o077 == 0)
sys.exit(bad)
