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


FAST = .30          # earlier warning, separate from the three-minute alarm
FRESH = 25          # after two missed polls, don't compare or ring
RECENT = 40
MEMOS = 100


def movement(history, now):
    """Observed price change, including the actual span. Never bridge a pool switch."""
    if not history:
        return None
    end, price, _, pair = history[-1]
    if not pair or not price or not 0 <= now - end <= FRESH:
        return None
    start, base = end, price
    for t, p, _, pool in reversed(history):
        if pair != pool or end - t > 65 or start - t > FRESH:
            break
        if p:
            start, base = t, p
    if end - start >= 5:
        return (price / base - 1) * 100, int(end - start), int(now - end)


def check_rows(report, baseline):
    """Keep the first known reading per check while this panel stays open."""
    if not report or feed.stale(report, 90):
        return [("Checks", "Unknown", "warn")]
    rows = []
    for label, value, level in report["rows"]:
        if value != "Unknown":
            before = baseline.setdefault(label, value)
            if value != before:
                value = f"{before} \u2192 {value}"
        rows.append((label, value, level))
    return rows


def quote_lines(c):
    if not c or feed.stale(c, FRESH):
        return "Price Unknown    Pool Unknown", feed.flow({})
    price = feed.price(c["price"]) if c.get("price", 0) > 0 else "Unknown"
    pool = feed.usd(c["liq"]) if c.get("liq_known") else "Unknown"
    curve = feed.curve(c)
    where = f"Curve {curve:.0f}%" if curve is not None else f"Pool {pool}"
    return f"{price}    {where}", feed.flow(c)


class Trader:
    def start_trader(self):
        Notify.init("PumpOS")
        self.bond_slots = threading.BoundedSemaphore(20)
        self.recent = {}
        self.memos = feed.load("memos.json", {})
        self.watch = feed.load("watch.json", {})
        self.calls = feed.load("calls.json", [])
        self.now, self.bonds, self.notes, self.last_ca, self.last_bond, self.ws = {}, [], [], None, -10, None
        self.past, self.alarmed, self.held, self.at, self.clips = {}, {}, {}, {}, 0
        self.bag_at, self.turn = 0, 0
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
        if self.conf["clip"] and self.conf["live"] and feed.live():
            self.clip.request_text(lambda _c, text: self.seen(text, mine) if mine == self.clips else None)

    def seen(self, text, mine):
        if not (self.conf["clip"] and self.conf["live"] and feed.live()):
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
            if c and mine == self.clips and self.conf["clip"] and self.conf["live"] and not (self.modal and self.modal.kind in ("wallet", "goal", "callout", "search", "memo")):
                self.coin_panel(ca, c, quiet=True)
        def look():
            # asked again right before it leaves: the switch may have been flipped since
            return feed.prices({ca}).get(ca) if mine == self.clips and self.conf["clip"] and self.conf["live"] else None
        thread(look, got)

    def remember(self, c):
        """Only a returned coin, never raw clipboard text or an unanswered address."""
        if not feed.live() or not self.conf["live"] or not c.get("pair") or feed.stale(c, FRESH):
            return
        ca = c["ca"]
        rec = self.recent.pop(ca, None)
        if rec is None:
            rec = {"first": c["at"], "price": c.get("price"), "pair": c["pair"]}
        self.recent[ca] = {**rec, "seen": time.monotonic(), "symbol": c["symbol"], "name": c["name"]}
        if len(self.recent) > RECENT:
            del self.recent[next(iter(self.recent))]

    def lookback(self, ca, c):
        rec = self.recent.get(ca)
        if not rec:
            return "First look Unknown"
        if c and c.get("at") == rec["first"]:
            return f"First look {feed.age(time.monotonic() - rec['first'])} ago"
        delta = "Unknown"
        if (c and not feed.stale(c, FRESH) and rec["pair"] == c.get("pair") and
                rec["price"] and c.get("price") and c["at"] >= rec["first"]):
            delta = feed.pct(100 * (c["price"] / rec["price"] - 1))
        return f"First look {feed.age(time.monotonic() - rec['first'])} ago   {delta}"

    def local_hits(self, q):
        """Search locally. A private note is never part of a network query or callout."""
        for ca in dict.fromkeys([*reversed(self.recent), *reversed(self.memos)]):
            rec, memo = self.recent.get(ca), self.memos.get(ca, {})
            c = rec or memo
            if not feed.is_ca(ca) or (q and q.lower() not in (c["symbol"] + " " + c["name"]).lower() and q not in ca):
                continue
            when = feed.age(time.monotonic() - rec["seen"]) if rec else feed.age(time.time() - memo["time"])
            title = f"{c['symbol']}   {ca[:5]}\u2026{ca[-5:]}   {when} ago"
            yield ca, title, memo.get("text") or self.lookback(ca, self.now.get(ca))

    def save_memo(self, c, raw):
        text, ca = feed.clean(raw, 120), c["ca"]
        if feed.secret(raw) or feed.secret(text) or len(raw) > 120:
            return "Too long or looks like a secret. Nothing saved."
        if text and ca not in self.memos and len(self.memos) >= MEMOS:
            return "100 notes. Clear a note first."
        notes = self.memos.copy()
        notes.pop(ca, None)
        if text:
            notes[ca] = {"name": c["name"], "symbol": c["symbol"], "time": time.time(), "text": text}
        try:
            feed.store("memos.json", notes)
        except OSError:
            return "Could not save the note."
        self.memos = notes

    def edit_memo(self, c):
        ca = c["ca"]
        m, outer = self.window("memo", 420, 10)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)    # margins inside, or the background stops short of the edge
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(16)
        pack(outer, box)
        hint = lab("Only on this PC. No keys or seed phrases.", "small", "mid")
        e = Gtk.Entry(placeholder_text="Why this coin? 120 characters")
        e.set_text(self.memos.get(ca, {}).get("text", ""))
        def save(*_):
            error = self.save_memo(c, e.get_text().strip())
            if error:
                if feed.secret(e.get_text()) or feed.secret(feed.clean(e.get_text(), 120)):
                    e.set_text("")
                hint.set_text(error)
                return
            self.coin_panel(ca, self.now.get(ca, c if "at" in c else None))
        e.connect("activate", save)
        row = Gtk.Box(spacing=8)
        pack(row, btn("Clear", "ghost", lambda: e.set_text("")))
        row.pack_end(btn("Save", "green", save), False, False, 0)
        pack(box, lab(f"{c['symbol']}   {ca[:5]}\u2026{ca[-5:]}", "name"), hint, e, row)
        self.reveal(m, self.geo.x + self.geo.width - 444, self.geo.y + 108)
        e.grab_focus()

    def coin_panel(self, ca, c=None, quiet=False):
        """The coin, its checks, and what you can do with it. quiet: don't take the keyboard."""
        W = 432
        # A card or a search result may have been sitting there for minutes.
        if not self.conf["live"] or not feed.live():
            c = None
        elif ca in self.now and (not c or self.now[ca]["at"] >= c.get("at", -1)):
            c = self.now[ca]
        m, box = self.window("coin", W, 10)
        if quiet:
            m.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
            m.set_focus_on_map(False)
        m.ca = ca
        box.set_spacing(7)
        box.set_border_width(1)
        top = Gtk.Box(spacing=12)
        for side in ("start", "end", "top"):
            getattr(top, f"set_margin_{side}")(16)
        im = Gtk.Image()
        coin_pic("", 52, im)
        name, sym = lab((c or {}).get("name") or "Cooking\u2026", "big", width=17), lab("", "mid", "small", width=30)
        names = pack(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), name, sym)
        mc, ch = lab("", "big", xalign=1), lab("", "small", xalign=1)
        nums = pack(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), mc, ch)
        pack(top, im)
        top.pack_start(names, True, True, 0)
        top.pack_end(nums, False, False, 0)
        facts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        facts.get_style_context().add_class("box")
        facts.set_margin_start(16)
        facts.set_margin_end(16)
        pack(facts, lab("Doing your DYOR\u2026", "small", "dim"))
        state = {"c": None, "deep": False, "baseline": {}, "report": None}
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        info.set_margin_start(16)
        info.set_margin_end(16)
        quote, flow = lab("", "name", width=48), lab("", "small", "mid", width=52)
        back, ages = lab("", "small", "mid"), lab("", "small", "mid")
        pack(info, quote, flow, back, ages)
        note = self.memos.get(ca, {}).get("text", "")
        memo = btn(lab("Note   " + (note or "Why this coin?"), "small", "sym", width=46), "ghost",
                   lambda: self.edit_memo(state["c"] or {**self.memos[ca], "ca": ca}), note if len(note) > 40 else None)
        memo.set_sensitive(ca in self.memos)
        memo.set_margin_start(16)
        memo.set_margin_end(16)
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
            """Chart and ticker comparison are snapshots of the opening pool."""
            if state["deep"] or not c.get("pair") or not self.conf["live"]:
                return
            state["deep"] = True
            state["pool"] = c["pair"]
            def drawn(pts, left):
                if self.modal is not m or state["c"].get("pair") != c["pair"]:
                    return
                if pts is None and left:    # the chart site refuses after two or three quick ones. Ask again while the panel is open
                    GLib.timeout_add_seconds(12, lambda: (ask_chart(left - 1), False)[1])
                elif pts and len(pts) > 4:
                    state["chart"] = time.monotonic()
                    line.pack_start(spark(pts, W - 38, 44), True, True, 0)
                    line.set_no_show_all(False)
                    line.show_all()
            def same(r):
                if not r or self.modal is not m:
                    return
                n, top = r
                if top:
                    fact("Might be a vamp", f"Busier one at {feed.cap(top)} \u2192", "warn", lambda: self.coin_panel(top["ca"], top))
                elif n:
                    fact("Same ticker at open", f"{n} found", "mid")
            def ask_chart(left=5):
                if self.modal is m and self.conf["live"] and feed.live():
                    thread(lambda: feed.chart(c["pair"]), lambda pts: drawn(pts, left))
            ask_chart()
            thread(lambda: feed.twins(c), same)

        def update_age():
            if self.modal is not m:
                return False
            c, report = state["c"], state["report"]
            old = not c or feed.stale(c, FRESH)
            a, b = quote_lines(c)
            mine = next((x for x in (self.bag or {}).get("coins", []) if x["ca"] == ca), None)
            if mine:
                b += f"    Bag {feed.usd(mine['value'])} ({feed.age(time.time() - self.bag_at)})"
            quote.set_text(a)
            flow.set_text(b)
            back.set_text(self.lookback(ca, c))
            now = time.monotonic()
            price_age = feed.age(now - c["at"]) if c and "at" in c else "Unknown"
            check_age = feed.age(now - report["at"]) if report else "Unknown"
            age = f"Quote {price_age}   Checks {check_age}"
            if state.get("chart") is not None:
                age += f"   1h chart {feed.age(now - state['chart'])}"
            ages.set_text(age)
            if report and feed.stale(report, 90):
                checked(None)
            mc.set_text("Unknown" if old else feed.cap(c))
            ch.set_text("old price" if old and c else "" if old else f"{feed.change(c)} 1h")
            ctx = ch.get_style_context()
            for css in ("down", "up"):
                ctx.remove_class(css)
            if not old and feed.change(c) != "Unknown":
                ctx.add_class("up" if c["change"] >= 0 else "down")
            return True

        def fill(c):
            if self.modal is not m or (c and not (self.conf["live"] and feed.live())):
                return
            if not c or c.get("ca") != ca:
                if not state["c"]:
                    name.set_text(self.memos.get(ca, {}).get("name") or "Price Unknown")
                    sym.set_text(f"{ca[:6]}\u2026{ca[-6:]}")
                return
            if state["c"] and c.get("at", -1) < state["c"].get("at", -1):
                return
            state["c"] = c
            name.set_text(c["name"] or c["symbol"] or "Unknown")
            sym.set_text(f"{c['symbol']}   {ca[:5]}\u2026{ca[-5:]}")
            if c.get("image") and c["image"] != state.get("image"):
                state["image"] = c["image"]
                coin_pic(c["image"], 52, im)
            if state["deep"] and c.get("pair") != state["pool"]:
                line.hide()
                state.pop("chart", None)
            if c.get("pair") and not feed.stale(c, FRESH):
                if not state["deep"]:
                    self.remember(c)
                    self.sample(c)
                    memo.set_sensitive(True)
                deeper(c)
            update_age()

        def checked(r):
            if self.modal is not m:
                return
            state["report"] = r if r and not feed.stale(r, 90) else None
            for k in facts.get_children():
                k.destroy()
            if r and not state["c"] and r.get("name"):
                name.set_text(r["name"])
            for label, value, level in check_rows(r, state["baseline"]):
                row = Gtk.Box()
                row.pack_start(lab(label, "small", "mid"), True, True, 0)
                row.pack_end(lab(value, "small", level), False, False, 0)
                pack(facts, row)
            facts.show_all()

        def recheck():
            if self.modal is not m or not self.conf["live"] or not feed.live():
                return False
            state["request"] = request = object()
            def done(r):
                if request is state["request"] and self.modal is m and self.conf["live"] and feed.live():
                    checked(r)
                    update_age()
            thread(lambda: feed.checks(ca), done)
            return True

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
        pack(box, top, info, line, facts, extra, memo, big, acts)
        m.quote = fill
        fill(c)
        update_age()
        GLib.timeout_add_seconds(1, update_age)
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
        if recheck():
            GLib.timeout_add_seconds(45, recheck)
            if not c or not c.get("pair") or feed.stale(c, 10):
                opening = state["c"]
                thread(lambda: feed.prices({ca}).get(ca), lambda r: fill(r) if state["c"] is opening else None)
        else:
            checked(None)

    def copy(self, ca):
        self.own = ca
        self.last_ca = (ca, time.time())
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
        """Compare the same PumpSwap pool to our first print, never to an assumed bond price."""
        out = []
        for b in self.bonds:
            ca = b["ca"]
            c = self.now.get(ca, b)
            since = time.monotonic() - b.get("at", -1e9)
            note = "crashed" if feed.crashed(b) else "first"
            delta = "Unknown"
            if c.get("pair") and c["pair"] == b.get("pair") and c.get("price") and b.get("price") and c["at"] > b["at"]:
                delta = feed.pct((c["price"] / b["price"] - 1) * 100)
            if (not b.get("pair") or c.get("pair") != b["pair"] or c.get("dex") != "pumpswap"
                    or feed.stale(c, FRESH) or since > 180):
                c, delta = b, "Unknown"
                note += " " + feed.age(since) + " ago"
            else:
                note += " " + feed.age(since) + " / quote " + feed.age(time.monotonic() - c["at"])
            out.append({**c, "note": note, "delta": delta})
        return out

    # ---- watchlist
    def watch_coins(self, limit=8):
        out = []
        for ca, w in reversed(self.watch.items()):
            if len(out) >= limit:
                break
            c = {**w, **self.now.get(ca, {}), "image": self.now.get(ca, {}).get("image") or w.get("image", "")}
            age = time.monotonic() - self.at.get(ca, -1e9)
            move = movement(self.past.get(ca), time.monotonic())
            if age > FRESH:
                c.update(note="old price", delta="Unknown", mc=0)
            elif move:
                c.update(note=f"{move[1]}s / {move[2]}s ago", delta=feed.pct(move[0]))
            else:
                c.update(note=f"1h / {feed.age(age)} ago")
            out.append(c)
        return out

    def toggle_watch(self, c):
        ca = c["ca"]
        if ca in self.watch:
            del self.watch[ca]
            self.close()
        else:
            if feed.stale(c, FRESH):
                self.tell("Price Unknown", "Wait for a new quote to set a watch.", ca)
                return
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
            if e.get_text().strip() and (not goal or not w["mc"]):
                e.set_text("")
                e.set_placeholder_text("Try 250K" if w["mc"] else "Cap Unknown. Esc to skip.")
                return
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

    def focus_coins(self):
        """One extra batch at most, regardless of the size of Bags or Watch."""
        now = time.monotonic()
        cas = [ca for ca in list(reversed(self.recent))[:8] if now - self.recent[ca]["seen"] <= 300]
        cas += [b["ca"] for b in self.bonds if not feed.stale(b, 180)]
        if self.modal and self.modal.kind == "coin":
            cas.append(self.modal.ca)
        return list(dict.fromkeys(cas))

    def poll_focus(self):
        ask = self.focus_coins()
        if ask:
            latest("focus", lambda: feed.prices(ask), self.priced)
        self.fill_moves()
        if self.tab in ("Bonded", "Watch", "Fresh"):
            self.fill_card()

    def movers(self):
        now = time.monotonic()
        recent = set(list(reversed(self.recent))[:8])
        out = []
        for ca, h in self.past.items():
            if ca not in self.watch and ca not in self.held and not (ca in recent and now - self.recent[ca]["seen"] <= 300):
                continue
            move = movement(h, now)
            if move and ca in self.now:
                out.append((self.now[ca], *move))
        return sorted(out, key=lambda row: -abs(row[1]))

    def sample(self, c):
        """Accept a print once, whether it came from the panel or either price batch."""
        ca = c["ca"]
        if feed.stale(c, FRESH) or c["at"] <= self.at.get(ca, -1e9):
            return False
        self.now[ca], self.at[ca] = c, c["at"]
        return self.danger(c, ca in self.watch or ca in self.held) or "quiet"

    def poll(self):
        """Every 10 seconds: prices for every watched coin and every bag worth a dollar or more."""
        focus = set(self.focus_coins())
        cas = [ca for ca in dict.fromkeys([*self.held, *self.watch]) if ca not in focus]
        if self.conf["live"] and feed.live():
            self.poll_focus()
        keep = focus.union(cas)
        for old in (self.past, self.alarmed, self.now, self.at):
            for key in list(old):
                if (key[0] if isinstance(key, tuple) else key) not in keep:
                    del old[key]
        if self.conf["live"] and feed.live() and cas:
            # five calls cover 150 coins. With more, the rest take turns
            turn = getattr(self, "turn", 0) % len(cas) if len(cas) > 150 else 0
            ask = (cas + cas)[turn:turn + 150][:len(cas)]
            if latest("prices", lambda: feed.prices_all(ask)[0], self.priced):
                self.turn = turn + 150    # only when it was really asked
        return True

    def danger(self, c, alert=True):
        """Warn when a pool's money or a coin's price falls off a cliff within three minutes."""
        ca, now = c["ca"], c.get("at", time.monotonic())    # when this price arrived, not when it is looked at
        h = self.past.setdefault(ca, deque(maxlen=30))
        # a coin that bonds moves to a new pool, so only compare the same pool with itself
        if h and now <= h[-1][0]:
            return
        if h and h[-1][3] != c["pair"]:
            h.clear()
        old = [x for x in h if now - x[0] <= 180]
        # a number the service left out is not a zero
        liq_now, price_now = c["liq"] if c.get("liq_known", True) else None, c["price"] or None
        h.append((now, price_now, liq_now, c["pair"]))
        if not alert or not c["pair"]:
            return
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
            ring("price", "is getting jeeted", f"Down {(1 - price_now / price):.0%} in three minutes or less.")
        elif price_now is not None:
            fast, t = max(((x[1], x[0]) for x in old if x[1] and now - x[0] <= 30), default=(0, now))
            if fast and price_now <= fast * (1 - FAST):
                ring("fast", "is getting jeeted", f"Price down {(1 - price_now / fast):.0%} in {now - t:.0f}s.")
        if what:    # both at once make one alarm with both reasons
            self.tell(f"{c['symbol']} {what[0]}", f"{' '.join(why)} Cap {feed.cap(c)}. Quote {feed.age(time.monotonic() - now)} old.", ca, c["image"], urgent=True)
            return "alarm"

    # ---- bags: what a public address holds
    def poll_bags(self):
        if self.wallets and self.conf["live"] and feed.live():
            mine = list(self.wallets)
            def got(r):
                if mine != self.wallets or not self.conf["live"] or not feed.live():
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
        if not self.conf["live"] or not feed.live():
            return True
        now = time.time()
        self.hot = [h for h in self.hot if now - h["launched"] <= 1800]
        for f in [f for f in self.fresh if now - f["born"] > 1800 or (now - f["born"] > 180 and f["sol"] < HEAT)]:
            self.fresh.remove(f)
        ask = sorted((f for f in self.fresh if now - f["born"] > 25), key=lambda f: f["asked"])[:90]
        if not ask:
            return True
        by = {f["ca"]: f for f in ask}
        def done(got):
            if not self.conf["live"] or not feed.live():
                return
            for ca, c in (got or {}).items():
                if c["dex"] not in feed.OURS or c["born"] < by[ca]["born"] - 600:
                    by[ca]["sol"] = 0    # not a new pump.fun coin after all
                    continue
                by[ca]["sol"] = c["sol"] or (c["mc"] / feed.SOL["usd"] if feed.SOL["usd"] else 0)
                by[ca]["c"] = c
            live = [f for f in self.fresh if f["sol"] >= HEAT and f.get("c") and not feed.stale(f["c"]) and f["c"]["volume"] >= 1000]
            live.sort(key=lambda f: -f["c"]["volume"])
            self.hot = []
            for f in live[:8]:
                age, curve = int((time.time() - f["born"]) / 60), feed.curve(f["c"])
                self.hot.append({**f["c"], "launched": f["born"], "image": f["c"]["image"], "note": f"{age}m old" + (f", curve {curve:.0f}%" if curve is not None else ", bonded" if f["c"]["dex"] == "pumpswap" else "")})
            if self.tab == "Fresh":
                self.fill_card()
        if latest("fresh", lambda: feed.prices_all(by)[0], done):
            for f in ask:
                f["asked"] = now
        return True

    def launched(self, j):
        ca = str(j.get("mint", ""))
        if feed.is_ca(ca):
            self.fresh.append({"ca": ca, "born": time.time(), "asked": 0, "sol": feed.num(j.get("marketCapSol"))})

    def priced(self, got):
        if not got or not self.conf["live"] or not feed.live():
            return
        focus = set(self.focus_coins())
        dirty = False
        for ca, c in got.items():
            if ca != c.get("ca") or (ca not in self.watch and ca not in self.held and ca not in focus):
                continue
            result = self.sample(c)
            if not result:
                continue
            if self.modal and self.modal.kind == "coin" and self.modal.ca == ca:
                self.modal.quote(c)
            w = self.watch.get(ca)
            if not w or not c["mc"]:
                continue
            dirty = True
            w["mc"], w["change"] = c["mc"], c["change"]
            goal = w.get("goal", 0)
            if goal and ((c["mc"] >= goal) if w.get("up") else (c["mc"] <= goal)):
                w["goal"], w["mark"] = 0, c["mc"]
                self.tell(f"{w['symbol']} hit {feed.usd(goal)}" + (". LFG" if w.get("up") else ". Pain"), f"Now at {feed.usd(c['mc'])}.", ca, w.get("image", ""))
            elif not w.get("mark"):
                w["mark"] = c["mc"]
            elif abs(c["mc"] / w["mark"] - 1) >= MOVE:
                move, w["mark"] = (c["mc"] / w["mark"] - 1) * 100, c["mc"]
                if result == "alarm" and move < 0:
                    continue
                self.tell(f"{w['symbol']} is {'pumping' if move > 0 else 'getting jeeted'} {feed.pct(move)}", f"Now at {feed.usd(c['mc'])}.", ca, w.get("image", ""))
        if dirty:
            feed.store("watch.json", self.watch)
        self.fill_moves()
        if (dirty and self.tab == "Watch") or (self.tab == "Bonded" and any(b["ca"] in got for b in self.bonds)):
            self.fill_card()

    # ---- bonding, live
    def listen(self):
        """Runs in its own thread: waits for coins that bond and hands them to the UI."""
        import websocket
        wait = 5
        while True:
            if not self.conf["live"] or not feed.live():
                time.sleep(10)
                continue
            try:
                epoch = feed.generation
                ws = websocket.create_connection(LIVE_WS, timeout=90)
                wait, self.ws = 5, ws    # the switch closes it at once
                for what in ("subscribeMigration", "subscribeNewToken"):
                    if self.conf["live"] and feed.live() and epoch == feed.generation:
                        ws.send(json.dumps({"method": what}))
                while self.conf["live"] and feed.live() and epoch == feed.generation:
                    try:
                        raw = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        if not self.conf["live"] or not feed.live() or epoch != feed.generation:
                            break
                        ws.ping()
                        continue
                    if not raw or epoch != feed.generation or not feed.live():
                        break
                    j = json.loads(raw)
                    if j.get("txType") == "create":
                        GLib.idle_add(lambda j=j, e=epoch: (self.launched(j) if e == feed.generation and feed.live() else None, False)[1])
                        continue
                    ca = str(j.get("mint", ""))
                    if j.get("txType") in ("migrate", "migration") and feed.is_ca(ca) and self.bond_slots.acquire(False):
                        def lookup(ca=ca, epoch=epoch):
                            feed.worker.generation = epoch
                            try:
                                self.bonded_coin(ca)
                            finally:
                                self.bond_slots.release()
                        threading.Thread(target=lookup, daemon=True).start()
                ws.close()
            except Exception:
                pass
            time.sleep(wait)
            wait = min(120, wait * 2)

    def bonded_coin(self, ca):
        epoch = feed.generation
        c = None
        for pause in (4, 10, 20, 40, 80):    # the new pool takes a moment to show up
            time.sleep(pause)
            if not self.conf["live"] or not feed.live() or epoch != feed.generation:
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
                if -5 <= time.time() - c["born"] < 1800:
                    GLib.idle_add(lambda: (self.bonded(c) if epoch == feed.generation and feed.live() else None, False)[1])
                    return

    def bonded(self, c):
        if not self.conf["live"] or not feed.live() or any(b["ca"] == c["ca"] for b in self.bonds):
            return
        self.bonds = [c] + [b for b in self.bonds if b["ca"] != c["ca"]][:19]
        if c.get("pair") and c.get("at") is not None:
            self.sample(c)
        if self.tab == "Bonded":
            self.fill_card()
        if self.conf["bonded"] and not feed.crashed(c):
            # several at once come one after the other, ten seconds apart
            now = time.monotonic()
            if self.last_bond - now >= 20:
                return
            self.last_bond = max(now, self.last_bond + 10)
            epoch = feed.generation
            def active():
                return (epoch == feed.generation and feed.live() and self.conf["bonded"] and self.conf["live"]
                        and any(b is c for b in self.bonds) and not feed.stale(c, 45))
            def announce(r):
                if not active() or not r or r.get("ca") != c["ca"] or feed.stale(r, 5):
                    return
                newer = self.now.get(c["ca"], {})
                if newer.get("at", -1) > r["at"] or not r.get("price"):
                    return
                if not c.get("pair") or r.get("pair") != c["pair"] or r.get("dex") != "pumpswap":
                    return
                if not r.get("mc") or feed.crashed(r) or (c.get("price") and r.get("price", 0) <= c["price"] * .5):
                    return
                self.tell(f"{r['symbol']} just bonded. LFG", f"{r['name']} is at {feed.cap(r)}. Quote {feed.age(time.monotonic() - r['at'])} old.", c["ca"])
            def show():
                if active():
                    r = self.now.get(c["ca"], c)
                    if feed.stale(r, 5):
                        def refreshed(fresh):
                            if active() and fresh and fresh.get("ca") == c["ca"] and self.now.get(c["ca"], c) is r:
                                self.priced({c["ca"]: fresh})
                                announce(fresh)
                        thread(lambda: feed.prices({c["ca"]}).get(c["ca"]), refreshed)
                    else:
                        announce(r)
                return False
            GLib.timeout_add(max(1, int((self.last_bond - now) * 1000)), show)

    # ---- callouts
    def callout_last(self):
        ca = self.last_ca[0] if self.last_ca else None
        if ca:
            before, request = self.modal, self.last_ca
            def got(c):
                if before is self.modal and request == self.last_ca:
                    if c and c.get("ca") == ca and c.get("mc") and not feed.stale(c, FRESH):
                        self.callout(c)
                    else:
                        self.tell("Price Unknown", "A callout needs a live market cap.", ca)
            if self.conf["live"] and feed.live():
                thread(lambda: feed.prices({ca}).get(ca), got)
            else:
                got(None)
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
        if not self.conf["live"] or not feed.live():
            return
        if not c.get("mc") or feed.stale(c, FRESH):
            before = self.modal
            def fresh(r):
                if self.modal is not before:
                    return    # another window is open by now
                if r and r.get("ca") == c["ca"] and r["mc"] and not feed.stale(r, FRESH):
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
            if not feed.live() or not self.conf["live"]:
                return
            if feed.stale(c, FRESH):    # the window was open for a while: get the price again and redraw first
                if not state.get("asking"):
                    state["asking"] = True
                    def fresh(r):
                        state["asking"] = False
                        if self.modal is not m:
                            return
                        if not r or r.get("ca") != c["ca"] or not r["mc"] or feed.stale(r, FRESH):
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
            color = "#9196a1" if feed.change(c) == "Unknown" else "#66ff99" if c["change"] >= 0 else "#ff6680"
            d.text((356 + d.textlength(feed.usd(c["mc"]), font=font(66, "Bold")), 268), f"{feed.change(c)} 1h", font=font(28), fill=color, anchor="lm")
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
        d.text((84, 558), f"Quote   {feed.quote_time(c)}", font=font(20), fill="#9196a1", anchor="lm")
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
