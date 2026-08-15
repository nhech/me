#!/usr/bin/env python3
"""Pull Geist + Geist Mono out of Google Fonts and into fonts/, then print the @font-face
block to paste into styles.css.

    py fetch-fonts.py

Run once, or again when you want to refresh the files. It is not part of build.py — the
fonts are committed, and a build that reached out to the network would not be reproducible.

Two things this does that hand-copying the Google CSS does not:

**Drops cyrillic.** Google serves five subsets. The site has no Cyrillic text on any page,
so cyrillic and cyrillic-ext are 40% of the files for 0% of the glyphs. vietnamese stays —
`Trịnh Duy Long` and `Bảo Châu` are on the page and break without it.

**Collapses the weight blocks.** Google emits a separate @font-face for 400, 500 and 600,
all three pointing at the same URL, because Geist is a variable font. Declared as three
static faces the browser cannot interpolate; declared once with a `font-weight: 400 600`
range it can. This asserts the fvar table is really there rather than assuming it.
"""

import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
FONTS = ROOT / "fonts"

CSS_URL = ("https://fonts.googleapis.com/css2"
           "?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap")
# without a modern UA Google returns ttf instead of woff2
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

KEEP = {"latin", "latin-ext", "vietnamese"}
SLUG = {"Geist": "geist", "Geist Mono": "geist-mono"}

BLOCK = re.compile(
    r"/\*\s*(?P<subset>[a-z-]+)\s*\*/\s*@font-face\s*\{(?P<body>[^}]*)\}", re.S)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def field(body: str, name: str):
    m = re.search(rf"{name}:\s*([^;]+);", body)
    return m.group(1).strip().strip("'\"") if m else None


def main():
    css = fetch(CSS_URL).decode()
    faces = {}   # (family, subset) -> {url, unicode_range}

    for m in BLOCK.finditer(css):
        subset = m.group("subset")
        if subset not in KEEP:
            continue
        body = m.group("body")
        family = field(body, "font-family")
        url = re.search(r"url\(([^)]+)\)", body).group(1)
        rng = field(body, "unicode-range")
        key = (family, subset)
        if key in faces and faces[key]["url"] != url:
            sys.exit(f"  ✗ {family}/{subset}: weights disagree on the file — not a variable font")
        faces[key] = {"url": url, "range": rng}

    if not faces:
        sys.exit("  ✗ parsed no font-face blocks — did the css2 response change shape?")

    FONTS.mkdir(exist_ok=True)
    out, total = [], 0

    for (family, subset), info in sorted(faces.items()):
        name = f"{SLUG[family]}-{subset}.woff2"
        data = fetch(info["url"])
        (FONTS / name).write_bytes(data)
        total += len(data)
        print(f"  ✓ {name:<28} {len(data)/1024:6.1f} kB   {info['url'].rsplit('/', 1)[-1]}")

        out.append(
            "@font-face {\n"
            f"  font-family: '{family}';\n"
            "  font-style: normal;\n"
            "  font-weight: 400 600;\n"
            "  font-display: swap;\n"
            f"  src: url('/fonts/{name}') format('woff2');\n"
            f"  unicode-range: {info['range']};\n"
            "}"
        )

    # assert the variable axis actually exists before shipping a weight range
    try:
        from fontTools.ttLib import TTFont
        probe = TTFont(FONTS / f"{SLUG['Geist']}-latin.woff2")
        if "fvar" not in probe:
            sys.exit("  ✗ no fvar table — Geist is static here, revert to per-weight faces")
        axes = ", ".join(f"{a.axisTag} {a.minValue:g}-{a.maxValue:g}" for a in probe["fvar"].axes)
        print(f"\n  variable axes: {axes}")
    except ImportError:
        print("\n  (fontTools not installed — skipped the fvar check)")

    print(f"  {len(faces)} files, {total/1024:.1f} kB total\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
