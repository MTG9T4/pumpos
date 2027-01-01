"""Offline trader workflow tests, including the actual GTK callbacks with stand-in widgets."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from collections import deque
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

usr = Path(__file__).resolve().parents[1] / "config/includes/usr"
sys.path.insert(0, str(usr / "lib/pumpos"))
for module in ("gi", "gi.repository", "cairo"):
    sys.modules[module] = MagicMock()
import pumpfeed as f
import trader as t
import ui

CA = "6Hk8DBCo4XBVBVQSCcLEDZfTqU6bRdP6GxL5pVtVpump"
CB = "Tqj8yFmagrg7oorpQkVGYR52r96RFTamvWfth9bpump"


class Widget:
    """Keep just the widget tree, labels, event handlers and list selection."""
    def __init__(self, *args, **kw):
        self.text = kw.get("label", "")
        self.children, self.events, self.parent, self.selected = [], {}, None, None
        self.sensitive = True

    def add(self, child, *_):
        child.parent = self
        self.children.append(child)

    pack_start = pack_end = add

    def connect(self, signal, fn):
        self.events[signal] = fn

    def emit(self, signal, *args):
        return self.events[signal](self, *args)

    def set_text(self, text):
        self.text = text
        if "changed" in self.events:
            self.emit("changed")

    def destroy(self):
        if self.parent:
            self.parent.children.remove(self)

    def walk(self):
        yield self
        for w in self.children:
            yield from w.walk()

    def labels(self):
        return [w.text for w in self.walk() if w.text]

    def set_sensitive(self, on):
        self.sensitive = on

    def get_children(self):
        return self.children.copy()

    def get_text(self):
        return self.text

    def select_row(self, row):
        self.selected = row

    def get_selected_row(self):
        return self.selected

    def __getattr__(self, key):
        if key.startswith(("set_", "get_", "show", "grab_", "hide", "add_", "move")):
            return MagicMock()
        raise AttributeError(key)


gtk = ui.Gtk
gtk.Application = object
for k in ("Widget", "Entry", "Label", "Button", "Box", "Image", "ListBox", "ListBoxRow", "ScrolledWindow", "Window"):
    setattr(gtk, k, Widget)
Widget.new_from_icon_name = Widget
Shell = runpy.run_path(str(usr / "bin/pump-shell"))["Shell"]
pump = runpy.run_path(str(usr / "bin/pump"))


class Desk(Shell):
    def __init__(self):
        self.geo = SimpleNamespace(x=0, y=0, width=1366, height=768)
        self.conf = dict(live=True, bonded=True, clip=True)
        self.at, self.past, self.alarmed, self.now, self.watch, self.held = {}, {}, {}, {}, {}, {}
        self.recent, self.memos, self.bonds, self.said = {}, {}, [], []
        self.turn, self.clips, self.tab, self.last_bond = 0, 0, "Runners", -10
        self.modal = self.bag = self.ws = self.last_ca = None
        self.coins, self.hot, self.wallets, self.fresh = [], [], [], deque(maxlen=500)
        self.moves = Widget()

    def tell(self, *args, **kwargs):
        self.said.append((args, kwargs))

    def reveal(self, *args):
        pass

    def apps(self):
        return []

    def fill_card(self):
        pass

    def refresh(self):
        pass


class Workflows(unittest.TestCase):
    def setUp(self):
        self.d = Desk()
        self.clock = 1000.
        self.jobs, self.timers, self.waits = [], [], []
        # Never read or change the tester's real settings.
        files = {}
        self.enterContext(patch.object(f, "store", lambda k, v: files.update({k: json.dumps(v)})))
        self.enterContext(patch.object(f, "load", lambda k, default: json.loads(files[k]) if k in files else default))
        self.enterContext(patch("time.monotonic", lambda: self.clock))
        self.enterContext(patch("time.time", lambda: self.clock))
        self.enterContext(patch.object(t, "thread", lambda work, done: self.jobs.append((work, done))))
        self.enterContext(patch.object(t.GLib, "timeout_add_seconds", lambda n, fn: self.timers.append((n, fn))))
        self.enterContext(patch.object(t.GLib, "timeout_add", lambda n, fn: self.waits.append((n, fn))))
        self.web = self.enterContext(patch.object(f._web, "open", side_effect=AssertionError("network")))
        self.addCleanup(self.web.assert_not_called)
        ui.switch_live(True)
        for q in f._requests.values():
            q.clear()

    def coin(self, ca=CA, price=1., **more):
        return dict({"ca": ca, "symbol": "S", "name": "same", "price": price, "liq": 10000,
                     "mc": 30000 * price, "image": "", "change": 0, "at": self.clock, "pair": CA,
                     "sol": 480 * price, "dex": "pumpswap", "liq_known": True}, **more)

    def test_chart_asks_again_after_a_refusal_and_stops_when_closed(self):
        d = self.d
        d.coin_panel(CA, self.coin())
        before = len(self.jobs)
        refused = self.jobs[0][1]    # the chart is the first job
        refused(None)
        again = [fn for n, fn in self.timers if n == 12]
        self.assertEqual(len(again), 1)
        again[0]()
        self.assertEqual(len(self.jobs), before + 1)
        self.jobs[-1][1]([1, 2, 3])    # too few points for a chart is an answer, not a refusal
        self.assertEqual(len([1 for n, _ in self.timers if n == 12]), 1)
        refused(None)
        d.close()
        [fn for n, fn in self.timers if n == 12][-1]()
        self.assertEqual(len(self.jobs), before + 1)

    def test_chart_is_reused_for_a_minute(self):
        rows = {"data": {"attributes": {"ohlcv_list": [[i, 1, 1, 1, i + 1, 1] for i in range(6)]}}}
        with patch.object(f, "get", return_value=json.dumps(rows).encode()) as get:
            f._charts.clear()
            self.assertEqual(f.chart(CA), [1, 2, 3, 4, 5, 6])
            self.clock += 30
            f.chart(CA)
            self.assertEqual(get.call_count, 1)
            self.clock += 31
            f.chart(CA)
            self.assertEqual(get.call_count, 2)
        f._charts.clear()

    def test_flow_zero_unknown_and_bad_numbers(self):
        for n in (None, "0", False, -1, 2.5):
            c = f._pair({"txns": {"m5": {"buys": 0, "sells": n}}, "priceUsd": "NaN",
                         "liquidity": {"usd": True}, "fdv": 7000})
            self.assertEqual(f.flow(c), "5m   0 buys   Unknown sells")
            self.assertEqual((f.cap(c), f.change(c)), ("Unknown", "Unknown"))
            self.assertIn("Pool Unknown", t.quote_lines(c)[0])
            self.assertEqual(c["price"], 0)
        self.assertIn("Curve", t.quote_lines(self.coin(dex="pumpfun"))[0])
        self.assertIn("Pool $10K", t.quote_lines(self.coin())[0])
        self.assertEqual(f.change(f._pair({"priceChange": {"h1": "0"}})), "+0.0%")
        self.assertIn("Unknown", t.quote_lines(self.coin(at=974))[0])
        for at in (1001, None, float("nan"), "0"):
            self.assertTrue(f.stale({"at": at}))
        self.assertEqual([f.age(v) for v in (-1, 0, 75, 3600, 86400)], ["Unknown", "0s", "1m", "1h", "1d"])

    def test_checks_first_known_and_gaps(self):
        base = {}
        def row(val, at=1000):
            return t.check_rows({"rows": [("Dev wallet", val, "warn")], "at": at}, base)[0][1]
        self.assertEqual(row("Unknown"), "Unknown")
        self.assertEqual(row("7%"), "7%")
        self.assertEqual(row("Unknown"), "Unknown")
        self.assertEqual(row("0%"), "7% \u2192 0%")
        self.assertEqual(row("5%", 901), "Unknown")
        self.assertEqual(row("7%"), "7%")

    def test_panel_ticks_and_out_of_order_checks(self):
        d = self.d
        d.coin_panel(CA, self.coin())
        m = d.modal
        timers = dict(self.timers)
        self.assertEqual(set(timers), {1, 45})
        self.assertEqual(len(self.jobs), 3)  # chart, vamps, checks
        report = lambda v: {"at": self.clock, "rows": [("Dev wallet", v, "warn")]}
        self.jobs[-1][1](report("8%"))
        self.clock += 10
        d.priced({CA: self.coin(price=.7, buys=9, sells=18)})
        self.assertIn("5m   9 buys   18 sells", m.labels())
        self.assertIn("$21K", m.labels())
        self.clock += 35
        timers[1]()
        self.assertIn("Unknown", m.labels())
        timers[45]()
        timers[45]()
        self.jobs[-1][1](report("1%"))
        self.jobs[-2][1](report("4%"))
        self.assertIn("8% \u2192 1%", m.labels())
        self.assertEqual(len(self.jobs), 5)
        d.close()
        self.assertFalse(timers[45]())
        self.assertFalse(timers[1]())
        self.jobs[-1][1](report("2%"))
        self.assertNotIn("8% \u2192 2%", m.labels())

    def test_panel_first_lookup_late(self):
        d = self.d
        d.coin_panel(CA)
        lookup = self.jobs[-1][1]
        d.priced({CA: self.coin()})
        self.clock += 1
        lookup(self.coin(price=.2))
        self.assertIn("$30K", d.modal.labels())
        self.assertNotIn("$6K", d.modal.labels())

    def test_seen_same_symbol_distinct_mints_and_expiry(self):
        d = self.d
        d.remember(self.coin(at=900))
        d.remember(self.coin(pair=""))
        self.assertFalse(d.recent)
        d.remember(self.coin())
        d.remember(self.coin(CB))
        self.clock += 20
        d.remember(self.coin(price=.5))
        self.assertEqual([x[0] for x in d.local_hits("same")], [CA, CB])
        self.assertIn("50.0%", d.lookback(CA, self.coin(price=.5)))
        self.assertIn("Unknown", d.lookback(CA, self.coin(pair=CB)))
        self.assertEqual(len(list(d.local_hits(CB))), 1)
        self.clock += 301
        self.assertFalse(d.focus_coins())
        self.assertEqual(len(d.recent), 2)
        for i in range(100):
            d.remember(self.coin(str(i)))
        self.assertEqual(len(d.recent), 40)
        self.assertEqual(len(d.focus_coins()), 8)

    def test_private_notes_round_trip_delete_and_failure(self):
        d = self.d
        self.assertIsNone(d.save_memo(self.coin(), "chat\x1b idea"))
        self.assertEqual(f.load("memos.json", {})[CA]["text"], "chat idea")
        for bad in (CA + CB, "word " * 12, "n" * 121, "ab" * 32):
            self.assertTrue(d.save_memo(self.coin(), bad))
        with patch.object(f, "store", side_effect=OSError()):
            self.assertTrue(d.save_memo(self.coin(), "replacement"))
        self.assertEqual(next(d.local_hits(""))[2], "chat idea")
        self.assertFalse(list(d.local_hits("idea")))
        d.memos.update({str(i): {} for i in range(99)})
        self.assertTrue(d.save_memo(self.coin(CB), "limit"))
        self.assertIsNone(d.save_memo(self.coin(), ""))
        self.assertNotIn(CA, f.load("memos.json", {}))

    def test_keyboard_pages_and_private_editor(self):
        d = self.d
        d.remember(self.coin())
        d.open_search()
        entry = next(w for w in d.modal.walk() if "activate" in w.events)
        for key in (t.Gdk.KEY_F3, t.Gdk.KEY_F4, t.Gdk.KEY_F2):
            self.assertTrue(entry.emit("key-press-event", SimpleNamespace(keyval=key)))
        self.assertTrue(any(CA[:5] in x for x in d.modal.labels()))
        self.assertFalse(self.jobs)
        entry.emit("activate")
        self.assertEqual(d.modal.ca, CA)
        d.priced({CA: self.coin()})
        button = next(w.parent for w in d.modal.walk() if w.text.startswith("Note "))
        button.emit("clicked")
        self.assertEqual(d.modal.kind, "memo")
        e = next(w for w in d.modal.walk() if "activate" in w.events)
        e.set_text("one private line")
        d.seen(CB, d.clips)
        self.jobs[-1][1](self.coin(CB))
        self.assertEqual(d.modal.kind, "memo")
        e.emit("activate")
        self.assertEqual(d.memos[CA]["text"], "one private line")
        self.assertIn("Note   one private line", d.modal.labels())

    def test_pasted_chat_exact_address_and_no_secret(self):
        d = self.d
        d.open_search()
        entry = next(w for w in d.modal.walk() if "activate" in w.events)
        entry.set_text("new ticker " + CA + " here")
        self.assertIn("DYOR on this coin", d.modal.labels())
        self.assertFalse(self.jobs)
        # a normal chat message is as long as a seed phrase. Only the address is offered, and nothing is sent by typing
        entry.set_text("word " * 12 + CA)
        self.assertIn("DYOR on this coin", d.modal.labels())
        self.assertFalse(self.jobs)
        entry.set_text("word " * 12)
        self.assertNotIn("DYOR on this coin", d.modal.labels())
        self.assertEqual(entry.text, "")

    def test_movement_gaps_pool_age_and_rank(self):
        d = self.d
        for ca in (CA, CB):
            d.remember(self.coin(ca))
            d.sample(self.coin(ca))
        self.clock += 11
        d.priced({CA: self.coin(price=1.1), CB: self.coin(CB, .5)})
        self.assertEqual([r[0]["ca"] for r in d.movers()], [CB, CA])
        self.assertEqual(d.movers()[0][1:], (-50, 11, 0))
        self.assertFalse(d.said)
        self.assertIn("Moves", d.moves.labels())
        self.clock += 10
        d.priced({CA: self.coin(pair=CB), CB: self.coin(CB, 0)})
        self.assertFalse(d.movers())
        h = [(i, 1, 2, "a") for i in range(0, 105, 10)]
        self.assertEqual(t.movement(h, 100)[1], 60)
        self.assertIsNone(t.movement(h, 126))
        self.assertIsNone(t.movement(h[::4], 80))
        self.assertIsNone(t.movement(h[-1:], 100))
        self.assertIsNone(t.movement(h, 99))

    def test_alarm_boundaries_escalation_and_cooldown(self):
        for seconds, price, want in ((30, .70, 1), (31, .7, 0), (10, .701, 0), (10, 0, 0)):
            d = Desk()
            d.danger(self.coin(at=self.clock - seconds))
            d.danger(self.coin(price=price))
            self.assertEqual(len(d.said), want)
        d = self.d
        d.watch[CA] = dict(self.coin(), mark=30000)
        for p in (1, .69, .6, .49, .45):
            self.clock += 10
            d.priced({CA: self.coin(price=p)})
        self.assertEqual(len(d.said), 2)
        self.assertTrue(all(kwargs["urgent"] for _, kwargs in d.said))
        self.assertIn("10s", d.said[0][0][1])
        self.assertIn("three minutes", d.said[1][0][1])
        self.clock += 610
        d.sample(self.coin())
        self.clock += 10
        d.sample(self.coin(price=.65))
        self.assertEqual(len(d.said), 3)

    def test_rotation_disjoint_batches_and_late_unfollow(self):
        d = self.d
        d.held = {str(i): 1 for i in range(351)}
        d.bonds = [self.coin("b" + str(i)) for i in range(20)]
        for i in range(8):
            d.remember(self.coin(str(i)))
        d.modal = SimpleNamespace(kind="coin", ca=CA)
        batches = []
        def latest(key, work, done):
            work()
            return True
        with patch.object(t, "latest", latest), patch.object(f, "prices", lambda cas: batches.append(set(cas))), \
                patch.object(f, "prices_all", lambda cas: (batches.append(set(cas)), 0)):
            for _ in range(3):
                d.poll()
        self.assertEqual([len(b) for b in batches], [29, 150] * 3)
        self.assertFalse(batches[0] & batches[1])
        self.assertTrue(set(d.held) <= set.union(*batches))
        d.held.clear()
        d.priced({"45": self.coin("45")})
        self.assertNotIn("45", d.now)

    def test_samples_stale_late_unrelated_pool_and_bounds(self):
        d = self.d
        d.held[CA] = 1
        d.priced({CA: self.coin()})
        d.priced({CA: self.coin(at=999, price=.4)})
        d.priced({CA: self.coin(CB, .4)})
        self.clock += 100
        d.priced({CA: self.coin(at=1010, price=.4)})
        self.assertEqual(d.now[CA]["price"], 1)
        for i in range(120):
            self.clock += 1
            d.priced({CA: self.coin(pair=str(i // 60), price=1 if i < 60 else .2)})
        self.assertFalse(d.said)
        self.assertEqual(len(d.past[CA]), 30)
        d.held.clear()
        d.poll()
        self.assertFalse(d.past or d.now or d.at)

    def test_bond_baseline_delay_drop_and_pool_change(self):
        d = self.d
        d.bonded(self.coin())
        d.bonded(self.coin(CB))
        self.assertEqual([w[0] for w in self.waits], [1, 10000])
        self.waits[0][1]()
        self.clock += 10
        d.priced({CB: self.coin(CB, .25)})
        self.waits[1][1]()
        self.assertEqual(len(d.said), 1)
        self.assertIn("75.0%", d.bonded_coins()[0]["delta"])
        self.assertEqual(d.bonds[0]["price"], 1)
        self.clock += 1
        d.priced({CB: self.coin(CB, .2, pair=CB)})
        self.assertEqual(d.bonded_coins()[0]["delta"], "Unknown")
        self.clock += 181
        self.assertFalse(d.focus_coins())
        self.assertIn("ago", d.bonded_coins()[0]["note"])

    def test_stale_queued_bond_recheck_and_off(self):
        for answer in (None, self.coin(pair=CB), self.coin(price=.4), self.coin(), self.coin(price=0)):
            d = Desk()
            d.bonded(self.coin())
            self.clock += 10
            self.waits[-1][1]()
            done = self.jobs[-1][1]
            done(dict(answer, at=self.clock) if answer else None)
            self.assertEqual(len(d.said), int(bool(answer and answer["price"] == 1 and answer["pair"] == CA)))
            d.conf["live"] = False
            d.said.clear()
            done(self.coin())
            self.assertFalse(d.said)

    def test_bond_burst_bounded_and_aged_out(self):
        d = self.d
        for n in range(100):
            d.bonded(self.coin(str(n)))
        self.assertEqual(len(d.bonds), 20)
        self.assertLessEqual(len(self.waits), 4)
        self.clock += 60
        for _, fn in self.waits:
            fn()
        self.assertFalse(d.said or self.jobs)

    def test_offline_epoch_ignores_inflight_and_keeps_notes(self):
        d = self.d
        d.save_memo(self.coin(), "reason")
        d.remember(self.coin())
        d.sample(self.coin())
        d.bonded(self.coin())
        d.flip("live")
        self.assertFalse(f.live() or d.recent or d.now or d.bonds or d.past)
        d.coin_panel(CA)
        d.poll()
        d.priced({CA: self.coin()})
        d.seen(CA, 0)
        d.poll_fresh()
        self.assertFalse(self.jobs or d.now)
        self.assertIn("Note   reason", d.modal.labels())
        d.flip("live")
        self.waits[-1][1]()
        self.assertFalse(d.said)
        self.assertTrue(f.live())

    def test_real_thread_completion_after_off_on(self):
        received, idle = [], []
        with patch.object(ui.GLib, "idle_add", side_effect=idle.append), patch.object(ui.threading, "Thread") as th:
            ui.thread(lambda: "stale", received.append)
            worker = th.call_args.kwargs["target"]
            try:
                worker()
            finally:
                del f.worker.generation
            ui.switch_live(False)
            ui.switch_live(True)
            idle.pop()()
        self.assertFalse(received)

    def test_cli_switch_and_rolling_limits(self):
        f.store("shell.json", {"live": False})
        with contextlib.redirect_stderr(io.StringIO()), patch.object(f.worker, "cli", False, create=True):
            self.assertEqual(pump["main"](["dyor", CA]), 1)
            self.assertFalse(f.live())
        for host, (limit, span) in f._LIMITS.items():
            for _ in range(limit):
                f.budget(host)
            with self.assertRaises(OSError):
                f.budget(host)
            self.clock += span
            f.budget(host)
            self.assertEqual(len(f._requests[host]), 1)

    def test_cli_dyor_and_calls_offline(self):
        coin = self.coin(volume=0, volume_known=False, change_known=False, buys=3, sells=0)
        out = io.StringIO()
        with patch.object(f.worker, "cli", False, create=True), contextlib.redirect_stdout(out), \
                patch.object(f, "search", return_value=[coin]), patch.object(f, "checks", side_effect=OSError):
            self.assertEqual(pump["main"](["dyor", CA]), 0)
            f.store("shell.json", {"live": False})
            f.store("calls.json", [dict(coin, time=1000)])
            self.assertEqual(pump["main"](["calls"]), 0)
        self.assertIn("3 buys   0 sells", out.getvalue())
        self.assertGreaterEqual(out.getvalue().count("Unknown"), 4)

    def test_copy_then_callout_wrong_missing_or_late_quote(self):
        d = self.d
        d.clip = MagicMock()
        d.copy(CA)
        d.clip.set_text.assert_called_once_with(CA, -1)
        d.callout = MagicMock()
        for reply in (self.coin(CB), self.coin(mc=0), None, self.coin(at=974)):
            d.callout_last()
            self.jobs.pop()[1](reply)
        self.assertEqual(len(d.said), 4)
        d.callout_last()
        d.copy(CB)
        self.jobs.pop()[1](self.coin())
        d.callout.assert_not_called()
        d.callout_last()
        self.jobs.pop()[1](self.coin(CB))
        d.callout.assert_called_once_with(self.coin(CB))
        d.conf["live"] = False
        d.callout_last()
        self.assertFalse(self.jobs)

    def test_card_uses_quote_time_even_after_redraw(self):
        c = self.coin()
        self.clock += 20
        self.assertEqual(f.quote_time(c), "1970-01-01 00:16:40 UTC")
        self.assertEqual(f.quote_time({}), "Unknown")
        self.assertEqual(f.quote_time(self.coin(at=2000)), "Unknown")

    def test_stale_card_refresh_does_not_reopen_dismissed_panel(self):
        d = self.d
        d.modal = Widget()
        d.callout(self.coin(at=970))
        d.close()
        self.jobs.pop()[1](self.coin())
        self.assertIsNone(d.modal)
        self.assertFalse(d.said)

    def test_watch_stale_goal_and_short_move(self):
        d = self.d
        d.toggle_watch(self.coin(at=900))
        self.assertFalse(d.watch)
        d.toggle_watch(self.coin())
        e = next(w for w in d.modal.walk() if "activate" in w.events)
        e.set_text("moon")
        e.emit("activate")
        self.assertEqual(d.modal.kind, "goal")
        e.set_text("35K")
        e.emit("activate")
        self.assertEqual(d.watch[CA]["goal"], 35000)
        d.priced({CA: self.coin()})
        self.clock += 10
        d.priced({CA: self.coin(price=1.2)})
        self.assertEqual(d.watch[CA]["goal"], 0)
        self.assertEqual(d.watch_coins()[0]["delta"], "+20.0%")
        self.clock += 26
        self.assertEqual(d.watch_coins()[0]["delta"], "Unknown")

    def test_slow_bond_lookup_cannot_override_newer_dump(self):
        d = self.d
        d.bonded(self.coin())
        self.clock += 10
        self.waits[0][1]()
        d.priced({CA: self.coin(price=.2)})
        self.clock += 1
        self.jobs[-1][1](self.coin())
        self.assertFalse(d.said)
        self.assertEqual(d.now[CA]["price"], .2)

    def test_old_worker_cannot_start_another_batch(self):
        epoch = f.generation
        ui.switch_live(False)
        ui.switch_live(True)
        with patch.object(f.worker, "generation", epoch, create=True):
            self.assertFalse(f.live())
            with self.assertRaises(OSError):
                f._open("unused", 1, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
