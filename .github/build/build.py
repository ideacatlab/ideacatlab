#!/usr/bin/env python3
"""Builds the profile README and every SVG it shows.

    pip install fonttools
    python3 .github/build/build.py

Each section is drawn four times: desktop and phone layouts, dark and light
themes. README.md switches between them with <picture> media queries, so the
page reflows on a phone even though GitHub allows no CSS.

Fonts (all OFL) are fetched once into .github/build/.fonts and subset into
each SVG. Brand logos live in .github/build/logos. All copy is in this file:
change it here, rebuild, commit. Never edit the generated SVGs by hand.
"""
import base64
import html
import io
import logging
import re
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

logging.getLogger("fontTools").setLevel(logging.ERROR)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE.parent / "assets"
LOGOS = HERE / "logos"
CACHE = HERE / ".fonts"
GF = "https://github.com/google/fonts/raw/main/ofl/"
FONT_SRC = {
    "serif": ("instrumentserif/InstrumentSerif-Regular.ttf", None),
    "serif-i": ("instrumentserif/InstrumentSerif-Italic.ttf", None),
    "mono": ("ibmplexmono/IBMPlexMono-Regular.ttf", None),
    "mono-m": ("ibmplexmono/IBMPlexMono-Medium.ttf", None),
    "sans": ("ibmplexsans/IBMPlexSans%5Bwdth,wght%5D.ttf", {"wght": 400, "wdth": 100}),
    "sans-m": ("ibmplexsans/IBMPlexSans%5Bwdth,wght%5D.ttf", {"wght": 500, "wdth": 100}),
    # brand wordmarks, set the way their own sites set them
    "grotesk-b": ("spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf", {"wght": 700}),
    "geist": ("geist/Geist%5Bwght%5D.ttf", {"wght": 400}),
    "geist-sb": ("geist/Geist%5Bwght%5D.ttf", {"wght": 600}),
}

W, MW = 880, 440  # desktop README column, phone layout

# ------------------------------------------------------------------ fonts

FONT_BYTES, METRICS = {}, {}


def load_fonts():
    CACHE.mkdir(exist_ok=True)
    for key, (path, axes) in FONT_SRC.items():
        local = CACHE / path.replace("/", "_").replace("%5B", "[").replace("%5D", "]")
        if not local.exists():
            print("fetching", path)
            urllib.request.urlretrieve(GF + path, local)
        font = TTFont(local)
        if axes:
            font = instancer.instantiateVariableFont(font, axes)
        buf = io.BytesIO()
        font.save(buf)
        FONT_BYTES[key] = buf.getvalue()
        METRICS[key] = (font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm)


def width(s, font, size, ls=0.0):
    cmap, hmtx, upm = METRICS[font]
    w = 0
    for ch in s:
        g = cmap.get(ord(ch))
        if g is None:
            sys.exit(f"missing glyph {ch!r} in {font}")
        w += hmtx[g][0]
    return w * size / upm + ls * max(len(s) - 1, 0)


def wrap(s, font, size, maxw):
    lines, cur = [], ""
    for word in s.split():
        test = (cur + " " + word).strip()
        if width(test, font, size) > maxw and cur:
            lines.append(cur)
            cur = word
        else:
            cur = test
    return lines + [cur]


def face(key, chars):
    font = TTFont(io.BytesIO(FONT_BYTES[key]))
    opts = subset.Options()
    opts.flavor = "woff"
    opts.hinting = False
    opts.layout_features = ["kern", "liga"]
    sub = subset.Subsetter(opts)
    sub.populate(text="".join(sorted(chars | {" "})))
    sub.subset(font)
    buf = io.BytesIO()
    font.flavor = "woff"
    font.save(buf)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:k-{key};src:url(data:font/woff;base64,{b64}) format('woff')}}"


# ------------------------------------------------------------------ themes

THEMES = {
    "dark": dict(
        name="dark", ink="#EDEAE3", muted="#A3A199", faint="#6B6A64", line="#FFFFFF1A",
        panel="#FFFFFF07", well="#FFFFFF0D", accent="#4CC3D6", on_accent="#061316",
        turbocat="#4CC3D6", eatdeck="#FF6A3D", closedlid="#FFB020", expert="#FF3D86",
        ali="#A68CF0", autorekrut="#2BBDF5", glovo="#FFCC1B", wolt="#00C2E8", bolt="#34D186",
    ),
    "light": dict(
        name="light", ink="#141414", muted="#55544F", faint="#9C9A94", line="#0000001A",
        panel="#00000005", well="#0000000A", accent="#167A8B", on_accent="#FFFFFF",
        turbocat="#167A8B", eatdeck="#E5481B", closedlid="#C27A00", expert="#D6024F",
        ali="#6A4BC2", autorekrut="#0088C2", glovo="#C99A00", wolt="#0090B0", bolt="#16934F",
    ),
}

BASE_CSS = """
@media (prefers-reduced-motion: reduce){*{animation:none!important}}
@keyframes ring{0%{r:3;opacity:.7}100%{r:14;opacity:0}}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes draw{from{stroke-dashoffset:var(--len)}to{stroke-dashoffset:0}}
@keyframes grow{from{transform:scaleX(0)}to{transform:none}}
.rise{animation:rise .9s cubic-bezier(.2,.7,.2,1) backwards}
.grow{transform-box:fill-box;transform-origin:left;animation:grow 1.4s cubic-bezier(.3,.7,.2,1) backwards}
"""


class SVG:
    def __init__(self, name, w, h, t, m):
        self.name, self.w, self.h, self.t, self.m = name, w, h, t, m
        self.used = defaultdict(set)
        self.parts, self.css, self.defs, self.under = [], [BASE_CSS], [], []

    def text(self, x, y, s, font, size, fill, anchor="start", ls=0, cls="", style=""):
        self.used[font] |= set(s)
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        l = f' letter-spacing="{ls}"' if ls else ""
        c = f' class="{cls}"' if cls else ""
        st = f' style="{style}"' if style else ""
        self.parts.append(
            f'<text xml:space="preserve" x="{x:.1f}" y="{y:.1f}" font-family="k-{font}" '
            f'font-size="{size}" fill="{fill}"{a}{l}{c}{st}>{html.escape(s)}</text>'
        )
        return width(s, font, size, ls)

    def runs(self, x, y, runs, anchor="start", cls="", style=""):
        """Several fonts on one line: runs = [(text, font, size, fill), ...]"""
        total = sum(width(s, f, z) for s, f, z, _ in runs)
        if anchor == "end":
            x -= total
        elif anchor == "middle":
            x -= total / 2
        for s, f, z, fill in runs:
            x += self.text(x, y, s, f, z, fill, cls=cls, style=style)
        return total

    def para(self, x, y, s, font, size, fill, maxw, lh, cls="", style=""):
        """Wrapped text; returns the baseline of the last line."""
        lines = wrap(s, font, size, maxw)
        for i, line in enumerate(lines):
            self.text(x, y + i * lh, line, font, size, fill, cls=cls, style=style)
        return y + (len(lines) - 1) * lh

    def raw(self, s):
        self.parts.append(s)

    def hline(self, x1, x2, y):
        self.raw(f'<line x1="{x1}" x2="{x2}" y1="{y}" y2="{y}" stroke="{self.t["line"]}"/>')

    def dot(self, x, y, color, r=3.5, live=False, delay=0):
        if live:
            self.raw(f'<circle cx="{x}" cy="{y}" r="3" fill="none" stroke="{color}" '
                     f'style="animation:ring 2.4s ease-out {delay}s infinite"/>')
        self.raw(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')

    def image(self, x, y, w, h, svg_src):
        b64 = base64.b64encode(svg_src.encode()).decode()
        self.raw(f'<image x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                 f'href="data:image/svg+xml;base64,{b64}"/>')

    def save(self):
        fonts = "".join(face(k, v) for k, v in self.used.items())
        doc = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h:.0f}" '
            f'viewBox="0 0 {self.w} {self.h:.0f}" fill="none">'
            f'<style>{fonts}{"".join(self.css)}</style>'
            f'<defs>{"".join(self.defs)}</defs>{"".join(self.under)}{"".join(self.parts)}</svg>'
        )
        path = OUT / f"{self.name}{'-m' if self.m else ''}-{self.t['name']}.svg"
        path.write_text(doc)
        return len(doc)


def panel(s, h, r=16):
    s.under.append(f'<rect x=".5" y=".5" width="{s.w - 1}" height="{h - 1:.0f}" rx="{r}" '
                   f'fill="{s.t["panel"]}" stroke="{s.t["line"]}"/>')


# ------------------------------------------------------------------ logos


def viewbox(src):
    return [float(v) for v in re.search(r'viewBox="([^"]+)"', src).group(1).split()]


def logo(s, key, x, y, h):
    """Draws a brand logo `h` units tall with its top-left at (x, y). Returns its width."""
    t = s.t
    if key == "turbocat":
        src = (LOGOS / f"turbocat-{t['name']}.svg").read_text()
    elif key == "expert":
        src = (LOGOS / f"expert-{t['name']}.svg").read_text()
    elif key == "ali":
        src = (LOGOS / "ali.svg").read_text().replace('fill="black"', f'fill="{t["ink"]}"')
    elif key == "autorekrut":
        src = (LOGOS / "autorekrut.svg").read_text()
        if t["name"] == "dark":  # only the "auto" lettering; the pin keeps its navy
            src = "".join(part.replace("#194e7c", t["ink"]) if 'id="path1"' in part else part
                          for part in re.split(r"(<path[^>]*>)", src))
    elif key == "eatdeck":
        mark = (LOGOS / "eatdeck-mark.svg").read_text().replace('viewBox="0 0 64 64"', 'viewBox="7 10 50 50"')
        s.image(x - h * .08, y - h * .08, h * 1.16, h * 1.16, mark)
        size = h * .74
        return h * 1.16 + s.runs(x + h * 1.16, y + h * .76, [("eat", "grotesk-b", size, t["ink"]),
                                                              ("deck", "grotesk-b", size, t["eatdeck"])])
    elif key == "closedlid":
        k, ink = h / 32, t["ink"]
        s.raw(f'<g transform="translate({x} {y}) scale({k:.4f})">'
              f'<rect x="5" y="7" width="22" height="13" rx="2.5" stroke="{ink}" stroke-width="2.25"/>'
              f'<rect x="8.5" y="16.25" width="15" height="1.75" rx=".875" fill="#FFB020"/>'
              f'<rect x="2.5" y="23" width="27" height="2.75" rx="1.375" fill="{ink}" opacity=".5"/></g>')
        size = h * .68
        return h * 1.22 + s.runs(x + h * 1.22, y + h * .7, [("closed", "geist", size, ink),
                                                             ("lid", "geist-sb", size, ink)])
    _, _, vw, vh = viewbox(src)
    w = h * vw / vh
    s.image(x, y, w, h, src)
    return w


# ------------------------------------------------------------------ pieces


def hero(t, m):
    w = MW if m else W
    s = SVG("hero", w, 0, t, m)
    s.text(0, 22, "RĂZVAN GHEORGHE", "mono-m", 11, t["ink"], ls=2.2)
    s.text(w, 22, "BUC / CPH" if m else "BUCHAREST  /  COPENHAGEN", "mono", 11, t["muted"],
           anchor="end", ls=2.2)
    s.hline(0, w, 38)
    s.dot(5, 70, t["accent"], live=True)
    s.text(18, 74, "Founder, TurboCat. Taking on new projects.", "mono", 12, t["muted"])

    if m:
        lines, size, y0, lh = ["Software that", "shows up on", "the "], 56, 146, 58
    else:
        lines, size, y0, lh = ["Software that shows up", "on the "], 66, 158, 68
    for i, line in enumerate(lines):
        x = s.text(0, y0 + i * lh, line, "serif", size, t["ink"], cls="rise",
                   style=f"animation-delay:{i * .1:.1f}s")
    s.text(x, y0 + (len(lines) - 1) * lh, "P&L.", "serif-i", size, t["accent"], cls="rise",
           style=f"animation-delay:{(len(lines) - 1) * .1:.1f}s")
    sub_y = y0 + (len(lines) - 1) * lh + 46
    last = s.para(0, sub_y, "I build the code, the servers and the AI that run underneath companies "
                  "growing faster than their tools can keep up.", "sans", 15, t["muted"],
                  w if m else 520, 23, cls="rise", style="animation-delay:.3s")

    # growth chart: right column on desktop, a strip under the copy on a phone
    if m:
        x0, x1, yt, yb = 0, w, last + 34, last + 130
    else:
        x0, x1, yt, yb = 640, W, 96, 300
    span = x1 - x0
    for i, yr in enumerate(["2023", "2024", "2025", "2026"]):
        gx = x0 + i * span / 3.6
        s.raw(f'<line x1="{gx:.1f}" x2="{gx:.1f}" y1="{yt}" y2="{yb}" stroke="{t["line"]}" stroke-dasharray="2 4"/>')
        s.text(gx + 4, yb + 18, yr, "mono", 10, t["faint"], ls=1)
    s.hline(x0, x1, yb)
    shape = [(0, .06), (.12, .08), (.25, .11), (.35, .15), (.45, .19), (.55, .27),
             (.65, .34), (.73, .47), (.82, .59), (.88, .75), (.945, .88)]
    pts = [(x0 + a * span, yb - b * (yb - yt)) for a, b in shape]
    d = "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    tip = pts[-1]
    s.defs.append(f'<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">'
                  f'<stop offset="0" stop-color="{t["accent"]}" stop-opacity=".22"/>'
                  f'<stop offset="1" stop-color="{t["accent"]}" stop-opacity="0"/></linearGradient>')
    s.raw(f'<path d="{d} L{tip[0]:.1f},{yb} L{x0},{yb} Z" fill="url(#fade)" class="rise" '
          f'style="animation-delay:1.4s;animation-duration:1.2s"/>')
    L = 900
    s.raw(f'<path d="{d}" stroke="{t["accent"]}" stroke-width="2" stroke-linejoin="round" '
          f'stroke-dasharray="{L}" style="--len:{L};animation:draw 2.4s cubic-bezier(.6,0,.2,1) .3s backwards"/>')
    s.raw('<g class="rise" style="animation-delay:2.4s">')
    s.dot(tip[0], tip[1], t["accent"], r=4, live=True)
    s.raw("</g>")
    s.text(tip[0] - 10, tip[1] - 6, "NOW", "mono-m", 10, t["accent"], anchor="end", ls=1.5,
           cls="rise", style="animation-delay:2.4s")
    s.h = yb + 30
    return s


TICKER = [
    "50+ PRODUCTS SHIPPED",
    "€33.1M CLIENT SALES · EXPERT MARKETING",
    "500+ DRIVERS PLACED · AUTOREKRUT",
    "BRIEF TO PRODUCTION IN 6 WEEKS",
    "AI AGENTS ON REAL IPHONES · ALI REMOTE",
    "A CODING-AGENT BOX IN ~60S · CLOSEDLID",
    "3 DELIVERY APPS, 1 SCREEN · EATDECK",
    "TESTED IN 58 INDUSTRIES",
]


def ticker(t, m):
    w = MW if m else W
    s = SVG("ticker", w, 44, t, m)
    s.hline(0, w, 0.5)
    s.hline(0, w, 43.5)
    gap, size, ls = 46, 11, 1.6
    seq, x = [], 0
    for item in TICKER:
        seq.append((x, item))
        x += width(item, "mono-m", size, ls) + gap
    L = x
    s.css.append(f"@keyframes tick{{to{{transform:translateX(-{L:.1f}px)}}}}"
                 f".tk{{animation:tick {L / 38:.1f}s linear infinite}}")
    s.defs.append('<linearGradient id="edge"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".07" stop-color="#fff"/><stop offset=".93" stop-color="#fff"/>'
                  '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                  f'<mask id="m"><rect width="{w}" height="44" fill="url(#edge)"/></mask>')
    s.raw('<g mask="url(#m)"><g class="tk">')
    for rep in range(2):
        for ox, item in seq:
            xx = ox + rep * L + 20
            s.text(xx, 26.5, item, "mono-m", size, t["ink"], ls=ls)
            s.raw(f'<rect x="{xx - gap / 2 - 3:.1f}" y="19" width="6" height="6" '
                  f'transform="rotate(45 {xx - gap / 2:.1f} 22)" fill="{t["accent"]}"/>')
    s.raw("</g></g>")
    return s


def header(n, title, note, t, m):
    w = MW if m else W
    s = SVG(f"h{n}", w, 56, t, m)
    x = s.text(0, 36, n, "mono-m", 11, t["accent"], ls=2)
    x += 14
    x += s.text(x, 36, title, "mono-m", 11, t["ink"], ls=2)
    nw = width(note, "mono", 11, 2)
    if x + nw + 60 < w:
        s.hline(x + 16, w - nw - 16, 32)
        s.text(w, 36, note, "mono", 11, t["faint"], anchor="end", ls=2)
    else:
        s.hline(x + 16, w, 32)
    return s


# --- the three companies we own: one card layout, a different instrument in each


def venture(t, m, key, kind, url, lh, headline, body, foot, instrument, ih):
    w = MW if m else W
    s = SVG(key, w, 0, t, m)
    pad = 22 if m else 30
    s.raw(f'<rect x="{pad}" y="{pad + 2}" width="8" height="8" rx="1.5" fill="{t[key]}"/>')
    s.text(pad + 16, pad + 10, kind, "mono-m", 10.5, t["muted"], ls=1.6)
    if not m:
        s.text(w - pad, pad + 10, url + " ↗", "mono", 11, t["muted"], anchor="end", ls=.6)
    logo(s, key, pad, pad + 36, lh)
    colw = w - 2 * pad if m else 430
    y = pad + 36 + lh + 34
    y = s.para(pad, y, headline, "sans-m", 18, t["ink"], colw, 25)
    y = s.para(pad, y + 26, body, "sans", 14, t["muted"], colw, 22)
    if m:
        iy = y + 30
        instrument(s, pad, iy, w - 2 * pad)
        y = iy + ih
    else:
        instrument(s, 510, pad + 46, W - 510 - pad)
        y = max(y, pad + 46 + ih)
    s.hline(pad, w - pad, y + 26)
    s.runs(pad, y + 50, foot)
    if m:
        s.text(w - pad, y + 50, url + " ↗", "mono", 11, t["muted"], anchor="end")
    s.h = y + 50 + pad - 4
    panel(s, s.h)
    return s


def turbocat_instrument(s, x, y, w):
    t = s.t
    for i, (num, label) in enumerate([("50+", "SHIPPED"), ("6 wk", "BRIEF TO LIVE"), ("24h", "REPLY TIME")]):
        cx = x + i * w / 3
        s.text(cx, y + 40, num, "serif", 44, t["ink"])
        s.text(cx, y + 62, label, "mono", 10, t["muted"], ls=1.2)
    by, lw = y + 104, 44
    seg = (w - lw - 5 * 5) / 6
    cycle = 7.2
    for i in range(6):
        sx = x + i * (seg + 5)
        start = 6 + i * 11
        s.css.append(f"@keyframes wk{i}{{0%,{start}%{{opacity:0}}{start + 5}%,88%{{opacity:1}}100%{{opacity:0}}}}")
        s.raw(f'<rect x="{sx:.1f}" y="{by}" width="{seg:.1f}" height="6" rx="3" fill="{t["line"]}"/>')
        s.raw(f'<rect x="{sx:.1f}" y="{by}" width="{seg:.1f}" height="6" rx="3" fill="{t["turbocat"]}" '
              f'style="animation:wk{i} {cycle}s ease-in-out infinite"/>')
        s.text(sx, by + 24, f"W{i + 1}", "mono", 10, t["faint"], ls=1)
    s.css.append("@keyframes golive{0%,72%{opacity:.2}76%,88%{opacity:1}100%{opacity:.2}}")
    s.text(x + w, by + 8, "LIVE", "mono-m", 11, t["turbocat"], anchor="end", ls=2,
           style=f"animation:golive {cycle}s infinite")


def eatdeck_instrument(s, x, y, w):
    t = s.t
    s.raw(f'<rect x="{x}" y="{y}" width="{w}" height="134" rx="10" fill="{t["well"]}"/>')
    rows = [("GLOVO", t["glovo"], 58), ("WOLT", t["wolt"], 47), ("BOLT FOOD", t["bolt"], 37)]
    bx, bw = x + 112, w - 112 - 50
    for i, (name, c, n) in enumerate(rows):
        ry = y + 30 + i * 26
        s.dot(x + 20, ry - 4, c, r=3.5, live=True, delay=i * .8)
        s.text(x + 34, ry, name, "mono-m", 10.5, t["muted"], ls=1.2)
        s.raw(f'<rect x="{bx}" y="{ry - 8}" width="{bw}" height="6" rx="3" fill="{t["line"]}"/>')
        s.raw(f'<rect x="{bx}" y="{ry - 8}" width="{bw * n / 60:.1f}" height="6" rx="3" fill="{c}" '
              f'class="grow" style="animation-delay:{.2 + i * .15:.2f}s"/>')
        s.text(x + w - 16, ry, str(n), "mono", 11, t["ink"], anchor="end")
    s.raw(f'<line x1="{x + 16}" x2="{x + w - 16}" y1="{y + 98}" y2="{y + 98}" stroke="{t["line"]}"/>')
    s.text(x + 20, y + 120, "ONE SCREEN, TODAY", "mono-m", 10.5, t["eatdeck"], ls=1.2)
    s.text(x + w - 16, y + 122, "142", "serif", 26, t["ink"], anchor="end")


def closedlid_instrument(s, x, y, w):
    t = s.t
    s.raw(f'<rect x="{x}" y="{y}" width="{w}" height="134" rx="10" fill="{t["well"]}"/>')
    for i in range(3):
        s.raw(f'<circle cx="{x + 16 + i * 12}" cy="{y + 15}" r="3.5" fill="{t["line"]}"/>')
    s.text(x + w - 14, y + 19, "box-04 · DE", "mono", 10, t["faint"], anchor="end")
    s.raw(f'<line x1="{x}" x2="{x + w}" y1="{y + 30}" y2="{y + 30}" stroke="{t["line"]}"/>')
    jobs = [("claude", "feat/checkout"), ("codex", "fix/webhooks"), ("gemini", "docs/api")]
    for i, (agent, branch) in enumerate(jobs):
        ry = y + 54 + i * 21
        s.text(x + 14, ry, agent, "mono-m", 11, t["ink"])
        s.text(x + 82, ry, branch, "mono", 11, t["muted"])
        s.dot(x + w - 70, ry - 4, t["closedlid"], r=3, live=True, delay=i * .7)
        s.text(x + w - 14, ry, "running", "mono", 10.5, t["muted"], anchor="end")
    s.css.append("@keyframes lid{0%,100%{opacity:1}50%{opacity:.45}}")
    s.text(x + 14, y + 122, "laptop: lid closed. agents: still going.", "mono", 10.5,
           t["closedlid"], style="animation:lid 3s ease-in-out infinite")


VENTURES = [
    ("turbocat", "SOFTWARE STUDIO  /  HQ", "turbocat.ro", 34,
     "From brief to production in six weeks.",
     "Web apps, custom software, automation and the infrastructure under all of it. "
     "For marketing agencies, we're the tech team they never had to hire.",
     [("Laravel", "mono-m", 11, "ink"), (" shop, ", "mono", 11, "muted"),
      ("own servers", "mono-m", 11, "ink"), (", answers in a day", "mono", 11, "muted")],
     turbocat_instrument, 130),
    ("eatdeck", "RESTAURANT OPS  /  OURS", "eatdeck.com", 30,
     "Three delivery apps. One screen.",
     "Glovo, Wolt and Bolt Food orders, menus and numbers in one dashboard. "
     "No more juggling three tablets at 8pm on a Friday.",
     [("50+", "mono-m", 11, "ink"), (" restaurants on the waitlist", "mono", 11, "muted")],
     eatdeck_instrument, 134),
    ("closedlid", "AGENT INFRASTRUCTURE  /  OURS", "closedlid.com", 30,
     "Close the lid. The agents keep going.",
     "Claude Code, Codex and Gemini on a real machine in Germany. Root from the first second. "
     "Paid by the hour, free while it's off.",
     [("~60s", "mono-m", 11, "ink"), (" from click to a running box", "mono", 11, "muted")],
     closedlid_instrument, 134),
]


def ventures(t, m):
    out = []
    for key, kind, url, lh, head, body, foot, inst, ih in VENTURES:
        foot = [(a, b, c, t[d]) for a, b, c, d in foot]
        out.append(venture(t, m, key, kind, url, lh, head, body, foot, inst, ih))
    return out


def ai(t, m):
    w = MW if m else W
    s = SVG("ai", w, 0, t, m)
    size = 42 if m else 52
    s.text(0, 58, "AI that does the work,", "serif", size, t["ink"])
    s.text(0, 58 + size * 1.08, "not the demo.", "serif-i", size, t["accent"])
    y = s.para(0, 58 + size * 1.08 + 40, "We run agents in production: writing code, driving phones, "
               "posting content and reporting back. Every run is logged and measured against a number.",
               "sans", 15, t["muted"], w if m else 450, 23)
    g = 7
    if m:
        cols, rows = 16, 3
        pw = min((w - (cols - 1) * g) / cols, 20)
        ph = pw * 1.8
        gx, gy = 0, y + 34
    else:
        cols, rows, pw, ph = 15, 4, 14, 26
        gx, gy = W - cols * (pw + g) + g, 28
    s.css.append("@keyframes post{0%,100%{fill-opacity:.12}8%{fill-opacity:1}30%{fill-opacity:.35}}")
    for r in range(rows):
        for c in range(cols):
            x, yy = gx + c * (pw + g), gy + r * (ph + g)
            delay = (c * .11 + r * .23) % 3.6
            s.raw(f'<rect x="{x:.1f}" y="{yy:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="3.5" '
                  f'stroke="{t["line"]}" fill="{t["accent"]}" fill-opacity=".12" '
                  f'style="animation:post 3.6s {delay:.2f}s infinite"/>')
    gb = gy + rows * (ph + g) + 12
    s.text(gx + cols * (pw + g) - g, gb, "EVERY CELL IS A REAL IPHONE", "mono", 10, t["faint"],
           anchor="end", ls=1.4)
    top = max(y, gb) + 34
    s.hline(0, w, top)
    cols3 = [
        ("AGENTS THAT SHIP", "Claude Code and Codex working in parallel on our own boxes. "
                             "We review, test and deploy what they write."),
        ("PHONES THAT POST", "Fleets of real iPhones driven by automations and MCP. "
                             "Social media at a scale no team of people can match."),
        ("NUMBERS THAT MOVE", "Reach, leads, revenue. If an automation doesn't move one "
                              "of them, we switch it off."),
    ]
    if m:
        y = top + 34
        for h, body in cols3:
            s.text(0, y, h, "mono-m", 10.5, t["accent"], ls=1.6)
            y = s.para(0, y + 26, body, "sans", 14, t["muted"], w, 21) + 38
        s.h = y - 18
    else:
        for i, (h, body) in enumerate(cols3):
            x = i * 302
            s.text(x, top + 34, h, "mono-m", 10.5, t["accent"], ls=1.6)
            s.para(x, top + 60, body, "sans", 14, t["muted"], 268, 21)
        s.h = top + 60 + 21 * 2 + 14
    return s


ROWS = [
    ("expert", 40, "PARTNER AGENCY", "expertmarketing.ro",
     "Romania's sales-first agency. Their CRM, audit engine and funnels run on code we write.",
     "€33.1M", "CLIENT SALES GENERATED"),
    ("ali", 30, "PLATFORM WE BUILD", "aliremote.com",
     "Racks of real iPhones, controlled from a browser. API, MCP and automations on top.",
     "0", "EMULATORS INVOLVED"),
    ("autorekrut", 40, "RECRUITING PLATFORM", "autorekrut.de",
     "Truck drivers from across Europe matched with German fleets. Eight languages, one pipeline.",
     "500+", "DRIVERS PLACED"),
]


def row(i, t, m):
    key, lh, kind, url, desc, metric, mlabel = ROWS[i]
    w = MW if m else W
    s = SVG(f"row-{key}", w, 0, t, m)
    s.hline(0, w, 0.5)
    box = 42  # every logo sits on the same optical line, whatever its shape
    logo(s, key, 0, 26 + (box - lh) / 2, lh)
    if m:
        s.text(w, 60, metric, "serif", 38, t[key], anchor="end")
        y = s.para(0, 108, desc, "sans", 14, t["muted"], w, 21)
        s.runs(0, y + 30, [(kind + "  ", "mono-m", 10.5, t["muted"]), (url + " ↗", "mono", 10.5, t["faint"])])
        s.h = y + 54
        s.text(w, 82, mlabel, "mono", 10, t["muted"], anchor="end", ls=1)
    else:
        s.runs(0, 96, [(kind + "  ", "mono-m", 10.5, t["muted"]), (url + " ↗", "mono", 10.5, t["faint"])])
        s.para(310, 52, desc, "sans", 14, t["muted"], 330, 21)
        s.text(W, 62, metric, "serif", 44, t[key], anchor="end")
        s.text(W, 86, mlabel, "mono", 10, t["muted"], anchor="end", ls=1.2)
        s.h = 122
    if i == len(ROWS) - 1:
        s.hline(0, w, s.h - .5)
    return s


def stack(t, m):
    w = MW if m else W
    s = SVG("stack", w, 0, t, m)
    s.text(0, 24, "STACK", "mono-m", 10.5, t["accent"], ls=1.8)
    lines = [
        ("Laravel", " · Livewire · Alpine · Tailwind"),
        ("Vue", " · React · Node · Python"),
        ("Postgres", " · MySQL · Redis"),
        ("Docker", " · Forge · Hetzner · Cloudflare"),
        ("Claude Code", " · Codex · MCP · iOS automation"),
    ]
    for i, (a, b) in enumerate(lines):
        s.runs(0, 62 + i * 34, [(a, "mono-m", 13, t["ink"]), (b, "mono", 13, t["muted"])])
    if m:
        x, y0 = 0, 62 + 5 * 34 + 20
        s.hline(0, w, y0 - 14)
    else:
        x, y0 = 480, 0
        s.raw(f'<line x1="{x - 36}" x2="{x - 36}" y1="8" y2="228" stroke="{t["line"]}"/>')
    s.text(x, y0 + 24, "HOUSE RULES", "mono-m", 10.5, t["accent"], ls=1.8)
    rules = [
        ("Ship in weeks. ", "Quarters are for reports."),
        ("Automate it ", "the second time you do it."),
        ("If it doesn't move a number, ", "it waits."),
        ("Own the servers. ", "Sleep at night."),
    ]
    rs = 21 if m else 23
    for i, (a, b) in enumerate(rules):
        yy = y0 + 66 + i * 46
        s.text(x, yy - 2, f"0{i + 1}", "mono", 10, t["faint"], ls=1)
        s.runs(x + 30, yy, [(a, "serif", rs, t["ink"]), (b, "serif-i", rs, t["muted"])])
    s.h = y0 + 66 + 3 * 46 + 24
    return s


def outro(t, m):
    w = MW if m else W
    s = SVG("outro", w, 0, t, m)
    s.hline(0, w, 0.5)
    if m:
        s.text(0, 66, "Got a number that", "serif", 40, t["ink"])
        s.text(0, 110, "needs to move?", "serif", 40, t["ink"])
        y = s.para(0, 146, "Tell me which one. I'll tell you how I'd move it, usually within a day.",
                   "sans", 15, t["muted"], w, 22)
    else:
        s.text(0, 78, "Got a number that needs to move?", "serif", 48, t["ink"])
        y = s.para(0, 114, "Tell me which one. I'll tell you how I'd move it, usually within a day.",
                   "sans", 15, t["muted"], w, 22)
    s.h = y + 16
    return s


def button(key, label, primary, t):
    pad, size = 22, 13
    w = round(width(label, "mono-m", size, 0.8) + pad * 2)
    s = SVG(f"btn-{key}", w, 48, t, False)
    if primary:
        s.raw(f'<rect x="0" y="0" width="{w}" height="48" rx="24" fill="{t["accent"]}"/>')
        s.text(w / 2, 29.5, label, "mono-m", size, t["on_accent"], anchor="middle", ls=.8)
    else:
        s.raw(f'<rect x=".5" y=".5" width="{w - 1}" height="47" rx="23.5" stroke="{t["line"]}" '
              f'fill="{t["panel"]}"/>')
        s.text(w / 2, 29.5, label, "mono-m", size, t["ink"], anchor="middle", ls=.8)
    return s


BUTTONS = [
    ("call", "Book a call ↗", True, "https://turbocat.ro"),
    ("mail", "razvan@turbocat.ro", False, "mailto:razvan@turbocat.ro"),
    ("in", "LinkedIn ↗", False, "https://www.linkedin.com/in/razvanrun"),
    ("x", "X ↗", False, "https://x.com/razvanrun"),
]

# ------------------------------------------------------------------ README

A = ".github/assets/"
PHONE = "(max-width: 600px)"


def pic(name, alt, href=None, responsive=True):
    srcs = ""
    if responsive:
        srcs += (f'<source media="{PHONE} and (prefers-color-scheme: dark)" srcset="{A}{name}-m-dark.svg">'
                 f'<source media="{PHONE}" srcset="{A}{name}-m-light.svg">')
    srcs += f'<source media="(prefers-color-scheme: dark)" srcset="{A}{name}-dark.svg">'
    width_attr = ' width="100%"' if responsive else ""
    p = f'<picture>{srcs}<img alt="{html.escape(alt)}" src="{A}{name}-light.svg"{width_attr}></picture>'
    return f'<a href="{href}">{p}</a>' if href else p


def readme():
    blocks = [
        pic("hero", "Răzvan Gheorghe, founder of TurboCat. Software that shows up on the P&L. I build "
            "the code, the servers and the AI that run underneath companies growing faster than "
            "their tools can keep up.", "https://turbocat.ro"),
        pic("ticker", ". ".join(x.capitalize() for x in TICKER) + "."),
        pic("h01", "01. What we own"),
        pic("turbocat", "TurboCat, our software studio. From brief to production in six weeks.",
            "https://turbocat.ro"),
        pic("eatdeck", "EatDeck. Glovo, Wolt and Bolt Food on one screen.", "https://eatdeck.com"),
        pic("closedlid", "ClosedLid. Close the lid, the agents keep going.", "https://closedlid.com"),
        pic("h02", "02. AI, at scale"),
        pic("ai", "AI that does the work, not the demo. Agents that ship code, phones that post, "
            "numbers that move."),
        pic("h03", "03. Who we build with"),
        "<br>\n".join(pic(f"row-{k}", alt, url) for k, alt, url in [
            ("expert", "Expert Marketing. €33.1M in client sales.", "https://expertmarketing.ro"),
            ("ali", "ALI Remote. Real iPhones, controlled from a browser.", "https://aliremote.com"),
            ("autorekrut", "Autorekrut. 500+ truck drivers placed.", "https://autorekrut.de")]),
        pic("h04", "04. How we work"),
        pic("stack", "Stack: Laravel, Livewire, Vue, React, Postgres, Redis, Docker, Forge, Hetzner, "
            "Cloudflare, Claude Code, Codex, MCP. House rules: ship in weeks, automate it the second "
            "time, if it doesn't move a number it waits, own the servers."),
        pic("outro", "Got a number that needs to move?"),
        "&nbsp;\n".join(pic(f"btn-{k}", label.replace(" ↗", ""), url, responsive=False)
                        for k, label, _, url in BUTTONS),
    ]
    head = "<!-- Generated by .github/build/build.py. Edit the copy there and rebuild. -->"
    body = "\n\n".join(f"<p>\n{b}\n</p>" for b in blocks)
    (REPO / "README.md").write_text(head + "\n\n" + body + "\n")


def build():
    load_fonts()
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*.svg"):
        f.unlink()
    total = n = 0
    for t in THEMES.values():
        for m in (False, True):
            pieces = [hero(t, m), ticker(t, m),
                      header("01", "WHAT WE OWN", "3 COMPANIES", t, m), *ventures(t, m),
                      header("02", "AI, AT SCALE", "IN PRODUCTION", t, m), ai(t, m),
                      header("03", "WHO WE BUILD WITH", "PARTNERS & PLATFORMS", t, m),
                      *[row(i, t, m) for i in range(len(ROWS))],
                      header("04", "HOW WE WORK", "SINCE DAY ONE", t, m), stack(t, m),
                      outro(t, m)]
            if not m:
                pieces += [button(k, label, primary, t) for k, label, primary, _ in BUTTONS]
            for p in pieces:
                total += p.save()
                n += 1
    readme()
    print(f"wrote {n} SVGs ({total / 1024:.0f} KB) and README.md")


if __name__ == "__main__":
    build()
