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
for name, s in (("capital phrase", PHRASE.upper()), ("phrase in Chinese", "的一是在不了有和人这中大"), ("43 letters of a key", next((KEY[:n] for n in (43, 42, 41) if not f.is_ca(KEY[:n])))), ("20 letters of a key", "4xQzW9vKpTn7RbYcE2mL")):
    asked.clear()
    try:
        f.search(s)
    except ValueError:
        pass
    check(f"not sent: {name}", not asked)
check("an address with a line break is not an address", not f.is_ca(CA + "\n"))
check("one letter tickers and long names work", f.searchable("X") and f.searchable("pneumonoultramicroscopic"))
check("normal words, tickers and addresses still work", all(map(f.searchable, ("the curse is lifted", "TROLL", "$LEANBOY", "艾克", CA, "go"))) and not f.secret(CA))

long = f"yo guys this one is about to go crazy i swear look at it now before its gone {CA} dont fade me on this"
check("a CA inside a long chat message is found", f.find_ca(long) == CA)
check("a key inside a long chat message is not", f.find_ca(long.replace(CA, KEY)) is None)

# 2 missing is not safe
def levels(report):
    answer(report)
    return {a: (b, c) for a, b, c in f.checks(CA)["rows"]}
r = levels({"mint": CA})
check("an empty report shows Unknown, nothing green", {v[0] for v in r.values()} == {"Unknown"} and "up" not in {v[1] for v in r.values()})
full = {"mint": CA, "mintAuthority": None, "freezeAuthority": DEV, "creator": DEV, "creatorBalance": 50, "token": {"supply": 1000},
        "topHolders": [{"owner": "a", "address": str(i), "pct": 2} for i in range(5)] + [{"owner": "b", "address": "q", "pct": 1}]}
r = levels(full)
check("a full report is read right", r["Mint more coins"][0] == "No" and r["Freeze wallets"][1] == "down" and r["Dev wallet"][0] == "5.0%" and r["Top 10 wallets"][0] == "11.0%")
r = levels({**full, "topHolders": [{"owner": "a"}, {"owner": DEV}], "creatorBalance": None, "mintAuthority": ""})
check("gaps in the holder list show Unknown", {r[k][0] for k in ("Top 10 wallets", "Dev wallet", "Mint more coins")} == {"Unknown"})
for name, h in (("no owner", {"pct": 1}), ("only an account, no wallet", {"address": "x", "pct": 1.9}), ("a negative share", {"owner": "a", "pct": -2}), ("more than everything", {"owner": "a", "pct": 101})):
    check(f"holder list with {name} shows Unknown", levels({**full, "topHolders": [h]})["Top 10 wallets"][0] == "Unknown")
try:
    levels({"error": "invalid token mint"})
    check("an error is not a report", False)
except ValueError:
    check("an error is not a report", True)

# GeckoTerminal leaves market_cap_usd empty for most pump.fun coins
token = {"id": "t", "type": "token", "attributes": {"address": CA, "name": "n", "symbol": "S"}}
row = {"attributes": {"transactions": {"h1": {"buyers": 50}}, "reserve_in_usd": "9000", "market_cap_usd": None, "fdv_usd": "90000", "base_token_price_usd": "1"},
       "relationships": {"dex": {"data": {"id": "pumpswap"}}, "base_token": {"data": {"id": "t"}}}}
answer({"data": [row], "included": [token]})
check("runners keep their market cap", [f.cap(c) for c in f.trending(1)] == ["$90K"])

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
    s.conf, s.wallets, s.bag, s.bag_at, s.watch_at, s.tab, s.turn = {"live": True, "clip": True, "bonded": True}, ["w"], None, 0, 0, "", 0
    s.tell = lambda *a, **k: s.said.append(a[0])
    s.danger = lambda c: trader.Trader.danger(s, c)
    return s
trader.time = MagicMock(time=lambda: clock[0], monotonic=lambda: clock[0], sleep=lambda x: None)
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

trader.latest = lambda key, work, done, wait=60: done(work()) or True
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
trader.feed.prices_all = lambda cas: (seen.update(cas) or {}, 0)
s.priced = lambda got: None
for _ in range(2):
    trader.Trader.poll(s)
check("every coin gets its turn", len(seen) == 240)
s, seen, busy = shell(), set(), iter([True, False, True, False, True, False])
s.held = {f"h{i}": 1 for i in range(300)}
trader.latest = lambda key, work, done, wait=60: (work(), True)[1] if next(busy) else False
for _ in range(4):
    trader.Trader.poll(s)
check("a slow network doesn't skip anyone's turn", len(seen) == 300)
trader.latest = lambda key, work, done, wait=60: done(work()) or True

# one failed call costs only its own coins
real_prices = f.prices
def half(cas):
    if "c40" in cas:
        raise OSError("timeout")
    return {c: {"ca": c} for c in cas}
f.prices = half
got, failed = f.prices_all([f"c{i}" for i in range(60)])
check("one failed call keeps the other answers", len(got) == 30 and failed == 30)
f.prices = lambda cas: (_ for _ in ()).throw(OSError())
try:
    f.prices_all(["a"])
    check("no answer at all is an error", False)
except OSError:
    check("no answer at all is an error", True)
f.prices = real_prices
import http.client  # noqa: E402
good_web, f._web = f._web, MagicMock()
f._web.open.side_effect = http.client.IncompleteRead(b"")
try:
    f._open("x", 1, 1)
    check("half an answer is a failed request", False)
except OSError:
    check("half an answer is a failed request", True)
f._web = good_web

# old numbers are never shared as live ones
told, asked_for = [], []
s = shell()
s.tell = lambda *a, **k: told.append(a[0])
s.window.side_effect = lambda *a, **k: asked_for.append("window") or (_ for _ in ()).throw(SystemError())
keep_thread, trader.thread = trader.thread, lambda work, done: done(None)
trader.Trader.callout(s, {"ca": CA, "mc": 5, "image": "", "at": real.monotonic() - 3600})
check("no callout card from an old price", told and not asked_for)
trader.thread = keep_thread
check("a price without a time counts as old", f.stale({}) and not f.stale({"at": real.monotonic()}))

# the clipboard switch, flipped while the text is on its way
s = shell()
s.conf["clip"], s.last_ca, looked = False, None, []
trader.thread = lambda work, done: looked.append(1)
trader.Trader.seen(s, CA, 1)
check("no lookup once sniffing is off", not looked)
s.conf["clip"], s.clips, jobs, out = True, 1, [], []
trader.thread = lambda work, done: jobs.append(work)
trader.feed.prices = lambda cas: out.append(1) or {}
trader.Trader.seen(s, CA, 1)
s.conf["clip"] = False
jobs[0]()
check("a lookup still waiting is dropped when sniffing goes off", not out)
trader.thread = keep_thread

# the alarm uses the time a price arrived
s = shell()
s.danger({**coin(CA, 1, 9000), "at": 1000.0})
s.danger({**coin(CA, .3, 9000), "at": 1190.0})
check("prices 190 seconds apart are not a fast crash", not s.said)
s = shell()
s.danger({**coin(CA, 1, 10000), "at": 1000.0})
s.danger({**coin(CA, .4, 3000), "at": 1010.0})
check("a rug and a crash together ring once", len(s.said) == 1)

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

# pictures come from known places, also after a redirect
f.ONLINE = True
for url, name, want in (("https://cdn.dexscreener.com/a.png", "a known host", True), ("https://evil.example/a.png", "another host", False),
                        ("https://dexscreener.com.evil.example/a.png", "a lookalike host", False), ("http://cdn.dexscreener.com/a.png", "no encryption", False)):
    check(f"pictures: {name}", f.allowed(url, ui.PIC_HOSTS) == want)
import urllib.request  # noqa: E402
f.ONLINE = False
try:
    f._Careful().redirect_request(urllib.request.Request("https://a.example/"), None, 302, "", {}, "https://b.example/")
    check("no redirect is followed once offline", False)
except OSError:
    check("no redirect is followed once offline", True)
f.ONLINE = True
req = urllib.request.Request("https://cdn.dexscreener.com/a.png")
req.hosts = ui.PIC_HOSTS
try:
    f._Careful().redirect_request(req, None, 302, "", {}, "https://evil.example/x.png")
    check("pictures: a redirect elsewhere", False)
except OSError:
    check("pictures: a redirect elsewhere", True)

# bond alerts never ask GLib for a negative wait
waits = []
trader.GLib = MagicMock(timeout_add=lambda ms, fn: waits.append(ms))
s = shell()
s.bonds, s.last_bond = [], -10
for i in range(3):
    trader.Trader.bonded(s, {"ca": str(i), "mc": 30000, "sol": 480})
    clock[0] += .005
check("three bonds at once come ten seconds apart", waits[0] == 1 and 9900 < waits[1] < 10001 and 19900 < waits[2] < 20001)

# a coin that crashed right after bonding gets no "LFG". Real cases from 2027-01-01
for name, c, ping in (("bonded and holding", {"mc": 30300, "sol": 496}, True), ("sold off to $240", {"mc": 240, "sol": 3.9}, False), ("down to $6.2K", {"mc": 6230, "sol": 102}, False),
                      ("paired with another coin, holding", {"mc": 41000, "sol": 0}, True), ("paired with another coin, crashed", {"mc": 191, "sol": 0}, False)):
    waits.clear()
    s = shell()
    s.bonds, s.last_bond = [], -10
    trader.Trader.bonded(s, {"ca": name, **c})
    note = trader.Trader.bonded_coins(s)[0]["note"]
    check(f"bond alert: {name}", bool(waits) == ping and ("crashed" in note) != ping)

# a callout card is really drawn, with and without a line, for a first and a later call
if os.path.exists("/usr/share/fonts/truetype/geist/Geist-Bold.ttf") and os.path.exists("/usr/share/pumpos/capsule.png"):
    from PIL import Image
    trader.time = real
    out = os.path.join(os.environ["HOME"], "card.png")
    c = {"ca": CA, "name": "Kintara", "symbol": "KINS", "mc": 250000, "change": 12, "image": ""}
    for line, before in (("dont fade this one " * 5, None), ("", {"mc": 50000}), ("艾克 lfg", None)):
        trader.Trader.card_picture(c, line, before, out)
        check(f"card drawn: {line[:12] or 'no line'}", Image.open(out).size == (1200, 675))
        os.remove(out)
else:
    print("skip  card drawing needs the PumpOS fonts")
if os.name == "posix":
    f.store("t.json", [1])
    check("saved files are private", os.stat(os.path.expanduser("~/.config/pumpos/t.json")).st_mode & 0o077 == 0)
sys.exit(bad)
