"""The parts of the shell made for traders.

Copy a contract address in any app and the coin comes up with its checks. Watch coins and get
told when they move, or when the money leaves. Add a public address and see your bags.
See new launches that are catching on, and hear about a coin when it bonds. Make a callout card and keep the record.
Pin a coin and it becomes an app on the desktop."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Notify", "0.7")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Notify  # noqa: E402
import pumpfeed as feed  # noqa: E402
from ui import CACHE, btn, coin_pic, icon, lab, latest, pack, pic_file, run, spark, thread, tidy_pics, web  # noqa: E402

MOVE = 0.25          # tell the user when a watched coin moved this much since the last alert
DRAIN = 0.40         # the pool lost this much of its money in three minutes: the coin may be getting rugged
CRASH = 0.50         # or the price did
HEAT = 45            # a launch counts as catching on from this market cap in SOL (they start at 28)
LIVE_WS = "wss://pumpportal.fun/api/data"


class Trader:
    def start_trader(self):
        Notify.init("PumpOS")
        self.watch = feed.load("watch.json", {})
        self.calls = feed.load("calls.json", [])
        self.now, self.bonds, self.notes, self.last_ca, self.last_bond, self.ws = {}, [], [], None, -10, None
        self.past, self.alarmed, self.held, self.at, self.clips = {}, {}, {}, {}, 0
        self.bag_at, self.watch_at, self.turn = 0, -1e9, 0
        self.fresh, self.hot = deque(maxlen=500), []
        self.wallets, self.bag, self.bag_state = feed.load("wallets.json", []), None, ""
        clip = self.clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.connect("owner-change", lambda *_: self.copied())
        GLib.timeout_add_seconds(10, self.poll)
        self.poll()
        GLib.timeout_add_seconds(45, self.poll_bags)
        self.poll_bags()
        GLib.timeout_add_seconds(20, self.poll_fresh)
        thread(tidy_pics, lambda _r: None)
        GLib.timeout_add_seconds(6 * 3600, lambda: (thread(tidy_pics, lambda _r: None), True)[1])
        threading.Thread(target=self.listen, daemon=True).start()

    # ---- copy a CA anywhere
    def copied(self):
        self.clips += 1    # whatever was copied before this no longer counts
        mine = self.clips
        if self.conf["clip"] and self.conf["live"]:
            self.clip.request_text(lambda _c, text: self.seen(text, mine) if mine == self.clips else None)

    def seen(self, text, mine):
        if not (self.conf["clip"] and self.conf["live"]):
            return    # switched off while the text was on its way
        ca = feed.find_ca(text or "")
        if not ca or ca == getattr(self, "own", None):
            self.own = None
            return
        if self.last_ca and self.last_ca[0] == ca and time.time() - self.last_ca[1] < 3:
            return
        self.last_ca = (ca, time.time())
        def got(c):
            # a copied wallet is an address too: stay quiet unless it is a coin. A slow answer must not
            # replace a newer copy, or close a window the user is typing in.
            if c and mine == self.clips and self.conf["clip"] and self.conf["live"] and not (self.modal and self.modal.kind in ("wallet", "goal", "callout", "search")):
                self.coin_panel(ca, c, quiet=True)
        def look():
            # asked again right before it leaves: the switch may have been flipped since
            return feed.prices({ca}).get(ca) if mine == self.clips and self.conf["clip"] and self.conf["live"] else None
        thread(look, got)

    def coin_panel(self, ca, c=None, quiet=False):
        """The coin, its checks, and what you can do with it. quiet: don't take the keyboard."""
        W = 400
        m, box = self.window("coin", W, 10)
        if quiet:
            m.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
            m.set_focus_on_map(False)
        box.set_spacing(12)
        box.set_border_width(1)
        top = Gtk.Box(spacing=12)
        for side in ("start", "end", "top"):
            getattr(top, f"set_margin_{side}")(16)
        im = Gtk.Image()
        coin_pic((c or {}).get("image", ""), 52, im)
        name, sym = lab((c or {}).get("name") or "Cooking\u2026", "big", width=20), lab("", "mid")
        names = pack(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), name, sym)
        mc, ch = lab("", "big", xalign=1), lab("", "up", xalign=1)
        nums = pack(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), mc, ch)
        pack(top, im)
        top.pack_start(names, True, True, 0)
        top.pack_end(nums, False, False, 0)
        facts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        facts.get_style_context().add_class("box")
        facts.set_margin_start(16)
        facts.set_margin_end(16)
        pack(facts, lab("Doing your DYOR\u2026", "small", "dim"))
        state = {"c": c, "deep": False}
        line = Gtk.Box()
        line.set_margin_start(16)
        line.set_margin_end(16)
        line.set_no_show_all(True)
        extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        extra.set_margin_start(30)
        extra.set_margin_end(30)
        extra.set_no_show_all(True)

        def fact(label, value, level, go=None):
            r = Gtk.Box()
            r.pack_start(lab(label, "small", "mid"), True, True, 0)
            r.pack_end(btn(lab(value, "small", level), "plain", go) if go else lab(value, "small", level), False, False, 0)
            extra.pack_start(r, False, False, 0)
            extra.set_no_show_all(False)
            extra.show_all()

        def deeper(c):
            """Once the numbers are in: the hour's chart, the curve, your bag and coins with the same ticker."""
            if state["deep"] or "pair" not in c or not self.conf["live"]:
                return
            state["deep"] = True
            done = feed.curve(c)
            if done is not None:
                fact("Bonding curve", f"{done:.0f}%", "up" if done >= 50 else "mid")
            mine = next((b for b in (self.bag or {}).get("coins", []) if b["ca"] == ca), None)
            if mine:
                fact("Your bag", feed.usd(mine["value"]), "sym")
            def drawn(pts):
                if pts and len(pts) > 4 and self.modal is m:
                    line.pack_start(spark(pts, W - 34, 64), True, True, 0)
                    line.set_no_show_all(False)
                    line.show_all()
            def same(r):
                if not r or self.modal is not m:
                    return
                n, top = r
                if top:
                    fact("Might be a vamp", f"Busier one at {feed.usd(top['mc'])} \u2192", "warn", lambda: self.coin_panel(top["ca"], top))
                elif n:
                    fact("Vamps", f"{n} found, this is the main one", "up")
            thread(lambda: feed.chart(c["pair"]), drawn)
            thread(lambda: feed.twins(c), same)

        def fill(c):
            if not c or self.modal is not m:
                if self.modal is m and not state["c"]:
                    name.set_text("No trades found, ser")
                    sym.set_text(f"{ca[:6]}\u2026{ca[-6:]}")
                return
            state["c"] = c
            name.set_text(c["name"] or c["symbol"])
            sym.set_text(c["symbol"])
            mc.set_text(feed.usd(c["mc"]))
            old = feed.stale(c, 90)
            ch.set_text("old price" if old else f"{feed.pct(c['change'])} 1h")
            ctx = ch.get_style_context()
            ctx.remove_class("down")
            ctx.remove_class("up")
            if not old:
                ctx.add_class("up" if c["change"] >= 0 else "down")
            if c["image"]:
                coin_pic(c["image"], 52, im)
            if not old:
                deeper(c)

        def checked(r):
            if self.modal is not m:
                return
            for k in facts.get_children():
                k.destroy()
            if not r:
                pack(facts, lab("Checks are down right now. Careful, ser.", "small", "dim"))
            else:
                if not state["c"] and r["name"]:
                    name.set_text(r["name"])
                for label, value, level in r["rows"]:
                    line = Gtk.Box()
                    line.pack_start(lab(label, "small", "mid"), True, True, 0)
                    line.pack_end(lab(value, "small", level), False, False, 0)
                    pack(facts, line)
            facts.show_all()

        def need(fn):
            return lambda: state["c"] and fn(state["c"])
        big = btn("Ape page on pump.fun", "green", lambda: (self.close(), web(feed.coin_url(ca))), "Opens the coin page. Nothing is bought until you buy it there. Super+B")
        big.set_margin_start(16)
        big.set_margin_end(16)
        acts = Gtk.Box(spacing=8, homogeneous=True)
        for side in ("start", "end", "bottom"):
            getattr(acts, f"set_margin_{side}")(16)
        for text, fn in (("Fade" if ca in self.watch else "Watch", need(self.toggle_watch)), ("Callout", need(self.callout)),
                         ("Pin", need(self.pin)), ("Copy", lambda: self.copy(ca))):
            acts.pack_start(btn(text, "ghost", fn), True, True, 0)
        pack(box, top, line, facts, extra, big, acts)
        fill(c)
        g = self.geo
        x, y = g.x + g.width - W - 24, g.y + 84 + 24
        if quiet:
            m.set_accept_focus(False)
            m.show_all()
            m.move(x, y)
            over = {"in": False, "left": 14}
            m.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
            m.connect("enter-notify-event", lambda *_: over.update({"in": True}))
            m.connect("leave-notify-event", lambda _w, e: over.update({"in": e.detail == Gdk.NotifyType.INFERIOR, "left": 5}))
            def tick():
                if self.modal is not m:
                    return False
                if not over["in"]:
                    over["left"] -= 1
                if over["left"] <= 0:
                    self.close()
                    return False
                return True
            GLib.timeout_add_seconds(1, tick)
        else:
            self.reveal(m, x, y)
        if self.conf["live"]:
            if not c or "pair" not in c or feed.stale(c):
                thread(lambda: feed.prices({ca}).get(ca), lambda r: fill(r and {**r, "image": r["image"] or (state["c"] or {}).get("image", "")}))
            thread(lambda: feed.checks(ca), checked)
        else:
            checked(None)

    def copy(self, ca):
        self.own = ca
        self.clip.set_text(ca, -1)
        self.close()

    # ---- notifications
    def tell(self, title, body, ca, image="", urgent=False):
        def show(pb):
            n = Notify.Notification.new(title, GLib.markup_escape_text(body), None if pb else "pumpos")
            if pb:
                n.set_image_from_pixbuf(pb)
            n.add_action("default", "Open", lambda *_: self.coin_panel(ca))
            n.add_action("open", "Ape page", lambda *_: web(feed.coin_url(ca)))
            n.set_timeout(0 if urgent else 9000)
            if urgent:
                n.set_urgency(Notify.Urgency.CRITICAL)
            self.notes = self.notes[-9:] + [n]   # the buttons stop working if this is collected
            try:
                n.show()
            except GLib.Error:
                pass
        # an alarm can't wait for a picture to download
        if image.startswith("https://") and not urgent:
            thread(lambda: GdkPixbuf.Pixbuf.new_from_file_at_scale(pic_file(image), 64, 64, False), show)
        else:
            show(None)

    def bonded_coins(self):
        """These keep the number from the moment they bonded, so they say so."""
        return [{**b, "note": "bonded, then crashed" if feed.crashed(b) else "when it bonded"} for b in self.bonds]

    # ---- watchlist
    def watch_coins(self):
        out = []
        for ca, w in reversed(self.watch.items()):
            c = {**w, **self.now.get(ca, {}), "image": self.now.get(ca, {}).get("image") or w.get("image", "")}
            if time.monotonic() - self.at.get(ca, -1e9) > 90:
                c["note"] = "old price"
            out.append(c)
        return out

    def toggle_watch(self, c):
        ca = c["ca"]
        if ca in self.watch:
            del self.watch[ca]
            self.close()
        else:
            self.watch[ca] = {k: c.get(k, 0) for k in ("ca", "name", "symbol", "mc", "change", "image")} | {"mark": c["mc"], "goal": 0}
            self.ask_goal(self.watch[ca])
        feed.store("watch.json", self.watch)
        self.tab = "Watch"
        self.fill_card()

    def ask_goal(self, w):
        m, box = self.window("goal", 380, 10)
        box.set_spacing(10)
        for k in (lab(f"Stalking {w['symbol']}", "big"),
                  lab(f"You get a ping every time it moves {MOVE:.0%}. Want one at a market cap too?", "small", "mid")):
            k.set_line_wrap(True)
            k.set_max_width_chars(44)
            k.set_margin_start(16)
            k.set_margin_end(16)
            box.pack_start(k, False, False, 0)
        box.get_children()[0].set_margin_top(16)
        row = Gtk.Box(spacing=8)
        row.get_style_context().add_class("in")
        for side in ("start", "end", "bottom"):
            getattr(row, f"set_margin_{side}")(16)
        e = Gtk.Entry(placeholder_text="1M, 250K")
        def save(*_):
            goal = feed.parse_mc(e.get_text())
            if goal and w["ca"] in self.watch:
                w["goal"] = goal
                w["up"] = goal > w["mc"]
                feed.store("watch.json", self.watch)
            self.close()
        e.connect("activate", save)
        row.pack_start(e, True, True, 0)
        row.pack_end(btn("LFG", "green", save), False, False, 0)
        box.pack_start(row, False, False, 0)
        self.reveal(m, self.geo.x + self.geo.width - 380 - 24, self.geo.y + 108)
        e.grab_focus()

    def poll(self):
        """Every 10 seconds: prices for every watched coin and every bag worth a dollar or more."""
        cas = list(dict.fromkeys([*self.held, *self.watch]))
        for old in (self.past, self.alarmed, self.now, self.at):    # forget coins nobody follows any more
            for ca in [k for k in old if (k[0] if isinstance(k, tuple) else k) not in self.watch and (k[0] if isinstance(k, tuple) else k) not in self.held]:
                del old[ca]
        if self.conf["live"] and cas:
            # five calls cover 150 coins. With more, the rest take turns
            turn = getattr(self, "turn", 0) % len(cas) if len(cas) > 150 else 0
            ask = (cas + cas)[turn:turn + 150][:len(cas)]
            if latest("prices", lambda: feed.prices_all(ask)[0], self.priced):
                self.turn = turn + 150    # only when it was really asked
        if self.watch and self.tab == "Watch" and time.monotonic() - self.watch_at > 90:
            self.fill_card()
        return True

    def danger(self, c):
        """Warn when a pool's money or a coin's price falls off a cliff within three minutes."""
        ca, now = c["ca"], c.get("at", time.monotonic())    # when this price arrived, not when it is looked at
        h = self.past.setdefault(ca, deque(maxlen=30))
        # a coin that bonds moves to a new pool, so only compare the same pool with itself
        old = [x for x in h if now - x[0] <= 180 and x[3] == c["pair"]]
        # a number the service left out is not a zero
        liq_now, price_now = c["liq"] if c.get("liq_known", True) else None, c["price"] or None
        h.append((now, price_now, liq_now, c["pair"]))
        liq = max((x[2] for x in old if x[2] is not None), default=0)
        price = max((x[1] for x in old if x[1] is not None), default=0)
        what, why = [], []
        def ring(kind, title, line):
            if now - self.alarmed.get((ca, kind), -1e9) >= 600:
                self.alarmed[ca, kind] = now
                what.append(title)
                why.append(line)
        if liq >= 1000 and liq_now is not None and liq_now <= liq * (1 - DRAIN):
            ring("liq", "might be a rug", f"Liquidity fell from {feed.usd(liq)} to {feed.usd(liq_now)}.")
        if price and price_now is not None and price_now <= price * (1 - CRASH):
            ring("price", "is getting jeeted", f"Down {(1 - price_now / price):.0%} in under three minutes.")
        if what:    # both at once make one alarm with both reasons
            self.tell(f"{c['symbol']} {what[0]}", f"{' '.join(why)} Now at {feed.usd(c['mc'])}.", ca, c["image"], urgent=True)

    # ---- bags: what a public address holds
    def poll_bags(self):
        if self.wallets and self.conf["live"]:
            mine = list(self.wallets)
            def got(r):
                if mine != self.wallets:
                    return
                if r is not None:
                    self.bag, self.bag_state, self.bag_at = r, "", time.time()
                    # keep following a bag after its value is gone: that is exactly when the alarm matters
                    worth = {c["ca"] for c in r["coins"]}
                    self.held = {ca: 1 for ca in [c["ca"] for c in r["coins"]] + [ca for ca in self.held if ca in r["held"] and ca not in worth]}
                elif not self.bag or time.time() - self.bag_at > 600:
                    self.bag, self.bag_state = None, "Can't read your bags right now. Trying again."
                if self.tab == "Bags":
                    self.fill_card()
            latest("bags", lambda: feed.bags(mine), got, 180)
        return True

    def bag_line(self):
        """The total under the Bags tab, and what it leaves out."""
        b, age = self.bag, time.time() - self.bag_at
        line = f"{feed.usd(sum(c['value'] for c in b['coins']))} in bags, {b['sol']:.2f} SOL"
        if age > 120:
            line += f", {int(age / 60)}m old"
        return line + (f", {b['skipped']} coins not checked" if b.get("skipped") else "")

    def ask_wallet(self):
        m, box = self.window("wallet", 400, 10)
        box.set_spacing(10)
        say = lab("Paste your public address. PumpOS can only look at your bags. Nothing to sign, nothing to connect.", "small", "mid")
        say.set_line_wrap(True)
        say.set_max_width_chars(48)
        for k in (lab("Your bags", "big"), say):
            k.set_margin_start(16)
            k.set_margin_end(16)
            box.pack_start(k, False, False, 0)
        box.get_children()[0].set_margin_top(16)
        row = Gtk.Box(spacing=8)
        row.get_style_context().add_class("in")
        e = Gtk.Entry(placeholder_text="Public wallet address")
        def save(*_):
            t = e.get_text().strip()
            if feed.is_ca(t):
                if t not in self.wallets:
                    self.wallets.append(t)
                self.saved_wallets()
                return
            e.set_text("")
            secret = feed.secret(t) or len(t) > 60
            say.set_text("That looks like a private key or seed phrase. PumpOS didn't keep it. Never paste it anywhere, and clear your clipboard."
                         if secret else "That is not a wallet address.")
        e.connect("activate", save)
        row.pack_start(e, True, True, 0)
        row.pack_end(btn("Add", "green", save), False, False, 0)
        box.pack_start(row, False, False, 0)
        for w in self.wallets:
            r = Gtk.Box()
            r.pack_start(lab(f"{w[:8]}\u2026{w[-8:]}", "small", "mid"), True, True, 0)
            r.pack_end(btn("Remove", "ghost", lambda w=w: (self.wallets.remove(w), self.saved_wallets())), False, False, 0)
            r.set_margin_start(16)
            r.set_margin_end(16)
            box.pack_start(r, False, False, 0)
        for side in ("start", "end"):
            getattr(row, f"set_margin_{side}")(16)
        box.get_children()[-1].set_margin_bottom(16)
        self.reveal(m, self.geo.x + self.geo.width - 400 - 24, self.geo.y + 108)
        e.grab_focus()

    def saved_wallets(self):
        feed.store("wallets.json", self.wallets)
        if not self.wallets:    # otherwise the next answer sorts out what is still held
            self.held = {}
        self.bag, self.bag_state, self.tab = None, "Counting your bags\u2026" if self.wallets else "", "Bags"
        self.close()
        self.fill_card()
        self.poll_bags()

    # ---- new launches that are catching on
    def poll_fresh(self):
        """Price the last half hour of launches. Nearly all never move, so drop those after three minutes."""
        if not self.conf["live"]:
            return True
        now = time.time()
        self.hot = [h for h in self.hot if now - h["launched"] <= 1800]
        for f in [f for f in self.fresh if now - f["born"] > 1800 or (now - f["born"] > 180 and f["sol"] < HEAT)]:
            self.fresh.remove(f)
        ask = sorted((f for f in self.fresh if now - f["born"] > 25), key=lambda f: f["asked"])[:90]
        for f in ask:
            f["asked"] = now
        if not ask:
            return True
        by = {f["ca"]: f for f in ask}
        def done(got):
            for ca, c in (got or {}).items():
                if c["dex"] not in feed.OURS or c["born"] < by[ca]["born"] - 600:
                    by[ca]["sol"] = 0    # not a new pump.fun coin after all
                    continue
                by[ca]["sol"] = c["sol"] or (c["mc"] / feed.SOL["usd"] if feed.SOL["usd"] else 0)
                by[ca]["c"] = c
            live = [f for f in self.fresh if f["sol"] >= HEAT and f.get("c") and f["c"]["volume"] >= 1000]
            live.sort(key=lambda f: -f["c"]["volume"])
            self.hot = []
            for f in live[:8]:
                age, curve = int((time.time() - f["born"]) / 60), feed.curve(f["c"])
                self.hot.append({**f["c"], "launched": f["born"], "image": f["c"]["image"], "note": f"{age}m old" + (f", curve {curve:.0f}%" if curve is not None else ", bonded" if f["c"]["dex"] == "pumpswap" else "")})
            if self.tab == "Fresh":
                self.fill_card()
        latest("fresh", lambda: feed.prices_all(by)[0], done)
        return True

    def launched(self, j):
        ca = str(j.get("mint", ""))
        if feed.is_ca(ca):
            self.fresh.append({"ca": ca, "born": time.time(), "asked": 0, "sol": feed.num(j.get("marketCapSol"))})

    def priced(self, got):
        if not got or not self.conf["live"]:
            return
        self.now.update(got)
        self.watch_at = time.monotonic()
        self.at.update({ca: c.get("at", self.watch_at) for ca, c in got.items()})
        for ca, c in got.items():
            self.danger(c)
            w = self.watch.get(ca)
            if not w or not c["mc"]:
                continue
            w["mc"], w["change"] = c["mc"], c["change"]
            goal = w.get("goal", 0)
            if goal and ((c["mc"] >= goal) if w.get("up") else (c["mc"] <= goal)):
                w["goal"], w["mark"] = 0, c["mc"]
                self.tell(f"{w['symbol']} hit {feed.usd(goal)}" + (". LFG" if w.get("up") else ". Pain"), f"Now at {feed.usd(c['mc'])}.", ca, w.get("image", ""))
            elif not w.get("mark"):
                w["mark"] = c["mc"]
            elif abs(c["mc"] / w["mark"] - 1) >= MOVE:
                move, w["mark"] = (c["mc"] / w["mark"] - 1) * 100, c["mc"]
                self.tell(f"{w['symbol']} is {'pumping' if move > 0 else 'getting jeeted'} {feed.pct(move)}", f"Now at {feed.usd(c['mc'])}.", ca, w.get("image", ""))
        feed.store("watch.json", self.watch)
        if self.tab == "Watch":
            self.fill_card()

    # ---- bonding, live
    def listen(self):
        """Runs in its own thread: waits for coins that bond and hands them to the UI."""
        import websocket
        wait = 5
        while True:
            if not self.conf["live"]:
                time.sleep(10)
                continue
            try:
                ws = websocket.create_connection(LIVE_WS, timeout=90)
                wait, self.ws = 5, ws    # the switch closes it at once
                for what in ("subscribeMigration", "subscribeNewToken"):
                    if self.conf["live"]:
                        ws.send(json.dumps({"method": what}))
                while self.conf["live"]:
                    try:
                        raw = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        if not self.conf["live"]:
                            break
                        ws.ping()
                        continue
                    if not raw:
                        break
                    j = json.loads(raw)
                    if j.get("txType") == "create":
                        GLib.idle_add(lambda j=j: (self.launched(j), False)[1])
                        continue
                    ca = str(j.get("mint", ""))
                    if feed.is_ca(ca):
                        threading.Thread(target=self.bonded_coin, args=(ca,), daemon=True).start()
                ws.close()
            except Exception:
                pass
            time.sleep(wait)
            wait = min(120, wait * 2)

    def bonded_coin(self, ca):
        c = None
        for pause in (4, 10, 20, 40, 80):    # the new pool takes a moment to show up
            time.sleep(pause)
            if not self.conf["live"]:
                return
            try:
                c = feed.prices({ca}).get(ca)
            except (OSError, ValueError):
                c = None
            # coins paired with another coin report that other coin here, so the pool has to be new as well.
            # Until it shows up the old curve still answers, so keep asking
            if c and c["mc"] and c["dex"] == "pumpswap":
                if not c["born"]:
                    continue    # its age isn't known yet
                if time.time() - c["born"] < 1800:
                    GLib.idle_add(lambda: (self.bonded(c), False)[1])
                    return

    def bonded(self, c):
        if not self.conf["live"] or any(b["ca"] == c["ca"] for b in self.bonds):
            return
        self.bonds = [c] + [b for b in self.bonds if b["ca"] != c["ca"]][:19]
        if self.tab == "Bonded":
            self.fill_card()
        if self.conf["bonded"] and not feed.crashed(c):    # no "LFG" for a coin that is already over
            # several at once come one after the other, ten seconds apart
            now = time.monotonic()
            self.last_bond = max(now, self.last_bond + 10)
            def show():
                if self.conf["bonded"] and self.conf["live"]:
                    self.tell(f"{c['symbol']} just bonded. LFG", f"{c['name']} is at {feed.usd(c['mc'])}.", c["ca"], c["image"])
                return False
            GLib.timeout_add(max(1, int((self.last_bond - now) * 1000)), show)

    # ---- callouts
    def callout_last(self):
        ca = self.last_ca[0] if self.last_ca else None
        if ca:
            thread(lambda: feed.prices({ca}).get(ca), lambda c: c and self.callout(c))
        else:
            self.open_search()

    def open_last(self):
        """Super+B: straight to the last copied coin's page."""
        if self.last_ca:
            self.close()
            web(feed.coin_url(self.last_ca[0]))
        else:
            self.open_search()

    def callout(self, c):
        """Only from a price that is current: the card says it is live, and the first call is your record."""
        if feed.stale(c):
            before = self.modal
            def fresh(r):
                if self.modal not in (before, None):
                    return    # another window is open by now
                if r and r["mc"]:
                    self.callout({**r, "image": r["image"] or c.get("image", "")})
                else:
                    self.tell("No live price right now", "A callout needs one. Check Live prices under More, or try again.", c["ca"])
            thread(lambda: feed.prices({c["ca"]}).get(c["ca"]), fresh)
            return
        c = dict(c)
        m, box = self.window("callout", 640, 10)
        box.set_spacing(12)
        title = lab(f"Callout: {c['symbol']}", "big")
        pic = Gtk.Image()
        pic.set_size_request(608, 342)
        row = Gtk.Box(spacing=8)
        row.get_style_context().add_class("in")
        e = Gtk.Entry(placeholder_text="Shill it in one line", max_length=100)
        for w in (title, pic, row):
            w.set_margin_start(16)
            w.set_margin_end(16)
        title.set_margin_top(16)
        row.set_margin_bottom(16)
        first = next((x for x in self.calls if x["ca"] == c["ca"]), None)
        state = {"n": 0, "file": None, "then": None}
        os.makedirs(CACHE, exist_ok=True)
        drafts = tempfile.mkdtemp(prefix="card-", dir=CACHE)
        m.connect("destroy", lambda *_: shutil.rmtree(drafts, ignore_errors=True))
        def draw():
            state["n"] += 1
            n, line = state["n"], e.get_text().strip()
            state["file"] = None
            def done(f):
                if n != state["n"] or self.modal is not m:
                    return
                if not f:
                    title.set_text("The card could not be drawn. You can still copy your line.")
                    state["then"] = None
                    return
                for old in os.listdir(drafts):
                    if old != os.path.basename(f):
                        os.remove(os.path.join(drafts, old))
                state["file"] = f
                if state["then"]:
                    finish(True)
                    return
                pic.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(f, 608, 342, True))
            thread(lambda: self.card_picture(c, line, first, os.path.join(drafts, f"{n}.png")), done)
        def typed(*_):
            state["n"] += 1
            state["file"] = None    # the card on screen no longer matches the text
            n = state["n"]
            GLib.timeout_add(250, lambda: (draw() if n == state["n"] and self.modal is m else None, False)[1])
        def finish(picture):
            if feed.stale(c):    # the window was open for a while: get the price again and redraw first
                if not state.get("asking"):
                    state["asking"] = True
                    def fresh(r):
                        state["asking"] = False
                        if self.modal is not m:
                            return
                        if not r or not r["mc"]:
                            title.set_text("No live price right now. Try again in a moment.")
                            return
                        c.update({**r, "image": r["image"] or c.get("image", "")})
                        draw()
                        finish(picture)
                    thread(lambda: feed.prices({c["ca"]}).get(c["ca"]), fresh)
                return
            f, line = state["file"], e.get_text().strip()
            if picture and not f:
                state["then"] = "picture"    # finish as soon as the new card is drawn
                return
            out = os.path.expanduser("~/Pictures/Callouts")
            os.makedirs(out, exist_ok=True)
            if picture:
                f = shutil.move(f, os.path.join(out, f"{c['symbol'].replace('/', '_')}-{c['ca'][:8]}-{time.strftime('%Y%m%d-%H%M%S')}.png"))
            if not first:
                self.calls.append({"ca": c["ca"], "symbol": c["symbol"], "name": c["name"], "mc": c["mc"], "time": int(time.time()), "line": line})
                feed.store("calls.json", self.calls)
            if picture:
                subprocess.Popen(["xclip", "-selection", "clipboard", "-t", "image/png", "-i", f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                self.own = c["ca"]
                self.clip.set_text(line or c["symbol"], -1)
            web(feed.coin_url(c["ca"]))
            self.tell("Callout cooked", "Card copied. Paste it on the coin page and send it." if picture else "Line copied. Paste it on the coin page and send it.", c["ca"], c["image"])
            self.close()
        e.connect("changed", typed)
        e.connect("activate", lambda *_: finish(True))
        row.pack_start(e, True, True, 0)
        row.pack_end(btn("Copy card and go", "green", lambda: finish(True)), False, False, 0)
        row.pack_end(btn("Copy line", "ghost", lambda: finish(False)), False, False, 0)
        pack(box, title, pic, row)
        self.reveal(m, self.geo.x + (self.geo.width - 640) / 2, self.geo.y + 120)
        e.grab_focus()
        draw()

    @staticmethod
    def card_picture(c, line, first, f):
        """Draw the 1200x675 callout card. Every number on it is live or from the saved first call."""
        from PIL import Image, ImageDraw, ImageFont
        Image.MAX_IMAGE_PIXELS = 40_000_000
        def font(size, weight="Medium", text=""):
            cjk = any(ord(ch) > 0x2E7F for ch in text)
            return ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if cjk else f"/usr/share/fonts/truetype/geist/Geist-{weight}.ttf", size)
        im = Image.new("RGB", (1200, 675), "#0e0f11")
        d = ImageDraw.Draw(im)
        for x in range(20, 1200, 24):
            for y in range(20, 675, 24):
                d.point((x, y), fill="#26282c")
        d.rounded_rectangle([40, 40, 1160, 635], 32, fill="#16181b", outline="#2e3137", width=2)
        try:
            art = Image.open(pic_file(c["image"])).convert("RGB").resize((220, 220))
        except Exception:
            art = Image.open("/usr/share/pumpos/capsule.png").convert("RGBA").resize((220, 220))
            base = Image.new("RGB", (220, 220), "#1e2024")
            base.paste(art, (0, 0), art)
            art = base
        mask = Image.new("L", (880, 880), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, 879, 879], 180, fill=255)
        im.paste(art, (84, 84), mask.resize((220, 220)))
        name = c["name"] or c["symbol"]
        size = 64
        while size > 30 and d.textlength(name, font=font(size, "Bold", name)) > 790:
            size -= 3
        d.text((340, 128), name, font=font(size, "Bold", name), fill="#ffffff", anchor="lm")
        d.text((340, 190), c["symbol"], font=font(32, "Medium", c["symbol"]), fill="#9196a1", anchor="lm")
        mult = c["mc"] / first["mc"] if first and first["mc"] else 0
        if mult:
            d.text((340, 262), f"{mult:.1f}x", font=font(66, "Bold"), fill="#66ff99" if mult >= 1 else "#ff6680", anchor="lm")
            d.text((352 + d.textlength(f"{mult:.1f}x", font=font(66, "Bold")), 268), f"since the call at {feed.usd(first['mc'])}", font=font(28), fill="#9196a1", anchor="lm")
        else:
            d.text((340, 262), feed.usd(c["mc"]), font=font(66, "Bold"), fill="#66ff99", anchor="lm")
            d.text((356 + d.textlength(feed.usd(c["mc"]), font=font(66, "Bold")), 268), f"{feed.pct(c['change'])} 1h", font=font(28), fill="#66ff99" if c["change"] >= 0 else "#ff6680", anchor="lm")
        words, rows, cur, face = (line or "").split(), [], "", font(46, "SemiBold", line or "")
        for w in words:
            if cur and d.textlength(f"{cur} {w}", font=face) > 1030:
                rows.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        if mult and not line:
            d.text((84, 400), f"{feed.usd(first['mc'])} \u2192 {feed.usd(c['mc'])}", font=font(84, "Bold"), fill="#ebebeb", anchor="lm")
        for i, t in enumerate((rows + [cur])[:3]):
            d.text((84, 378 + i * 60), t, font=face, fill="#ebebeb", anchor="lm")
        d.text((84, 592), c["ca"], font=ImageFont.truetype("/usr/share/fonts/truetype/geist/GeistMono-Regular.ttf", 21), fill="#757c8a", anchor="lm")
        logo = Image.open("/usr/share/pumpos/logo.png").convert("RGBA").resize((44, 44), Image.LANCZOS)
        im.paste(logo, (966, 570), logo)
        d.text((1018, 592), "PumpOS", font=font(26, "SemiBold"), fill="#ebebeb", anchor="lm")
        im.save(f)
        return f

    def open_calls(self):
        run("xfce4-terminal", "--hold", "--title", "My calls", "-x", "pump", "calls")

    # ---- a coin as an app
    def pin(self, c):
        ca = c["ca"]
        def work():
            icons = os.path.expanduser("~/.local/share/pumpos/coins")
            os.makedirs(icons, exist_ok=True)
            art = os.path.join(icons, f"{ca}.png")
            try:
                from PIL import Image, ImageDraw
                Image.MAX_IMAGE_PIXELS = 40_000_000
                pic = Image.open(pic_file(c["image"])).convert("RGB").resize((256, 256))
                mask = Image.new("L", (1024, 1024), 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, 1023, 1023], 220, fill=255)
                tile = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
                tile.paste(pic, (0, 0), mask.resize((256, 256)))
                ImageDraw.Draw(tile).ellipse([164, 164, 252, 252], fill="#0e0f11")
                pill = Image.open("/usr/share/pumpos/capsule.png").convert("RGBA").resize((68, 68))
                tile.alpha_composite(pill, (174, 174))
                tile.save(art)
            except Exception:
                art = "pumpos-coin"
            name = (c["symbol"] or ca[:6]).replace("\\", "").replace("%", "")
            body = (f"[Desktop Entry]\nType=Application\nName={name}\nComment=Open this coin on pump.fun\n"
                    f"Exec=firefox-esr --new-tab {feed.coin_url(ca)}\nIcon={art}\nCategories=Network;\n")
            desk = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip() or os.path.expanduser("~/Desktop")
            for folder in (os.path.expanduser("~/.local/share/applications"), desk):
                os.makedirs(folder, exist_ok=True)
                f = os.path.join(folder, f"coin-{ca}.desktop")
                with open(f, "w", encoding="utf-8") as h:
                    h.write(body)
                os.chmod(f, 0o755)
            subprocess.run(["gio", "set", "-t", "string", f, "metadata::xfce-exe-checksum", hashlib.sha256(body.encode()).hexdigest()])
            return True
        thread(work, lambda ok: ok and self.tell(f"{c['symbol']} is an app now", "On your desktop and in Apps. Don't jeet it.", ca, c["image"]))
        self.close()
