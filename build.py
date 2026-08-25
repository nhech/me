#!/usr/bin/env python3
"""Build longtd.me into docs/, in Vietnamese and English.

There is no bundler here on purpose — the site is hand-written static HTML. What this
does is the part that must not be done by hand: stamp every page with a build id that
is derived from the content, emit both languages from one source, and refuse to ship if
a page fails its own checks.

    python3 build.py

Output goes to docs/ because GitHub Pages, deploying from a branch, will only serve the
repo root or /docs — no other path is selectable. docs/ is committed; run this before
every commit that touches the site, or the footer stamp goes stale.

The stamp is a content hash rather than a commit sha: it has to be computed before the
commit exists, and it changes exactly when the served bytes change.

## Translation

Vietnamese is the default and lives at /. English lives at /en/. Both are generated from
the same source file, which carries the English inline and the Vietnamese in a `data-vi`
attribute:

    <h1 data-vi="Tôi xây hệ thống backend đáng tin cậy.">I build reliable backend systems.</h1>

One source, so a copy edit cannot land in one language and be forgotten in the other —
the failure mode that two parallel HTML trees guarantee. Static output, so both languages
are real pages with their own URL, indexable and readable with JavaScript switched off.

The one rule: an element carrying `data-vi` must contain **text only**, no child elements.
That keeps the substitution a plain regex instead of a fragile half-parser, and the check
below fails the build rather than silently shipping an untranslated string. Where markup
has to sit inside a translated line, wrap the text in its own <span data-vi="…">.
"""

import gzip
import hashlib
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
DIST = ROOT / "docs"   # Pages branch deploys can only read / or /docs
SITE = "https://longtd.me"

SOURCES = [
    "index.html",
    "blog.html",
    "blog/idempotency.html",
    "blog/fplayzone-1-idea.html",
    "blog/fplayzone-2-design.html",
    "blog/fplayzone-3-ai.html",
    "blog/fplayzone-4-launch.html",
    "blog/fplayzone-5-partner-system.html",
    "blog/fplayzone-6-player-app.html",
    "blog/fplayzone-7-partner-outreach.html",
    "blog/fplayzone-8-marketing.html",
    "blog/fplayzone-9-reflection.html",
    "blog/bepluataybac-intro.html",
    "blog/bepluataybac-spices.html",
    "blog/bepluataybac-family.html",
    "blog/bepluataybac-groupbuy.html",
    "blog/bepluataybac-balance.html",
    "blog/bepluataybac-tech.html",
    "styles.css",
    "script.js",
    "profile.json",
]
# copied verbatim; hashed so the stamp moves when they change, but kept out of the
# gzipped page-weight figure — a visitor only downloads the CV if they click it
EXTRAS = ["CNAME", "cv.pdf", "og.png", "og-vi.png"]
# copied whole. Fonts stay out of SOURCES on purpose: the stamp's kB is the gzipped weight of
# the hand-written code, and woff2 is already compressed, so folding ~100 kB of font binary in
# would turn a number that tracks what you wrote into one that never moves. Reported separately.
ASSET_DIRS = ["fonts", "img"]
PAGES = [s for s in SOURCES if s.endswith(".html")]

# vi is the default and sits at the root; en is nested. `alt` is what the switcher offers.
LANGS = {
    "vi": {"dir": "",   "alt": "en", "alt_label": "EN", "locale": "vi_VN", "og": "/og-vi.png"},
    "en": {"dir": "en", "alt": "vi", "alt_label": "VI", "locale": "en_US", "og": "/og.png"},
}

# <tag …data-vi="…"…>english</tag>  — text-only by construction: [^<]* cannot span a child
I18N = re.compile(
    r'<(?P<tag>[a-z0-9]+)(?P<pre>[^>]*?)\s+data-vi="(?P<vi>[^"]*)"(?P<post>[^>]*)>'
    r'(?P<en>[^<]*)</(?P=tag)>'
)
# a page link is the root, an in-page anchor off the root, or an .html path — never an asset
PAGE_LINK = re.compile(r'href="(/(?:#[^"]*)?|/[^"]*\.html)"')

# <meta> carries its text in an attribute, so data-vi cannot reach it — descriptions and
# og:title take data-vi-content instead, which swaps `content` rather than the text node.
META = re.compile(r"<meta[^>]*\sdata-vi-content=\"[^\"]*\"[^>]*>")

# the language switcher is an empty shell in the source; build.py fills it per page
SWITCH = re.compile(r'<div class="lang"[^>]*></div>')


def localise_meta(tag: str, lang: str) -> str:
    vi = re.search(r'\sdata-vi-content="([^"]*)"', tag).group(1)
    if lang == "vi":
        tag = re.sub(r'(\scontent=")[^"]*(")', lambda m: m.group(1) + vi + m.group(2), tag, count=1)
    return re.sub(r'\sdata-vi-content="[^"]*"', "", tag)


def fail(msg):
    print(f"  ✗ {msg}")
    sys.exit(1)


def url_for(page: str, lang: str) -> str:
    path = "" if page == "index.html" else page
    prefix = LANGS[lang]["dir"]
    url = f"{SITE}/" + "/".join(p for p in (prefix, path) if p)
    # a directory index keeps its trailing slash — /en would rely on a redirect, and the
    # canonical and hreflang built from this must point at the URL that actually serves
    return url + "/" if page == "index.html" and prefix else url


def render(html: str, page: str, lang: str) -> str:
    """Produce one language's page from the bilingual source."""
    declared = html.count("data-vi=")
    matched = len(I18N.findall(html))
    if declared != matched:
        fail(f"{page}: {declared - matched} data-vi element(s) hold child markup — "
             "wrap the text in its own <span data-vi=\"…\"> so the substitution stays safe")

    keep = "vi" if lang == "vi" else "en"
    html = I18N.sub(lambda m: f"<{m['tag']}{m['pre']}{m['post']}>{m[keep]}</{m['tag']}>", html)
    html = META.sub(lambda m: localise_meta(m.group(0), lang), html)

    html = html.replace('<html lang="en">', f'<html lang="{lang}">')

    # every internal page link has to stay inside its own language tree
    if lang == "en":
        html = PAGE_LINK.sub(lambda m: f'href="/en{m.group(1)}"', html)

    # canonical, the alternates, and the card that language shares
    canonical = url_for(page, lang)
    alternates = "\n".join(
        f'<link rel="alternate" hreflang="{code}" href="{url_for(page, code)}">'
        for code in LANGS
    ) + f'\n<link rel="alternate" hreflang="x-default" href="{url_for(page, "vi")}">'
    html = re.sub(r'<link rel="canonical" href="[^"]*">',
                  f'<link rel="canonical" href="{canonical}">\n{alternates}', html)
    html = re.sub(r'<meta property="og:url" content="[^"]*">',
                  f'<meta property="og:url" content="{canonical}">\n'
                  f'<meta property="og:locale" content="{LANGS[lang]["locale"]}">', html)
    html = re.sub(r'(<meta property="og:image" content=")[^"]*(">)',
                  rf'\g<1>{SITE}{LANGS[lang]["og"]}\g<2>', html)
    html = re.sub(r'(<meta name="twitter:image" content=")[^"]*(">)',
                  rf'\g<1>{SITE}{LANGS[lang]["og"]}\g<2>', html)

    # the switcher shows both languages, so both hrefs and the active flag are per page
    html = SWITCH.sub(switcher(page, lang), html)
    return html


def switcher(page: str, lang: str) -> str:
    """Both options, always visible, current one marked rather than hidden.

    Showing only the language you are not in reads as a label, not a control — people cannot
    tell whether `EN` means "you are in English" or "switch to English"."""
    opts = "".join(
        f'<a class="lang__opt" href="{url_for(page, code).replace(SITE, "") or "/"}" '
        f'hreflang="{code}"{" aria-current=\"page\"" if code == lang else ""}>'
        f'{code.upper()}</a>'
        for code in LANGS
    )
    return f'<div class="lang">{opts}</div>'


def check(page: str, html: str):
    """Refuse to ship a page that contradicts itself."""
    if html.count("<div") != html.count("</div>"):
        fail(f"{page}: unbalanced divs ({html.count('<div')} open, {html.count('</div>')} close)")
    if "DRAFT" in html:
        fail(f"{page}: still contains a DRAFT placeholder")
    if html.count("<h1") != 1:
        fail(f"{page}: expected exactly one <h1>, found {html.count('<h1')}")
    if "<title>" not in html:
        fail(f"{page}: missing <title>")
    if "data-vi=" in html or "data-vi-content=" in html:
        fail(f"{page}: a data-vi attribute survived into the output")
    # a card that shows "Read →" but is not an anchor lies about being clickable
    for block in re.findall(r"<article[^>]*class=\"[^\"]*card[^\"]*\"[\s\S]*?</article>", html):
        if "Read" in block and "ledger" not in block:
            fail(f"{page}: non-link card advertises a Read affordance")


def out_path(page: str, lang: str) -> Path:
    prefix = LANGS[lang]["dir"]
    return DIST / prefix / page if prefix else DIST / page


def main():
    missing = [s for s in SOURCES if not (ROOT / s).exists()]
    if missing:
        fail("missing source files: " + ", ".join(missing))

    # content hash over the sources, in a stable order
    h = hashlib.sha256()
    for s in SOURCES + [e for e in EXTRAS if (ROOT / e).exists()]:
        h.update(s.encode())
        h.update((ROOT / s).read_bytes())
    stamp_hash = h.hexdigest()[:7]
    stamp_date = date.today().isoformat()

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()

    # pass 1 — render both languages, stamp without the size, to measure
    for s in SOURCES:
        if s in PAGES:
            src = (ROOT / s).read_text(encoding="utf-8")
            for lang in LANGS:
                dst = out_path(s, lang)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(render(src, s, lang), encoding="utf-8")
        else:
            dst = DIST / s
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / s, dst)
    for e in EXTRAS:
        if (ROOT / e).exists():
            shutil.copy2(ROOT / e, DIST / e)
    for d in ASSET_DIRS:
        if (ROOT / d).exists():
            shutil.copytree(ROOT / d, DIST / d)
    # tell Pages not to run Jekyll over the output
    (DIST / ".nojekyll").write_text("", encoding="utf-8")

    built = [(p, lang) for p in PAGES for lang in LANGS]

    def stamp(size_kb=None):
        text = f"BUILD {stamp_hash}"
        if size_kb is not None:
            text += f" · {size_kb} kB"
        for p, lang in built:
            f = out_path(p, lang)
            html = f.read_text(encoding="utf-8")
            html = re.sub(r"<b>BUILD [^<]*</b>", f"<b>{text}</b>", html)
            f.write_text(html, encoding="utf-8")

    def transfer_kb():
        """Weight of what a default visitor gets: the Vietnamese tree plus the shared assets."""
        total = 0
        for s in SOURCES:
            path = out_path(s, "vi") if s in PAGES else DIST / s
            total += len(gzip.compress(path.read_bytes(), 9))
        return round(total / 1024)

    stamp()
    size = transfer_kb()
    stamp(size)
    # the size is in whole kB, so a few bytes of stamp delta must not move it
    if transfer_kb() != size:
        stamp(transfer_kb())
        size = transfer_kb()

    print(f"\n  longtd.me → docs/\n")
    for p, lang in built:
        f = out_path(p, lang)
        html = f.read_text(encoding="utf-8")
        check(f"{lang}:{p}", html)
        if f"BUILD {stamp_hash}" not in html:
            fail(f"{lang}:{p}: build stamp was not written — is the footer <b>BUILD …</b> intact?")
        print(f"  ✓ {f.relative_to(DIST)}")

    raw = sum(out_path(s, "vi").stat().st_size if s in PAGES else (DIST / s).stat().st_size
              for s in SOURCES)
    print(f"\n  build   {stamp_hash} · {stamp_date}")
    print(f"  raw     {raw / 1024:.1f} kB   (vi tree)")
    print(f"  gzipped {size} kB   (vi tree)")
    for d in ASSET_DIRS:
        files = [f for f in (DIST / d).rglob("*") if f.is_file()] if (DIST / d).exists() else []
        if files:
            weight = sum(f.stat().st_size for f in files)
            print(f"  {d:<7} {weight / 1024:.1f} kB  ({len(files)} files, served as-is)")
    print(f"\n  serve:  python3 -m http.server 4321 --directory docs\n")


if __name__ == "__main__":
    main()
