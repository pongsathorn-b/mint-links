#!/usr/bin/env python3
"""Find the channel's newest long-form video (Shorts skipped) (public YouTube RSS feed, no key) and make the banner picture custom/yt.jpg from its thumbnail.

Writes custom/latest.json {id, title, url, published}. A vertical Short is set on a blurred copy of itself so the 16:9 banner has
no black bars. Exits 0 without changing anything when the feed or thumbnail cannot be fetched (the old banner stays).
Run by .github/workflows/keep-custom.yml every few hours, before custom/inject.py.
"""
import io
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parent.parent
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "media": "http://search.yahoo.com/mrss/"}
UA = {"User-Agent": "mint-links-banner/1.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(vid):
    """youtube.com/shorts/<id> answers 200 for a Short and redirects to /watch for a normal (long-form) video."""
    op = urllib.request.build_opener(_NoRedirect)
    try:
        r = op.open(urllib.request.Request(f"https://www.youtube.com/shorts/{vid}", headers=UA, method="HEAD"), timeout=20)
        return r.status == 200
    except urllib.error.HTTPError as e:
        return not (300 <= e.code < 400)


def content_box(im):
    """Columns that are not the black pillarbox YouTube adds around a vertical video in a 4:3/16:9 thumbnail."""
    g = im.convert("L")
    w, h = g.size
    cols = [ImageStat.Stat(g.crop((x, 0, x + 1, h))).mean[0] for x in range(w)]
    left = next((x for x in range(w) if cols[x] > 18), 0)
    right = next((x for x in range(w - 1, -1, -1) if cols[x] > 18), w - 1)
    rows = [ImageStat.Stat(g.crop((left, y, right + 1, y + 1))).mean[0] for y in range(h)]
    top = next((y for y in range(h) if rows[y] > 18), 0)
    bot = next((y for y in range(h - 1, -1, -1) if rows[y] > 18), h - 1)
    return im.crop((left, top, right + 1, bot + 1))


def banner(im, W=960, H=540):
    im = content_box(im.convert("RGB"))
    w, h = im.size
    if w / h >= 1.6:                                  # already landscape: fill
        s = max(W / w, H / h)
        im = im.resize((round(w * s), round(h * s)), Image.LANCZOS)
        x, y = (im.width - W) // 2, (im.height - H) // 2
        return im.crop((x, y, x + W, y + H))
    s = max(W / w, H / h)                             # portrait / square: blurred fill + sharp center
    bg = im.resize((round(w * s), round(h * s)), Image.LANCZOS)
    x, y = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(28))
    bg = Image.eval(bg, lambda v: int(v * 0.6))
    fg = im.resize((round(w * H / h), H), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, 0))
    return bg


def main():
    cfg = json.loads((ROOT / "custom" / "picks.json").read_text(encoding="utf-8"))["youtube"]
    feed = sys.argv[1] if len(sys.argv) > 1 else f"https://www.youtube.com/feeds/videos.xml?channel_id={cfg['channel_id']}"
    try:
        root = ET.fromstring(get(feed) if feed.startswith("http") else Path(feed).read_bytes())
        e = None
        for cand in root.findall("a:entry", NS)[:15]:              # newest first; skip Shorts: the banner shows long-form
            cid = cand.find("yt:videoId", NS).text
            if "/shorts/" in cand.find("a:link", NS).get("href", "") or is_short(cid):
                continue
            e = cand
            break
        if e is None:
            print("no long-form video in the feed, banner unchanged")
            return
        vid = e.find("yt:videoId", NS).text
        title = e.find("a:title", NS).text
        pub = e.find("a:published", NS).text
        link = e.find("a:link", NS).get("href")
    except Exception as ex:  # noqa: BLE001
        print("feed not readable, banner unchanged:", ex)
        return
    out = ROOT / "custom" / "latest.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    if old.get("id") == vid and (ROOT / "custom" / "yt.jpg").exists():
        print("latest video unchanged:", vid)
        return
    img = None
    for name in ("maxresdefault", "sddefault", "hqdefault"):
        try:
            data = get(f"https://i.ytimg.com/vi/{vid}/{name}.jpg")
            im = Image.open(io.BytesIO(data))
            if im.width >= 320:
                img = im
                break
        except Exception:  # noqa: BLE001
            continue
    if img is None:
        print("no thumbnail yet, banner unchanged")
        return
    banner(img).save(ROOT / "custom" / "yt.jpg", quality=86)
    out.write_text(json.dumps({"id": vid, "title": title, "url": link, "published": pub}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("banner ->", vid, title)


if __name__ == "__main__":
    main()
