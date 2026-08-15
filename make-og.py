#!/usr/bin/env python3
"""Render og.png — the 1200x630 card every share of longtd.me shows.

    py make-og.py

Run when the hero copy or the palette changes. Not part of build.py: it needs Pillow and a
network fetch, and build.py has no dependencies on purpose.

Colours are read out of styles.css rather than typed here, so the card cannot drift from the
site. If a token is renamed this fails loudly instead of shipping a stale colour.

Fonts come from Google's `&text=` endpoint, which returns a subset holding exactly the
glyphs asked for — the committed fonts/ files are split by unicode-range, so `Trịnh` would
need two of them merged. The subset is a variable font; it gets instanced to a fixed weight
because Pillow renders the default instance otherwise, which would put 400 where 600 belongs.
"""

import io
import re
import sys
import urllib.request
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
OUT = ROOT / "og.png"
W, H = 1200, 630
PAD = 84

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

BRAND = "longtd.me"
FOCUS = "Backend · Payments · AI · Blockchain · Infrastructure"

# one card per language — Vietnamese is the default page, so an English-only card would
# mean the default share preview contradicts the page it points at
CARDS = {
    "og.png": {
        "head": ["I build reliable", "backend systems."],
        "name": "Trịnh Duy Long — Backend Engineer",
    },
    "og-vi.png": {
        "head": ["Tôi xây hệ thống", "backend đáng tin cậy."],
        "name": "Trịnh Duy Long — Kỹ sư Backend",
    },
}


def token(name: str) -> str:
    """Read a hex colour token out of styles.css."""
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    m = re.search(rf"^\s*--{name}:\s*(#[0-9a-fA-F]{{3,8}});", css, re.M)
    if not m:
        sys.exit(f"  ✗ --{name} not found in styles.css — was the token renamed?")
    return m.group(1)


def hex_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def load_font(family: str, text: str, weight: int, size: int) -> ImageFont.FreeTypeFont:
    """Fetch a subset covering `text`, pin it to one weight, hand it to Pillow."""
    q = urllib.parse.quote(family)
    url = (f"https://fonts.googleapis.com/css2?family={q}:wght@{weight}"
           f"&text={urllib.parse.quote(text)}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        css = r.read().decode()
    m = re.search(r"url\((https://[^)]+)\)", css)
    if not m:
        sys.exit(f"  ✗ no font url for {family} — did css2 change shape?")
    with urllib.request.urlopen(urllib.request.Request(m.group(1), headers={"User-Agent": UA})) as r:
        raw = r.read()

    font = TTFont(io.BytesIO(raw))
    if "fvar" in font:
        font = instancer.instantiateVariableFont(font, {"wght": weight})
    buf = io.BytesIO()
    font.flavor = None          # woff2 in, plain ttf out — Pillow cannot read woff2
    font.save(buf)
    buf.seek(0)
    return ImageFont.truetype(buf, size)


def wash(img: Image.Image, rgb: tuple):
    """One soft radial off the top edge, matching the hero's ::before.

    Built at 1/10 scale and upsampled — a per-pixel loop over 756k pixels in Python takes
    seconds, and a bicubic upscale of a smooth gradient is indistinguishable from one."""
    sw, sh = W // 10, H // 10
    small = Image.new("L", (sw, sh), 0)
    px = small.load()
    cx, cy, rx, ry = sw / 2, 0.0, sw * 0.62, sh * 1.05
    for y in range(sh):
        for x in range(sw):
            d = (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) ** 0.5
            px[x, y] = max(0, int(255 * (1 - d) ** 2)) if d < 1 else 0
    mask = small.resize((W, H), Image.BICUBIC).point(lambda v: int(v * 0.13))
    img.paste(Image.new("RGB", (W, H), rgb), (0, 0), mask)


def fit_head(lines, start=92, floor=64):
    """Largest size at which the longest line still clears the margins.

    The Vietnamese headline runs longer than the English one at the same point size, so a
    hard-coded 92px would push it off the canvas. Measure, then step down."""
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for size in range(start, floor - 1, -2):
        font = load_font("Geist", "".join(lines), 600, size)
        if max(probe.textlength(l, font=font) for l in lines) <= W - PAD * 2:
            return font, size
    raise SystemExit("  ✗ headline will not fit even at the floor size")


def render_card(name: str, card: dict):
    bg = hex_rgb(token("bg"))
    accent = hex_rgb(token("accent"))
    text = hex_rgb(token("text"))
    muted = hex_rgb(token("text-muted"))

    img = Image.new("RGB", (W, H), bg)
    wash(img, accent)
    d = ImageDraw.Draw(img)

    f_brand = load_font("Geist Mono", BRAND, 500, 30)
    f_head, head_px = fit_head(card["head"])
    f_name = load_font("Geist", card["name"], 400, 34)
    f_focus = load_font("Geist Mono", FOCUS, 400, 25)

    # brand, with the accent dot the site's header wears
    dot_r, by = 8, PAD + 12
    d.ellipse((PAD, by - dot_r, PAD + dot_r * 2, by + dot_r), fill=accent)
    d.text((PAD + dot_r * 2 + 16, by), BRAND, font=f_brand, fill=text, anchor="lm")

    # headline — the hero statement, same two-line break
    lead = round(head_px * 1.15)
    y = 236
    for line in card["head"]:
        d.text((PAD, y), line, font=f_head, fill=text, anchor="ls")
        y += lead

    d.text((PAD, y + 26), card["name"], font=f_name, fill=muted, anchor="ls")
    d.text((PAD, H - PAD), FOCUS, font=f_focus, fill=muted, anchor="ls")

    out = ROOT / name
    img.save(out, "PNG", optimize=True)
    kb = out.stat().st_size / 1024
    print(f"  {name:<12} {W}x{H}  {head_px}px head  {kb:.1f} kB")
    if kb > 300:
        print("  ! over 300 kB — some scrapers refuse large cards")


def main():
    print()
    for name, card in CARDS.items():
        render_card(name, card)
    print()


if __name__ == "__main__":
    import urllib.parse
    main()
