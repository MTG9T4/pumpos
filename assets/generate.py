#!/usr/bin/env python3
"""Draws every PumpOS picture: logo, pill, wallpapers, boot splash, boot menu, window
buttons, app icons and installer art. Usage: generate.py <root> <grubdir> <fontdir>"""
import math, os, random, subprocess, sys, wave, array
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT, GRUB, FONTS = sys.argv[1:4]
BG, CARD, MUTED, LINE = "#0e0f11", "#16181b", "#1e2024", "#2e3137"
GREEN, INK, TEXT, DIM, RED = "#66ff99", "#052e16", "#ebebeb", "#9196a1", "#ff6680"
jobs = []

def path(rel, root=ROOT):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p

def text(rel, body, root=ROOT):
    with open(path(rel, root), "w", newline="\n") as f:
        f.write(body)

def svg(rel, body, w, h, out_w=None, keep=False, root=ROOT):
    """Write an SVG and queue its PNG."""
    src = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>'
    if keep:
        text(rel + ".svg", src, root)
    if out_w:
        jobs.append((src, path(rel + ".png", root), out_w))

def render(job):
    src, out, w = job
    subprocess.run(["rsvg-convert", "-w", str(w), "-o", out], input=src.encode(), check=True)

def font(size, weight="Regular"):
    return ImageFont.truetype(f"{FONTS}/Geist-{weight}.ttf", size)

def pill(cx, cy, length, width, angle=45, uid="p", shadow=True):
    """A two-tone capsule: white top half, green bottom half. Drawn from scratch."""
    r, L = width / 2, length / 2
    sh = f'<ellipse cx="{cx}" cy="{cy + L * .92}" rx="{L * .62}" ry="{r * .22}" fill="#000" opacity=".45" filter="url(#{uid}b)"/>' if shadow else ""
    return f'''<defs>
<linearGradient id="{uid}g" x1="0" x2="1"><stop offset="0" stop-color="#b6ffd0"/><stop offset=".3" stop-color="#4cf08a"/><stop offset=".72" stop-color="#1fc363"/><stop offset="1" stop-color="#0c7a3b"/></linearGradient>
<linearGradient id="{uid}w" x1="0" x2="1"><stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#f1f5f3"/><stop offset=".82" stop-color="#c6d0cb"/><stop offset="1" stop-color="#94a39b"/></linearGradient>
<filter id="{uid}b" x="-50%" y="-200%" width="200%" height="500%"><feGaussianBlur stdDeviation="{width * .12}"/></filter></defs>{sh}
<g transform="translate({cx} {cy}) rotate({angle})">
<path d="M{-r} 0V{-L + r}A{r} {r} 0 0 1 {r} {-L + r}V0Z" fill="url(#{uid}w)"/>
<path d="M{-r} 0V{L - r}A{r} {r} 0 0 0 {r} {L - r}V0Z" fill="url(#{uid}g)"/>
<rect x="{-r}" y="{-width * .03}" width="{width}" height="{width * .06}" fill="#04351a" opacity=".35"/>
<rect x="{-r * .66}" y="{-L + r * .7}" width="{r * .26}" height="{L - r * .95}" rx="{r * .13}" fill="#fff" opacity=".95"/>
<rect x="{-r * .66}" y="{r * .2}" width="{r * .26}" height="{L - r * 1.05}" rx="{r * .13}" fill="#eafff1" opacity=".75"/></g>'''

def mark(x, y, size, uid="m", solid=False):
    """The PumpOS logo: a power button whose bar is a capsule. In a square of `size`, from its top left corner.
    solid gives it light and shadow, for the big pictures."""
    k, r, w, gap = size / 100, 31, 11.5, math.radians(33)
    dx, dy = r * math.sin(gap), r * math.cos(gap)
    ring = f'<path d="M{50 + dx:.3f} {51 - dy:.3f}A{r} {r} 0 1 1 {50 - dx:.3f} {51 - dy:.3f}" fill="none" stroke-linecap="round" stroke-width="%s" stroke="%s" %s/>'
    flat = ('<path d="M42 28V16a8 8 0 0 1 16 0V28Z" fill="#fff"/>' f'<path d="M42 28V42a8 8 0 0 0 16 0V28Z" fill="{GREEN}"/>')
    if not solid:
        return f'<g transform="translate({x} {y}) scale({k})">{ring % (w, GREEN, "")}{flat}</g>'
    return f'''<defs><linearGradient id="{uid}r" gradientUnits="userSpaceOnUse" x1="20" y1="20" x2="80" y2="88"><stop offset="0" stop-color="#8dffb6"/><stop offset=".4" stop-color="#4cf08a"/><stop offset="1" stop-color="#12913f"/></linearGradient>
<filter id="{uid}s" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="2.6"/></filter></defs>
<g transform="translate({x} {y}) scale({k})"><g filter="url(#{uid}s)" opacity=".5" transform="translate(0 3)">{ring % (w, "#000", "")}</g>{ring % (w, f"url(#{uid}r)", "")}
<path d="M{50 - 33.6 * math.sin(math.radians(38)):.2f} {51 - 33.6 * math.cos(math.radians(38)):.2f}A33.6 33.6 0 0 0 {50 - 33.6:.2f} 55" fill="none" stroke="#eafff1" stroke-width="1.7" stroke-linecap="round" opacity=".75"/>
{pill(50, 29, 42, 16, 0, uid + "c", False)}</g>'''

# ---------- logo, and the capsule from inside it for everything that is about coins
LOGO = mark(0, 0, 256)
COIN = pill(128, 128, 216, 92, 0, "l", False)
svg("usr/share/pumpos/logo", LOGO, 256, 256, 512, True)
svg("usr/share/pumpos/capsule", COIN, 256, 256, 512, True)
for name, art in (("pumpos", LOGO), ("pumpos-coin", COIN)):
    for s in (16, 24, 32, 48, 64, 128, 256):
        svg(f"usr/share/icons/hicolor/{s}x{s}/apps/{name}", art, 256, 256, s)
    svg(f"usr/share/icons/hicolor/scalable/apps/{name}", art, 256, 256, None, True)

# ---------- app icons: a coin tile with a small capsule badge, the way coins look on the site
GLYPH = {
 "terminal": '<path d="M76 92l34 34-34 34M128 164h52"/>',
 "files": '<path d="M68 96a12 12 0 0 1 12-12h28l16 18h52a12 12 0 0 1 12 12v46a12 12 0 0 1-12 12H80a12 12 0 0 1-12-12z"/>',
 "text": '<path d="M88 70h54l30 30v86H88zM140 70v32h32M106 128h48M106 152h34"/>',
 "image": '<rect x="68" y="76" width="120" height="100" rx="12"/><circle cx="104" cy="110" r="10"/><path d="M72 166l38-32 24 20 22-20 30 28"/>',
 "video": '<path d="M100 80v96l76-48z"/>',
 "shot": '<path d="M68 104V80h24M164 80h24v24M188 152v24h-24M92 176H68v-24"/><circle cx="128" cy="128" r="18"/>',
 "tasks": '<path d="M64 132h28l16-46 26 88 18-42h40"/>',
 "settings": '<path d="M70 96h66M164 96h22M70 160h22M120 160h66"/><circle cx="150" cy="96" r="14"/><circle cx="106" cy="160" r="14"/>',
 "sound": '<path d="M72 110v36h24l32 26V84L96 110zM150 106a30 30 0 0 1 0 44M168 90a52 52 0 0 1 0 76"/>',
 "calc": '<rect x="80" y="66" width="96" height="124" rx="12"/><path d="M98 92h60M100 124h4M126 124h4M152 124h4M100 158h4M126 158h4M152 158h4"/>',
 "install": '<path d="M128 68v74M98 114l30 30 30-30M70 158v22h116v-22"/>',
 "home": '<path d="M68 126l60-52 60 52M84 116v64h88v-64M114 180v-36h28v36"/>',
 "trash": '<path d="M76 92h104M108 92V74h40v18M88 92l8 92h64l8-92M114 116v44M142 116v44"/>',
 "drive": '<path d="M68 140l20-60h80l20 60v36H68zM68 140h120M160 158h4"/>',
 "archive": '<rect x="68" y="74" width="120" height="30" rx="8"/><path d="M78 104v76h100v-76M112 130h32"/>',
 "doc": '<path d="M88 70h80v116H88zM106 96h44M106 120h44M106 144h26"/>',
 "bluetooth": '<path d="M96 100l64 56-32 28V72l32 28-64 56"/>',
 "network": '<path d="M70 112a84 84 0 0 1 116 0M90 136a54 54 0 0 1 76 0M110 158a26 26 0 0 1 36 0M128 178h.1"/>',
}
TILE = {"web": "#15803d", "terminal": "#123a23", "files": "#14532d", "text": "#1e3a8a", "image": "#581c87", "video": "#831843",
 "shot": "#713f12", "tasks": "#14532d", "settings": "#2e3135", "sound": "#7c2d12", "calc": "#1e3a8a",
 "install": "#15803d", "home": "#14532d", "trash": "#2e3135", "drive": "#2e3135", "archive": "#713f12",
 "doc": "#7f1d1d", "bluetooth": "#1e3a8a", "network": "#14532d"}
STROKE = {"#1e3a8a": "#93c5fd", "#581c87": "#d8b4fe", "#831843": "#f9a8d4", "#713f12": "#ffe666",
 "#2e3135": "#edeef0", "#7c2d12": "#fdba74", "#7f1d1d": "#ff99aa"}
NAMES = {
 "terminal": ["org.xfce.terminal", "utilities-terminal", "xfce4-terminal", "org.xfce.terminalemulator"],
 "files": ["org.xfce.thunar", "system-file-manager", "Thunar", "org.xfce.filemanager"],
 "text": ["org.xfce.mousepad", "accessories-text-editor", "mousepad"],
 "image": ["org.xfce.ristretto", "ristretto", "multimedia-photo-viewer"],
 "video": ["mpv"], "shot": ["org.xfce.screenshooter", "applets-screenshooter"],
 "tasks": ["org.xfce.taskmanager", "utilities-system-monitor"],
 "settings": ["org.xfce.settings.manager", "preferences-desktop", "preferences-system"],
 "sound": ["multimedia-volume-control", "pavucontrol", "org.pulseaudio.pavucontrol"],
 "calc": ["galculator", "accessories-calculator"], "install": ["pumpos-install", "calamares"],
 "archive": ["xarchiver", "engrampa", "org.xfce.xarchiver"], "doc": ["atril"],
 "bluetooth": ["blueman"], "network": ["nm-connection-editor", "preferences-system-network"],
}
PLACES = {"home": ["user-home"], "trash": ["user-trash", "user-trash-full"]}
DEVICES = {"drive": ["drive-harddisk", "drive-removable-media", "media-removable"]}

def tile(kind):
    c = TILE[kind]
    badge = pill(128, 128, 148, 64, 0, "v", False) if kind == "web" else f'<circle cx="206" cy="206" r="42" fill="#0e0f11"/>{pill(206, 206, 62, 27, 0, "b", False)}'
    return f'''<defs><linearGradient id="t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c}"/><stop offset="1" stop-color="#0e0f11"/></linearGradient></defs>
<rect x="18" y="18" width="220" height="220" rx="50" fill="url(#t)" stroke="{STROKE.get(c, GREEN)}" stroke-opacity=".55" stroke-width="5"/>
<g fill="none" stroke="{STROKE.get(c, GREEN)}" stroke-width="13" stroke-linecap="round" stroke-linejoin="round">{GLYPH.get(kind, "")}</g>{badge}'''

T = "usr/share/icons/PumpOS"
for ctx, table in (("apps", NAMES), ("places", PLACES), ("devices", DEVICES)):
    for kind, names in table.items():
        for n in names:
            svg(f"{T}/scalable/{ctx}/{n}", tile(kind), 256, 256, None, True)
for n in ("firefox-esr", "firefox", "web-browser"):
    pass  # Firefox keeps its own icon
svg(f"{T}/scalable/apps/pumpfun-web", tile("web"), 256, 256, None, True)
svg(f"{T}/scalable/apps/distributor-logo", LOGO, 256, 256, None, True)

# ---------- wallpapers
W, H = 3840, 2160
def dots():
    return ('<defs><pattern id="d" width="48" height="48" patternUnits="userSpaceOnUse"><circle cx="24" cy="24" r="1.7" fill="#d9e5ff" opacity=".085"/></pattern>'
            '<radialGradient id="gl"><stop offset="0" stop-color="#66ff99" stop-opacity=".30"/><stop offset=".5" stop-color="#22c55e" stop-opacity=".09"/><stop offset="1" stop-color="#22c55e" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#66ff99" stop-opacity=".20"/><stop offset="1" stop-color="#66ff99" stop-opacity="0"/></linearGradient></defs>'
            f'<rect width="{W}" height="{H}" fill="{BG}"/><rect width="{W}" height="{H}" fill="url(#d)"/>')

def curve():
    pts = [(x, 1800 - 1900 * (x / 3050) ** 3.1) for x in range(0, 3101, 50)]
    line = " ".join(f"{x},{y:.0f}" for x, y in pts)
    return (f'<polygon points="0,{H} {line} {W},-200 {W},{H}" fill="url(#ar)"/>'
            f'<polyline points="{line}" fill="none" stroke="{GREEN}" stroke-width="7" stroke-linecap="round" opacity=".9"/>')

svg("usr/share/backgrounds/pumpos/bonding",
    dots() + '<circle cx="1620" cy="1020" r="1250" fill="url(#gl)"/>' + curve(), W, H, W)

random.seed(7)
def candles():
    out, y = "", 1560
    for i in range(62):
        step = random.gauss(-15, 62) if i < 44 else random.gauss(-38, 40)
        o, c = y, max(420, min(1760, y + step))
        up = c <= o
        col, x = (GREEN if up else RED), 70 + i * 60
        top, bot = min(o, c), max(o, c)
        wick = random.randint(12, 78)
        out += f'<path d="M{x + 17} {top - wick:.0f}V{bot + wick:.0f}" stroke="{col}" stroke-width="4"/><rect x="{x}" y="{top:.0f}" width="34" height="{max(8, bot - top):.0f}" rx="5" fill="{col}"/>'
        y = c
    return f'<g opacity=".55">{out}</g>'
svg("usr/share/backgrounds/pumpos/trenches", dots() + '<circle cx="3000" cy="700" r="1200" fill="url(#gl)"/>' + candles(), W, H, W)
svg("usr/share/backgrounds/pumpos/plain", dots() + f'<circle cx="{W // 2}" cy="{H + 200}" r="1500" fill="url(#gl)"/>', W, H, W)

# ---------- boot splash (Plymouth): the ring closes as the computer boots, then the capsule lights up
PLY = "usr/share/plymouth/themes/pumpos"
def splash():
    S, R = 420, 2
    big = S * R
    u = big / 100
    def ring(d, share, fill, width=11.5):
        """Part of the power button's ring, clockwise from the right of the gap, with round ends."""
        a0, a1, r = -57, -57 + 294 * share, 31
        d.arc([(50 - r - width / 2) * u, (51 - r - width / 2) * u, (50 + r + width / 2) * u, (51 + r + width / 2) * u], a0, a1, fill=fill, width=round(width * u))
        for a in (a0, a1):
            x, y = 50 + r * math.cos(math.radians(a)), 51 + r * math.sin(math.radians(a))
            d.ellipse([(x - width / 2) * u, (y - width / 2) * u, (x + width / 2) * u, (y + width / 2) * u], fill=fill)
    def bar(d, top, low):
        d.rounded_rectangle([42 * u, 8 * u, 58 * u, 50 * u], 8 * u, fill=low)
        d.rounded_rectangle([42 * u, 8 * u, 58 * u, 40 * u], 8 * u, fill=top)
        d.rectangle([42 * u, 28 * u, 58 * u, 40 * u], fill=low)
    f1, f2 = font(26, "SemiBold"), font(18)
    def frame(i):
        p = i / 40
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        ring(d, 1, MUTED)
        if p:
            ring(d, p, GREEN)
        bar(d, *(("#ffffff", GREEN) if p == 1 else ("#3f424a", MUTED)))
        im = im.resize((S, S), Image.LANCZOS)
        out = Image.new("RGBA", (S, S + 90), (0, 0, 0, 0))
        out.alpha_composite(im)
        d = ImageDraw.Draw(out)
        d.text((S / 2, S + 14), f"bonding curve {int(p * 100)}%", font=f1, fill=GREEN if p == 1 else TEXT, anchor="mm")
        d.text((S / 2, S + 52), "graduated" if p == 1 else "booting PumpOS", font=f2, fill=DIM, anchor="mm")
        out.save(path(f"{PLY}/f{i}.png"))
    with ThreadPoolExecutor() as ex:
        list(ex.map(frame, range(41)))
    box = Image.new("RGBA", (420, 52), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle([0, 0, 419, 51], 14, fill=CARD, outline=LINE, width=2)
    box.save(path(f"{PLY}/entry.png"))
    dot = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    ImageDraw.Draw(dot).ellipse([8, 8, 40, 40], fill=GREEN)
    dot.resize((12, 12), Image.LANCZOS).save(path(f"{PLY}/bullet.png"))
splash()

# ---------- boot menu (GRUB)
def grub():
    im = Image.new("RGB", (1920, 1080), BG)
    d = ImageDraw.Draw(im)
    for x in range(24, 1920, 24):
        for y in range(24, 1080, 24):
            d.point((x, y), fill="#26282c")
    im.save(path("background.png", GRUB))
    for name, fill, line in (("sel", GREEN, GREEN), ("box", CARD, MUTED)):
        r, n = 12, 40
        t = Image.new("RGBA", (n * 4, n * 4), (0, 0, 0, 0))
        ImageDraw.Draw(t).rounded_rectangle([0, 0, n * 4 - 1, n * 4 - 1], r * 4, fill=fill, outline=line, width=6)
        t = t.resize((n, n), Image.LANCZOS)
        cut = [0, r, n - r, n]
        for a, row in enumerate(("n", "", "s")):
            for b, col in enumerate(("w", "", "e")):
                t.crop((cut[b], cut[a], cut[b + 1], cut[a + 1])).save(path(f"{name}_{(row + col) or 'c'}.png", GRUB))
    for size, weight in ((18, "Regular"), (20, "Medium"), (40, "Bold")):
        subprocess.run(["grub-mkfont", "-s", str(size), "-n", "Geist", "-o", path(f"geist-{size}.pf2", GRUB),
                        f"{FONTS}/Geist-{weight}.ttf"], check=True)
grub()
# Secure Boot stops GRUB from loading fonts, so the title is part of the picture
svg("title", f'<g transform="translate(180 4) scale(.78)">{LOGO}</g><g font-family="Geist" text-anchor="middle"><text x="280" y="258" font-size="46" font-weight="700" fill="#fff">PumpOS</text>'
    f'<text x="280" y="294" font-size="19" fill="{DIM}">fan-made, built on Debian</text></g>', 560, 310, 560, root=GRUB)

# ---------- window frames (xfwm4)
X = "usr/share/themes/PumpOS/xfwm4"
def frames():
    TH, R = 38, 12
    for state, bg in (("active", CARD), ("inactive", BG)):
        big = Image.new("RGBA", (200 * 4, TH * 8), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, 200 * 4 - 1, TH * 8], R * 4, fill=bg, outline=LINE, width=4)
        bar = big.resize((200, TH * 2), Image.LANCZOS).crop((0, 0, 200, TH))
        bar.crop((0, 0, 14, TH)).save(path(f"{X}/top-left-{state}.png"))
        bar.crop((186, 0, 200, TH)).save(path(f"{X}/top-right-{state}.png"))
        for i in range(1, 6):
            bar.crop((90, 0, 98, TH)).save(path(f"{X}/title-{i}-{state}.png"))
        Image.new("RGBA", (1, 16), LINE).save(path(f"{X}/left-{state}.png"))
        Image.new("RGBA", (1, 16), LINE).save(path(f"{X}/right-{state}.png"))
        Image.new("RGBA", (16, 1), LINE).save(path(f"{X}/bottom-{state}.png"))
        for c in ("left", "right"):
            Image.new("RGBA", (1, 1), LINE).save(path(f"{X}/bottom-{c}-{state}.png"))
        for btn in ("close", "hide", "maximize", "maximize-toggled"):
            for suffix in (state,) + (("prelight", "pressed") if state == "active" else ()):
                S = 8
                t = Image.new("RGBA", (30 * S, TH * S), (0, 0, 0, 0))
                d = ImageDraw.Draw(t)
                hot = suffix in ("prelight", "pressed")
                fill = MUTED if not hot else ("#ff6680" if btn == "close" else GREEN)
                if suffix == "pressed":
                    fill = "#e0506a" if btn == "close" else "#4de080"
                ink = ("#450a0a" if btn == "close" else INK) if hot else ("#c7cad1" if state == "active" else "#5a6169")
                d.rounded_rectangle([3 * S, 7 * S, 27 * S, 31 * S], 8 * S, fill=fill)
                cx, cy, k, w = 15 * S, 19 * S, 4.2 * S, int(1.7 * S)
                if btn == "close":
                    d.line([cx - k, cy - k, cx + k, cy + k], fill=ink, width=w)
                    d.line([cx - k, cy + k, cx + k, cy - k], fill=ink, width=w)
                elif btn == "hide":
                    d.line([cx - k, cy + 1, cx + k, cy + 1], fill=ink, width=w)
                elif btn == "maximize":
                    d.rounded_rectangle([cx - k, cy - k, cx + k, cy + k], 2 * S, outline=ink, width=w)
                else:
                    d.rounded_rectangle([cx - k, cy - k + 2 * S, cx + k - 2 * S, cy + k], 1.5 * S, outline=ink, width=w)
                    d.line([cx - k + 2.6 * S, cy - k, cx + k, cy - k, cx + k, cy + k - 2.6 * S], fill=ink, width=w)
                t.resize((30, TH), Image.LANCZOS).save(path(f"{X}/{btn}-{suffix}.png"))
frames()
text(f"{X}/themerc", """active_text_color=#ebebeb
inactive_text_color=#757c8a
button_layout=O|HMC
button_offset=6
button_spacing=2
full_width_title=true
title_alignment=left
title_horizontal_offset=10
title_vertical_offset_active=0
title_vertical_offset_inactive=0
title_shadow_active=false
title_shadow_inactive=false
maximized_offset=4
show_app_icon=true
shadow_delta_height=0
shadow_delta_width=0
shadow_delta_x=0
shadow_delta_y=-6
shadow_opacity=45
""")

# ---------- installer pictures
B = "etc/calamares/branding/pumpos"
def slide(n, title, sub, art):
    svg(f"{B}/slide{n}", f'<rect width="900" height="460" rx="22" fill="{CARD}" stroke="{LINE}" stroke-width="2"/>'
        f'{art}<g font-family="Geist"><text x="60" y="215" font-size="46" font-weight="700" fill="{TEXT}">{title[0]}</text>'
        f'<text x="60" y="270" font-size="46" font-weight="700" fill="{GREEN}">{title[1]}</text>'
        f'<text x="60" y="325" font-size="21" fill="{DIM}">{sub}</text></g>', 900, 460, 900)
slide(1, ("Your computer", "is bonding."), "PumpOS is being copied to your disk.", mark(560, 90, 280, "s", True))
bars = "".join(f'<rect x="{600 + i * 34}" y="{360 - h}" width="20" height="{h}" rx="5" fill="{RED if i in (2, 5) else GREEN}"/>' for i, h in enumerate((60, 95, 70, 130, 175, 140, 220, 270)))
slide(2, ("Runners on screen", "all day."), "Live coins sit under the top bar. No tab needed.", bars)
slide(3, ("Press Super.", "Paste a CA."), "DYOR in one second, before you ape.",
      f'<rect x="560" y="180" width="280" height="64" rx="16" fill="{MUTED}" stroke="{LINE}" stroke-width="2"/><circle cx="596" cy="210" r="10" fill="none" stroke="{DIM}" stroke-width="4"/><path d="M604 218l8 8" stroke="{DIM}" stroke-width="4" stroke-linecap="round"/><text x="628" y="219" font-family="Geist" font-size="20" fill="{DIM}">Search anything</text>')
svg(f"{B}/logo", LOGO, 256, 256, 256)

# ---------- start sound: three soft rising notes and a pop
def chime():
    sr, n = 44100, int(44100 * 1.5)
    buf = [0.0] * n
    for start, f, dur, vol in ((0, 523.25, .5, .20), (.11, 659.25, .5, .20), (.22, 783.99, .55, .20), (.36, 1046.5, 1.0, .24)):
        for i in range(int(dur * sr)):
            t = i / sr
            env = min(1, t / .006) * math.exp(-t * 5.2)
            j = int(start * sr) + i
            if j < n:
                buf[j] += vol * env * (math.sin(2 * math.pi * f * t) + .28 * math.sin(4 * math.pi * f * t) * math.exp(-t * 9))
    for i in range(int(.07 * sr)):
        t = i / sr
        buf[int(.36 * sr) + i] += .28 * math.exp(-t * 60) * math.sin(2 * math.pi * (900 - 7000 * t) * t)
    with wave.open(path("usr/share/sounds/pumpos/start.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(array.array("h", (int(max(-1, min(1, v)) * 32000) for v in buf)).tobytes())
chime()

with ThreadPoolExecutor() as ex:
    list(ex.map(render, jobs))

# ---------- the 3D pill on the main wallpaper. pill3d.py renders it: that takes a while and needs numpy, so the result is kept here
def hero():
    f = path("usr/share/backgrounds/pumpos/bonding.png")
    wall, cap = Image.open(f).convert("RGBA"), Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pill3d.png"))
    x, y = 1620 - cap.width // 2, 1040 - cap.height // 2
    dark = Image.new("RGBA", cap.size, "#000000")
    dark.putalpha(cap.getchannel("A").point(lambda a: int(a * .62)))
    shade = Image.new("RGBA", wall.size, (0, 0, 0, 0))
    shade.paste(dark, (x + 28, y + 92))
    wall.alpha_composite(shade.filter(ImageFilter.GaussianBlur(68)))
    wall.alpha_composite(cap, (x, y))
    wall.convert("RGB").save(f)
hero()
print(f"drew {len(jobs)} pictures plus splash, menu and frames")
