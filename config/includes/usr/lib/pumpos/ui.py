"""Small building blocks shared by the PumpOS shell windows."""
import hashlib
import os
import subprocess
import threading
import shutil
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402
import cairo  # noqa: E402
import pumpfeed as feed  # noqa: E402

CACHE = os.path.expanduser("~/.cache/pumpos")
PIC_HOSTS = ("geckoterminal.com", "coingecko.com", "dexscreener.com")


def lab(text="", *classes, xalign=0.0, width=0):
    w = Gtk.Label(label=text, xalign=xalign)
    for c in classes:
        w.get_style_context().add_class(c)
    if width:
        w.set_ellipsize(Pango.EllipsizeMode.END)
        w.set_max_width_chars(width)
    return w


def btn(child, css, fn, tip=None):
    b = Gtk.Button()
    b.add(child if isinstance(child, Gtk.Widget) else Gtk.Label(label=child))
    b.get_style_context().add_class(css)
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.connect("clicked", lambda *_: fn())
    if tip:
        b.set_tooltip_text(tip)
        b.get_accessible().set_name(tip)
    return b


def icon(name, px):
    im = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
    im.set_pixel_size(px)
    return im


def pack(box, *kids, pad=0):
    for k in kids:
        box.pack_start(k, False, False, pad)
    return box


def rounded(win):
    """Let a window have round corners: see-through behind its box."""
    vis = win.get_screen().get_rgba_visual()
    if vis and win.get_screen().is_composited():
        win.set_visual(vis)
    win.get_style_context().add_class("clear")


def round_pic(pb):
    w, h = pb.get_width(), pb.get_height()
    r, s = w * .24, cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(s)
    for x, y, a in ((w - r, r, -1), (w - r, h - r, 0), (r, h - r, 1), (r, r, 2)):
        c.arc(x, y, r, a * 1.5708, (a + 1) * 1.5708)
    c.clip()
    Gdk.cairo_set_source_pixbuf(c, pb, 0, 0)
    c.paint()
    return Gdk.pixbuf_get_from_surface(s, 0, 0, w, h)


def run(*argv):
    try:
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def web(path=""):
    run("firefox-esr", "--new-tab", path if path.startswith("https://") else f"https://pump.fun/{path}")


_turn = {}


def switch_live(on):
    feed.ONLINE = on
    feed.generation += 1
    _turn.clear()


def latest(key, work, done, wait=60):
    """Like thread(), for things asked again and again: one at a time, and a late answer never replaces a newer one."""
    now = time.monotonic()
    if key in _turn and now - _turn[key] < wait:
        return False
    _turn[key] = now
    def finish(r):
        if _turn.get(key) == now:
            del _turn[key]
            done(r)
    thread(work, finish)
    return True


def thread(work, done):
    """Run work() off the UI thread, then done(result or None) on it."""
    epoch = feed.generation
    def go():
        feed.worker.generation = epoch
        try:
            r = work()
        except Exception:
            r = None
        GLib.idle_add(lambda: (done(r) if epoch == feed.generation else None, False)[1])
    threading.Thread(target=go, daemon=True).start()


def pic_file(url):
    """Download a coin picture once and return where it is. Call it off the UI thread."""
    f = os.path.join(CACHE, "pics", hashlib.sha256(url.encode()).hexdigest())
    if not os.path.exists(f):
        data = feed.get(url, 3_000_000, PIC_HOSTS)
        if not data.startswith((b"\x89PNG", b"\xff\xd8", b"GIF8")) and data[8:12] != b"WEBP":
            raise OSError("not a picture")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        part = f"{f}.{threading.get_ident()}"
        with open(part, "wb") as h:
            h.write(data)
        _, w, h = GdkPixbuf.Pixbuf.get_file_info(part)
        if not 0 < w <= 4096 or not 0 < h <= 4096:    # a small file can unpack into a huge picture
            os.remove(part)
            raise OSError("picture too large")
        os.replace(part, f)
    return f


def tidy_pics(days=7, most=150_000_000):
    """Forget old pictures, and the oldest ones first when there are too many."""
    folder, now, total = os.path.join(CACHE, "pics"), time.time(), 0
    try:
        for e in os.scandir(CACHE):    # callout drafts left by a crash
            if e.name.startswith("card-") and now - e.stat().st_mtime > 86400:
                shutil.rmtree(e.path, ignore_errors=True)
        files = sorted(((e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(folder)), reverse=True)
    except OSError:
        return
    for when, size, path in files:
        total += size
        if now - when > days * 86400 or total > most:
            try:
                os.remove(path)
            except OSError:
                pass


_pics = {}
def coin_pic(url, px, im):
    """Fill im with a coin's picture, cached in memory and on disk."""
    key = im.pump_pic = (url, px)
    if key in _pics:
        im.set_from_pixbuf(_pics[key])
        return
    im.set_from_icon_name("pumpos-coin", Gtk.IconSize.BUTTON)
    im.set_pixel_size(px)
    if not url.startswith("https://"):
        return
    def work():
        return round_pic(GdkPixbuf.Pixbuf.new_from_file_at_scale(pic_file(url), px, px, False))
    def done(pb):
        if pb and im.pump_pic == key:
            if len(_pics) > 300:
                _pics.clear()
            _pics[key] = pb
            im.set_from_pixbuf(pb)
    thread(work, done)


def coin_row(c, px=34):
    """One coin. 'note' replaces the ticker's second half, 'value' (what the user holds) replaces the market cap."""
    row = Gtk.Box(spacing=10)
    im = Gtk.Image()
    coin_pic(c["image"], px, im)
    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    under = c["symbol"] + (f" \u00b7 {c['note']}" if c.get("note") else "")
    name = c["name"] or c["symbol"]
    if c.get("delta") is not None and c.get("note"):
        name, under = f"{c['symbol']}   {name}", c["note"]
    pack(left, lab(name, "name", width=19), lab(under, "small", "mid", width=27))
    right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    value = feed.usd(c["value"]) if "value" in c else feed.cap(c)
    delta = c.get("delta", feed.change(c))
    color = "mid" if delta == "Unknown" else "up" if delta.startswith("+") else "down"
    pack(right, lab(value, "name", xalign=1), lab(delta, "small", color, xalign=1))
    pack(row, im)
    row.pack_start(left, True, True, 0)
    row.pack_end(right, False, False, 0)
    return row


def spark(points, w, h):
    """A one-hour price line, green when it ends higher than it started."""
    area = Gtk.DrawingArea()
    area.set_size_request(w, h)
    lo, hi = min(points), max(points)
    rgb = (.4, 1, .6) if points[-1] >= points[0] else (1, .4, .5)
    def draw(_a, c):
        W, H = area.get_allocated_width(), area.get_allocated_height()
        xy = [(i * W / (len(points) - 1), H - 5 - (p - lo) / ((hi - lo) or 1) * (H - 10)) for i, p in enumerate(points)]
        c.move_to(0, H)
        for x, y in xy:
            c.line_to(x, y)
        c.line_to(W, H)
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgba(0, *rgb, .25)
        g.add_color_stop_rgba(1, *rgb, 0)
        c.set_source(g)
        c.fill()
        c.move_to(*xy[0])
        for x, y in xy[1:]:
            c.line_to(x, y)
        c.set_source_rgb(*rgb)
        c.set_line_width(2)
        c.stroke()
    area.connect("draw", draw)
    return area
