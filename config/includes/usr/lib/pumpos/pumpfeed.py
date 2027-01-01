"""Live pump.fun coins for the PumpOS shell and the `pump` command.

Reads public, keyless APIs: GeckoTerminal (trending, charts), DexScreener (search and prices),
RugCheck (coin checks) and Solana's public RPC (what a public wallet address holds).
They get a coin's address, a search word or a public address, never a private key. Names come from strangers, so they are cleaned here."""
import json
import os
import re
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


def get(url, limit=4_000_000):
    if not url.startswith("https://"):
        raise ValueError("https only")
    req = urllib.request.Request(url, headers={"User-Agent": "PumpOS/1.2.1", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return r.read(limit)


def load(name, default):
    try:
        with open(os.path.expanduser(f"~/.config/pumpos/{name}"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def store(name, value):
    p = os.path.expanduser(f"~/.config/pumpos/{name}")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".new", "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(p + ".new", p)


def clean(s, n=32):
    """Drop control, escape and direction characters: a coin name can't touch the terminal or layout."""
    s = "".join(c for c in str(s or "") if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp"))
    return " ".join(s.split())[:n]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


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
            if not CA.match(ca) or ca in seen:
                continue
            if num(a["transactions"]["h1"].get("buyers")) < 20 or num(a.get("reserve_in_usd")) < 3000:
                continue
            # real coins measured 3 to 13 times their pool, fakes 279 and 1403: past 150 the market cap is made up
            if num(a.get("market_cap_usd") or a.get("fdv_usd")) > FAKE * num(a.get("reserve_in_usd")):
                continue
            seen.add(ca)
            if tok.get("image_url"):
                IMAGES[ca] = tok["image_url"]
            out.append({"ca": ca, "name": clean(tok.get("name")), "symbol": clean(tok.get("symbol"), 14),
                        "price": num(a["base_token_price_usd"]), "mc": num(a.get("market_cap_usd") or a.get("fdv_usd")),
                        "change": num(a["price_change_percentage"].get("h1")), "volume": num(a["volume_usd"].get("h1")),
                        "image": tok.get("image_url") or ""})
        if len(out) >= n:
            break
    return out[:n]


def search(q, n=6):
    """Find coins by name, ticker or contract. Only pump.fun coins are returned."""
    q = q.strip()
    url = f"{DEXS}/latest/dex/tokens/{q}" if CA.match(q) else f"{DEXS}/latest/dex/search?q={urllib.parse.quote(q)}"
    best = {}
    for p in json.loads(get(url)).get("pairs") or []:
        c = _pair(p)
        if p.get("chainId") != "solana" or p.get("dexId") not in ("pumpswap", "pumpfun") or not CA.match(c["ca"]):
            continue
        # an empty pool can show any market cap, so a name search skips coins with no money or trades
        if not CA.match(q) and (c["liq"] < 500 and c["volume"] < 50 or c["dex"] == "pumpswap" and c["mc"] > FAKE * c["liq"]):
            continue
        if c["ca"] not in best or best[c["ca"]]["liq"] < c["liq"]:
            best[c["ca"]] = c
    return sorted(best.values(), key=lambda c: -c["volume"])[:n]


WSOL = "So11111111111111111111111111111111111111112"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def is_ca(s):
    """True for a 32-byte Solana address. A private key is 64 bytes, so it never passes."""
    if not CA.match(s):
        return False
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    return len(s) - len(s.lstrip("1")) + (n.bit_length() + 7) // 8 == 32


def find_ca(text):
    """The one contract address in a copied text, or None if there is none or more than one."""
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
    t = p.get("baseToken", {})
    if (p.get("quoteToken") or {}).get("address") == WSOL and num(p.get("priceNative")) and num(p.get("priceUsd")):
        SOL["usd"] = num(p["priceUsd"]) / num(p["priceNative"])
    return {"ca": t.get("address", ""), "name": clean(t.get("name")), "symbol": clean(t.get("symbol"), 14),
            "liq": num((p.get("liquidity") or {}).get("usd")), "price": num(p.get("priceUsd")),
            "mc": num(p.get("marketCap") or p.get("fdv")), "change": num((p.get("priceChange") or {}).get("h1")),
            "volume": num((p.get("volume") or {}).get("h1")), "image": (p.get("info") or {}).get("imageUrl") or IMAGES.get(t.get("address"), ""),
            "pair": p.get("pairAddress") or "", "dex": p.get("dexId") or "", "sol": num(p.get("priceNative")) * 1e9 if (p.get("quoteToken") or {}).get("address") == WSOL else 0,
            "day": num((p.get("volume") or {}).get("h24")), "born": num(p.get("pairCreatedAt")) / 1000}


def curve(c):
    """How far a coin is along pump.fun's bonding curve, 0 to 100, or None once it has bonded.
    The curve starts at 30 virtual SOL and ends 85 later; market cap in SOL is v*v/32.19.
    Coins paired with something other than SOL have no "sol", so nothing is claimed about them."""
    if c.get("dex") != "pumpfun" or not c.get("sol"):
        return None
    return max(0.0, min(99.0, ((c["sol"] * 32.19) ** .5 - 30) / 85 * 100))


def prices(cas):
    """Current numbers for up to 30 coins in one call, from each coin's deepest pool."""
    best = {}
    for p in json.loads(get(f"{DEXS}/tokens/v1/solana/{','.join(list(cas)[:30])}")):
        c = _pair(p)
        if c["ca"] in cas and (c["ca"] not in best or _better(c, best[c["ca"]])):
            best[c["ca"]] = c
    return best


def checks(ca):
    """Facts about a coin from RugCheck: list of (label, value, level) with level up, warn or down."""
    j = json.loads(get(f"https://api.rugcheck.xyz/v1/tokens/{ca}/report"))
    known = j.get("knownAccounts") or {}
    pools = {k for k, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
    for m in j.get("markets") or []:
        pools.update(str(m.get(k)) for k in ("pubkey", "liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount") if isinstance(m.get(k), str))
    top = [h for h in j.get("topHolders") or [] if h.get("owner") not in pools and h.get("address") not in pools]
    top10 = sum(num(h.get("pct")) for h in top[:10])
    dev = sum(num(h.get("pct")) for h in top if h.get("owner") == j.get("creator"))
    made = len(j.get("creatorTokens") or [])
    out = [("Mint more coins", "No" if not j.get("mintAuthority") else "Yes, dev can", "up" if not j.get("mintAuthority") else "down"),
           ("Freeze wallets", "No" if not j.get("freezeAuthority") else "Yes, dev can", "up" if not j.get("freezeAuthority") else "down")]
    if top:
        out.append(("Top 10 wallets", f"{top10:.1f}%", "up" if top10 < 20 else "warn" if top10 < 35 else "down"))
        out.append(("Dev wallet", f"{dev:.1f}%" if dev >= .05 else "0%", "up" if dev < 3 else "warn" if dev < 8 else "down"))
    if made:
        out.append(("Dev's other coins", str(made), "up" if made < 3 else "warn" if made < 15 else "down"))
    if j.get("rugged"):
        out.insert(0, ("RugCheck says", "Rugged", "down"))
    meta = j.get("tokenMeta") or {}
    return {"rows": out, "name": clean(meta.get("name")), "symbol": clean(meta.get("symbol"), 14)}


def twins(c):
    """Other live coins with the same ticker. Returns (how many, the busiest one that beats c, or None)."""
    rest = [o for o in vamps(c["symbol"]) if o["ca"] != c["ca"]]
    return len(rest), rest[0] if rest and rest[0]["day"] > c.get("day", 0) * 1.5 else None


def vamps(symbol):
    """Every live coin using a ticker, busiest first. Ranked by a day's trading, because an
    empty pool can show any market cap."""
    best = {}
    for p in json.loads(get(f"{DEXS}/latest/dex/search?q={urllib.parse.quote(symbol)}")).get("pairs") or []:
        o = _pair(p)
        if p.get("chainId") == "solana" and CA.match(o["ca"]) and o["symbol"].lower() == symbol.lower() and o["liq"] >= 1000 and o["day"] >= 500:
            if o["ca"] not in best or best[o["ca"]]["day"] < o["day"]:
                best[o["ca"]] = o
    return sorted(best.values(), key=lambda o: -o["day"])


def chart(pair):
    """Closing prices for the last hour, one a minute, oldest first."""
    if not CA.match(pair or ""):
        return []
    rows = json.loads(get(f"{GECKO}/pools/{pair}/ohlcv/minute?aggregate=1&limit=60"))["data"]["attributes"]["ohlcv_list"]
    return [num(r[4]) for r in sorted(rows)]


RPC = "https://api.mainnet-beta.solana.com"
TOKEN_PROGRAMS = ("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb", "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")


def _rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "PumpOS/1.2.1"})
    with urllib.request.urlopen(req, timeout=15) as r:
        j = json.loads(r.read(20_000_000))
    if "result" not in j:
        raise OSError("rpc refused")
    return j["result"]["value"]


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
    now, cas = {}, [c for c in held if c != WSOL][:240]
    for k in range(0, len(cas), 30):
        now.update(prices(set(cas[k:k + 30])))
    # airdropped scam coins have no money in their pool, so their "value" can't be sold
    coins = [{**c, "amount": held[ca], "value": held[ca] * c["price"]} for ca, c in now.items()
             if held[ca] * c["price"] >= 1 and c["liq"] >= 500 and c["day"] > 0]
    return {"coins": sorted(coins, key=lambda c: -c["value"]), "sol": sol + held.get(WSOL, 0)}


def parse_mc(s):
    """'1.5m', '$250k' or '90000' as a number, else 0."""
    m = re.fullmatch(r"\$?\s*([0-9]*\.?[0-9]+)\s*([kmb]?)", s.strip().lower().replace(",", ""))
    return float(m[1]) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[m[2]] if m else 0


def coin_url(ca):
    return f"https://pump.fun/coin/{ca}"
