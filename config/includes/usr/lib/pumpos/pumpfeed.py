"""Live pump.fun coins for the PumpOS shell and the `pump` command.

Reads public, keyless APIs: GeckoTerminal (trending, charts), DexScreener (search and prices),
RugCheck (coin checks) and Solana's public RPC (what a public wallet address holds).
They get a coin's address, a search word or a public address. Anything that looks like a private key or
seed phrase is refused before a request is made. Names come from strangers, so they are cleaned here."""
import http.client
import json
import os
import re
import time
import threading
from collections import deque
import unicodedata
import urllib.parse
import urllib.request

CA = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
DEXES = ("pumpswap", "pump-fun")    # GeckoTerminal's names
OURS = ("pumpswap", "pumpfun")      # DexScreener's
GECKO = "https://api.geckoterminal.com/api/v2/networks/solana"
DEXS = "https://api.dexscreener.com"


FAKE = 150
IMAGES = {}    # pictures GeckoTerminal knows and DexScreener does not


ONLINE = True    # the shell's "Live prices" switch: off means no request leaves, whoever asks
AGENT = "PumpOS/1.2"


# Shared by all desktop workers. Refuse excess calls instead of queuing old work.
_LIMITS = {"api.geckoterminal.com": (28, 60), "api.dexscreener.com": (290, 60),
           "api.mainnet-beta.solana.com": (38, 10), "api.rugcheck.xyz": (24, 60)}
_requests = {host: deque() for host in _LIMITS}
_lock = threading.Lock()
generation = 0
worker = threading.local()


def live():
    if getattr(worker, "cli", False) and not load("shell.json", {}).get("live", True):
        return False
    return ONLINE and getattr(worker, "generation", generation) == generation


def budget(host):
    if host not in _LIMITS:
        return
    limit, window = _LIMITS[host]
    with _lock:
        now, q = time.monotonic(), _requests[host]
        while q and now - q[0] >= window:
            q.popleft()
        if len(q) >= limit:
            raise OSError("request limit")
        q.append(now)


class _Careful(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to https, and for pictures only to the same few sites."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not live() or not allowed(newurl, getattr(req, "hosts", None)):
            raise OSError("redirect to another place")
        budget(urllib.parse.urlsplit(newurl).hostname)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.hosts = getattr(req, "hosts", None)
        return new


_web = urllib.request.build_opener(_Careful)


def allowed(url, hosts=None):
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and (hosts is None or any((u.hostname or "") == h or (u.hostname or "").endswith("." + h) for h in hosts))


def _open(req, limit, timeout):
    if not live():
        raise OSError("live prices are off")
    if isinstance(req, urllib.request.Request):
        budget(urllib.parse.urlsplit(req.full_url).hostname)
    try:
        with _web.open(req, timeout=timeout) as r:
            data = r.read(limit + 1)
    except http.client.HTTPException as e:    # an answer cut off halfway is a failed request like any other
        raise OSError("broken answer") from e
    if len(data) > limit:
        raise OSError("answer too large")
    return data


def get(url, limit=4_000_000, hosts=None):
    if not allowed(url, hosts):
        raise ValueError("that place is not allowed")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    req.hosts = hosts
    return _open(req, limit, 12)


_B58RUN = "[1-9A-HJ-NP-Za-km-z]"


def secret(text):
    """Does this look like a private key or a seed phrase? Checked before anything is searched or saved.
    A public address is 32 bytes. So is a raw seed, and nobody can tell those two apart."""
    words = text.lower().split()
    if len(words) >= 12 and sum(w.isalpha() and len(w) <= 10 for w in words) >= 11:
        return True
    if sum("\u3040" <= ch <= "\u9fff" or "\uac00" <= ch <= "\ud7af" for ch in text) >= 12:    # phrases exist in these scripts too
        return True
    if re.search(f"(?<!{_B58RUN}){_B58RUN}{{64,90}}(?!{_B58RUN})", text) or re.search(r"(?i)(?<![0-9a-f])(0x)?[0-9a-f]{64}([0-9a-f]{64})?(?![0-9a-f])", text):
        return True
    return len(re.findall(r"\b\d{1,3}\b", text)) >= 32 and "," in text    # the [12,34,...] file format


def searchable(q):
    """Only send what can be a coin's name, ticker or address. Pieces of a key or a phrase stay here too."""
    q = q.strip()
    if is_ca(q):
        return True
    if not q or secret(q) or len(q) > 48 or len(q.split()) > 6:
        return False
    # a long word mixing capitals, small letters and digits is a piece of a key, not a name
    return not any(len(w) >= 16 and re.search("[a-z]", w) and re.search("[A-Z]", w) and re.search("[0-9]", w) for w in q.split())


def load(name, default):
    try:
        with open(os.path.expanduser(f"~/.config/pumpos/{name}"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def store(name, value):
    p = os.path.expanduser(f"~/.config/pumpos/{name}")
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    # only this user may read what they hold and watch
    with open(os.open(p + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(p + ".new", p)


def clean(s, n=32):
    """Drop control, escape and direction characters: a coin name can't touch the terminal or layout."""
    s = "".join(c for c in str(s or "") if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp"))
    return " ".join(s.split())[:n]


def real(v):
    """Is this a number the service really gave, not a gap?"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def num(v):
    try:
        n = float(v)
        return n if real(n) and not isinstance(v, bool) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def numeric(v):
    # GeckoTerminal returns decimal strings. Empty fields and booleans aren't zero.
    if not isinstance(v, str):
        return real(v)
    try:
        return real(float(v))
    except ValueError:
        return False


def cap(c):
    return usd(c["mc"]) if num(c.get("mc")) > 0 else "Unknown"


def volume(c):
    return usd(c["volume"]) if c.get("volume_known", True) and real(c.get("volume")) else "Unknown"


def change(c):
    return pct(c["change"]) if c.get("change_known", True) and real(c.get("change")) else "Unknown"


def age(seconds):
    if not real(seconds) or seconds < 0:
        return "Unknown"
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        if seconds >= size or size == 1:
            return f"{int(seconds / size)}{unit}"


def flow(c):
    def count(k):
        n = c.get(k)
        return str(n) if isinstance(n, int) and not isinstance(n, bool) and n >= 0 else "Unknown"
    return f"5m   {count('buys')} buys   {count('sells')} sells"


def usd(v):
    v = num(v)
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= size * .9995:
            v /= size
            return f"${v:,.0f}{unit}" if v >= 100 else f"${v:.3g}{unit}"
    return f"${v:.0f}"


def price(v):
    v = num(v)
    if v >= 1:
        return f"${v:,.2f}"
    return f"${v:.10f}".rstrip("0").rstrip(".") if v else "$0"


def pct(v):
    v = num(v)
    sign = "+" if v >= 0 else "\u2212"
    return f"{sign}{abs(v):,.0f}%" if abs(v) >= 1000 else f"{sign}{abs(v):.1f}%"


def trending(n=12):
    """pump.fun coins people are trading this hour. Pools with few buyers or no money are left out."""
    out, seen = [], set()
    for page in (1, 2):
        d = json.loads(get(f"{GECKO}/trending_pools?include=base_token&duration=1h&page={page}"))
        tokens = {t["id"]: t["attributes"] for t in d.get("included", []) if t.get("type") == "token"}
        for p in d.get("data", []):
            a, rel = p["attributes"], p["relationships"]
            if rel["dex"]["data"]["id"] not in DEXES:
                continue
            tok = tokens.get(rel["base_token"]["data"]["id"], {})
            ca = tok.get("address", "")
            if not is_ca(ca) or ca in seen:
                continue
            if num(a["transactions"]["h1"].get("buyers")) < 20 or num(a.get("reserve_in_usd")) < 3000:
                continue
            # real coins measured 3 to 13 times their pool, fakes 279 and 1403: past 150 the market cap is made up
            if num(a.get("market_cap_usd") or a.get("fdv_usd")) > FAKE * num(a.get("reserve_in_usd")):
                continue
            seen.add(ca)
            if tok.get("image_url"):
                if len(IMAGES) > 2000:
                    IMAGES.clear()
                IMAGES[ca] = tok["image_url"]
            delta = (a.get("price_change_percentage") or {}).get("h1")
            vol = (a.get("volume_usd") or {}).get("h1")
            out.append({"at": time.monotonic(), "ca": ca, "name": clean(tok.get("name")), "symbol": clean(tok.get("symbol"), 14),
                        "price": num(a.get("base_token_price_usd")), "mc": num(a.get("market_cap_usd") or a.get("fdv_usd")),    # often only the second one. Every pump.fun coin has its full supply out, so they are equal

                        "change_known": numeric(delta), "change": num(delta), "volume": num(vol), "volume_known": numeric(vol),
                        "image": tok.get("image_url") or ""})
        if len(out) >= n:
            break
    return out[:n]


def search(q, n=6):
    """Find coins by name, ticker or contract. Only pump.fun coins are returned."""
    q = q.strip()
    if not searchable(q):
        raise ValueError("not something to search for")
    exact = is_ca(q)
    url = f"{DEXS}/latest/dex/tokens/{q}" if exact else f"{DEXS}/latest/dex/search?q={urllib.parse.quote(q)}"
    best = {}
    for p in json.loads(get(url)).get("pairs") or []:
        c = _pair(p)
        if p.get("chainId") != "solana" or p.get("dexId") not in OURS or not is_ca(c["ca"]):
            continue
        # an address also finds coins that only use it as their trading pair
        if exact and c["ca"] != q:
            continue
        # an empty pool can show any market cap, so a name search skips coins with no money or trades
        if not exact and (c["liq"] < 500 and c["volume"] < 50 or c["dex"] == "pumpswap" and (c["mc"] or num(p.get("fdv"))) > FAKE * c["liq"]):
            continue
        if c["ca"] not in best or best[c["ca"]]["liq"] < c["liq"]:
            best[c["ca"]] = c
    return sorted(best.values(), key=lambda c: -c["volume"])[:n]


WSOL = "So11111111111111111111111111111111111111112"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def is_ca(s):
    """True for a 32-byte Solana address. A private key is 64 bytes, so it never passes."""
    if not isinstance(s, str) or not CA.fullmatch(s):
        return False
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    return len(s) - len(s.lstrip("1")) + (n.bit_length() + 7) // 8 == 32


def find_ca(text):
    """The one contract address in a copied text, or None if there is none or more than one."""
    # no secret() here: an ordinary chat message has twelve short words too. Only the address leaves, and a key never passes as one
    if not text or len(text) > 3000:
        return None
    found = {w for w in re.findall(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])", text) if is_ca(w)}
    return found.pop() if len(found) == 1 else None


SOL = {"usd": 0.0}    # learned from any pair quoted in SOL


def _better(a, b):
    """Is pool a a better source than b? pump.fun's own pools always win: anyone can open a pool
    elsewhere and make it show any price."""
    return (a["dex"] in OURS, a["liq"]) > (b["dex"] in OURS, b["liq"])


def _pair(p):
    t = p.get("baseToken") or {}
    trades = (p.get("txns") or {}).get("m5") or {}
    liq = (p.get("liquidity") or {}).get("usd")
    delta = (p.get("priceChange") or {}).get("h1")
    vol = (p.get("volume") or {}).get("h1")
    if (p.get("quoteToken") or {}).get("address") == WSOL and num(p.get("priceNative")) > 0 and num(p.get("priceUsd")) > 0:
        SOL["usd"] = num(p["priceUsd"]) / num(p["priceNative"])
    return {"at": time.monotonic(), "ca": t.get("address", ""), "name": clean(t.get("name")), "symbol": clean(t.get("symbol"), 14),
            "liq": num(liq), "liq_known": real(liq) and liq >= 0, "price": max(0, num(p.get("priceUsd"))),
            "buys": trades.get("buys"), "sells": trades.get("sells"), "change_known": numeric(delta),
            "mc": max(0, num(p.get("marketCap"))), "change": num(delta),
            "volume": num(vol), "volume_known": numeric(vol), "image": (p.get("info") or {}).get("imageUrl") or IMAGES.get(t.get("address"), ""),
            "pair": p.get("pairAddress") or "", "dex": p.get("dexId") or "", "sol": max(0, num(p.get("priceNative"))) * 1e9 if (p.get("quoteToken") or {}).get("address") == WSOL else 0,
            "day": num((p.get("volume") or {}).get("h24")), "born": num(p.get("pairCreatedAt")) / 1000}


def curve(c):
    """How far a coin is along pump.fun's bonding curve, 0 to 100, or None once it has bonded.
    The curve starts at 30 virtual SOL and ends 85 later; market cap in SOL is v*v/32.19.
    Coins paired with something other than SOL have no "sol", so nothing is claimed about them."""
    if c.get("dex") != "pumpfun" or num(c.get("sol")) <= 0:
        return None
    return max(0.0, min(99.0, ((c["sol"] * 32.19) ** .5 - 30) / 85 * 100))


BONDS_AT = 115 ** 2 / 32.19    # market cap in SOL at the end of the curve


def crashed(c):
    """Has a coin that just bonded already lost more than half of what it bonded at? Plenty are sold off within seconds."""
    return c["sol"] < BONDS_AT / 2 if c.get("sol") else c["mc"] < 10_000


def prices(cas):
    """Current numbers for up to 30 coins in one call, from each coin's deepest pool."""
    best = {}
    for p in json.loads(get(f"{DEXS}/tokens/v1/solana/{','.join(list(cas)[:30])}")):
        c = _pair(p)
        if c["ca"] in cas and (c["ca"] not in best or _better(c, best[c["ca"]])):
            best[c["ca"]] = c
    now = time.monotonic()    # when these numbers arrived, for the alarm
    for c in best.values():
        c["at"] = now
    return best


def prices_all(cas):
    """prices() for any number of coins. One failed call costs only its own 30. Returns (numbers, coins not answered for)."""
    cas, got, failed = list(cas), {}, 0
    for k in range(0, len(cas), 30):
        try:
            got.update(prices(set(cas[k:k + 30])))
        except Exception:    # no answer, half an answer or nonsense
            failed += len(cas[k:k + 30])
    if cas and failed == len(cas):
        raise OSError("no prices")
    return got, failed


def stale(c, limit=60):
    """Is this price too old to show or share as the current one?"""
    stamp = c.get("at")
    return not real(stamp) or not 0 <= time.monotonic() - stamp <= limit


def quote_time(c):
    """A card may be pasted hours later. Date the quote, not the paste or redraw."""
    if not real(c.get("at")) or c["at"] > time.monotonic():
        return "Unknown"
    when = time.time() - (time.monotonic() - c["at"])
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(when))


def checks(ca):
    """Facts about a coin from RugCheck: list of (label, value, level) with level up, warn or down.
    What the report doesn't say is shown as Unknown. Missing must never look like safe."""
    j = json.loads(get(f"https://api.rugcheck.xyz/v1/tokens/{ca}/report"))
    if not isinstance(j, dict) or j.get("mint") != ca:
        raise ValueError("no report for this coin")
    unknown = ("Unknown", "warn")

    def power(key):
        v = j.get(key, "")
        return ("No", "up") if v is None else ("Yes, dev can", "down") if isinstance(v, str) and len(v) >= 32 else unknown
    out = [("Mint more coins", *power("mintAuthority")), ("Freeze wallets", *power("freezeAuthority"))]

    known = j.get("knownAccounts") or {}
    pools = {k for k, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
    for m in j.get("markets") or []:
        pools.update(str(m.get(k)) for k in ("pubkey", "liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount") if isinstance(m.get(k), str))
    wallets, whole = {}, True    # one wallet can hold a coin in several accounts
    for h in j.get("topHolders") or []:
        if h.get("owner") not in pools and h.get("address") not in pools:
            who = h.get("owner")    # without it, one wallet with many accounts would look like many holders
            whole = whole and bool(who) and real(h.get("pct")) and 0 <= h["pct"] <= 100
            wallets[who] = wallets.get(who, 0) + num(h.get("pct"))
    whole = whole and sum(wallets.values()) <= 100.0001
    if wallets and whole:
        top10 = sum(sorted(wallets.values(), reverse=True)[:10])
        out.append(("Top 10 wallets", f"{top10:.1f}%", "up" if top10 < 20 else "warn" if top10 < 35 else "down"))
    else:
        out.append(("Top 10 wallets", *unknown))

    supply = num((j.get("token") or {}).get("supply"))
    dev = None
    if j.get("creator"):
        if real(j.get("creatorBalance")) and 0 <= j["creatorBalance"] <= supply and supply > 0:
            dev = j["creatorBalance"] / supply * 100
        if whole and j["creator"] in wallets:
            dev = max(dev or 0, wallets[j["creator"]])
    out.append(("Dev wallet", *unknown) if dev is None else
               ("Dev wallet", f"{dev:.1f}%" if dev >= .05 else "0%", "up" if dev < 3 else "warn" if dev < 8 else "down"))
    made = len(j.get("creatorTokens") or [])
    if made:
        out.append(("Dev's other coins", str(made), "up" if made < 3 else "warn" if made < 15 else "down"))
    if j.get("rugged"):
        out.insert(0, ("RugCheck says", "Rugged", "down"))
    meta = j.get("tokenMeta") or {}
    return {"at": time.monotonic(), "rows": out, "name": clean(meta.get("name")), "symbol": clean(meta.get("symbol"), 14)}


def twins(c):
    """Other live coins with the same ticker. Returns (how many, the busiest one that beats c, or None)."""
    rest = [o for o in vamps(c["symbol"]) if o["ca"] != c["ca"]]
    return len(rest), rest[0] if rest and rest[0]["day"] > c.get("day", 0) * 1.5 else None


def vamps(symbol):
    """Every live coin using a ticker, busiest first. Ranked by a day's trading, because an
    empty pool can show any market cap."""
    best = {}
    if not searchable(symbol):
        return []
    for p in json.loads(get(f"{DEXS}/latest/dex/search?q={urllib.parse.quote(symbol)}")).get("pairs") or []:
        o = _pair(p)
        if p.get("chainId") == "solana" and is_ca(o["ca"]) and o["symbol"].lower() == symbol.lower() and o["liq"] >= 1000 and o["day"] >= 500:
            if o["ca"] not in best or best[o["ca"]]["day"] < o["day"]:
                best[o["ca"]] = o
    return sorted(best.values(), key=lambda o: -o["day"])


_charts = {}


def chart(pair):
    """Closing prices for the last hour, one a minute, oldest first."""
    if not is_ca(pair or ""):
        return []
    at, pts = _charts.get(pair, (-1e9, []))
    if live() and 0 <= time.monotonic() - at < 60:    # looking at a coin again within a minute is not worth a request
        return pts
    rows = json.loads(get(f"{GECKO}/pools/{pair}/ohlcv/minute?aggregate=1&limit=60"))["data"]["attributes"]["ohlcv_list"]
    pts = [num(r[4]) for r in sorted(rows) if len(r) > 4 and num(r[4]) > 0]
    if len(_charts) > 60:
        _charts.clear()
    _charts[pair] = (time.monotonic(), pts)
    return pts


RPC = "https://api.mainnet-beta.solana.com"
TOKEN_PROGRAMS = ("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb", "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")


def _rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    j = json.loads(_open(urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": AGENT}), 20_000_000, 15))
    if "result" not in j:
        raise OSError("rpc refused")
    return j["result"]["value"]


MOST = 3000    # coins priced per wallet check; a wallet with more says so


def bags(wallets):
    """What public addresses hold: coins worth $1 or more that could be sold, biggest first, and SOL."""
    held, sol = {}, 0.0
    for w in wallets:
        sol += num(_rpc("getBalance", [w])) / 1e9
        for prog in TOKEN_PROGRAMS:
            for a in _rpc("getTokenAccountsByOwner", [w, {"programId": prog}, {"encoding": "jsonParsed"}]):
                i = a["account"]["data"]["parsed"]["info"]
                n = num(i["tokenAmount"].get("uiAmountString"))
                if n > 0 and num(i["tokenAmount"].get("decimals")) > 0:
                    held[i["mint"]] = held.get(i["mint"], 0) + n
    mints = [c for c in held if c != WSOL and is_ca(c)]
    cas = mints[:MOST]
    now, failed = prices_all(cas)
    # airdropped scam coins have no money in their pool, so their "value" can't be sold
    coins = [{**c, "amount": held[ca], "value": held[ca] * c["price"]} for ca, c in now.items()
             if held[ca] * c["price"] >= 1 and c["liq"] >= 500 and c["day"] > 0]
    return {"coins": sorted(coins, key=lambda c: -c["value"]), "sol": sol + held.get(WSOL, 0),
            "held": set(mints), "skipped": len(mints) - len(cas) + failed}


def parse_mc(s):
    """'1.5m', '$250k' or '90000' as a number, else 0."""
    m = re.fullmatch(r"\$?\s*([0-9]*\.?[0-9]+)\s*([kmb]?)", s.strip().lower().replace(",", ""))
    return num(float(m[1]) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[m[2]]) if m else 0


def coin_url(ca):
    return f"https://pump.fun/coin/{ca}"
