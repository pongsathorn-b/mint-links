#!/usr/bin/env python3
"""Put the hand-made parts back into index.html after the "update links" generator rewrites it.

Idempotent: everything it adds sits between <!--custom:start--> and <!--custom:end--> (plus one <link> to custom/custom.css),
and it is removed and rebuilt on every run. Content comes from custom/picks.json; a pick's picture and price are read from the
generated catalog card with the same link, so they stay current, and a pick the catalog no longer has is left out.
Run: python3 custom/inject.py index.html   (the GitHub Action .github/workflows/keep-custom.yml runs it on every push)
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS_LINK = '<link rel="stylesheet" href="custom/custom.css?v=5">'
START, END = "<!--custom:start-->", "<!--custom:end-->"   # two such pairs: banner above the social row, picks below it


def main(path):
    f = Path(path)
    s = f.read_text(encoding="utf-8")
    cfg = json.loads((ROOT / "custom" / "picks.json").read_text(encoding="utf-8"))
    # 1. drop what an earlier run (or the first hand edit) added
    s = re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", "", s, flags=re.S)
    s = re.sub(r'<link rel="stylesheet" href="custom/custom\.css[^"]*">\n?', "", s)
    s = re.sub(r'<a class="yt" href=.*?</a>\n?', "", s, flags=re.S)                    # first hand edit, no markers
    s = re.sub(r'<section class="rec">.*?</section>\n?', "", s, flags=re.S)
    # 2. the generator's own YouTube button goes: the banner replaces it
    s = re.sub(r'(<div class="soc">.*?)<a href="https://(?:www\.)?youtube\.com/[^"]*"[^>]*>YouTube</a>(.*?</div>)', r"\1\2", s, count=1, flags=re.S)
    # 2b. header text (the generator writes its own <h1> and first <p class="s">)
    hd = cfg.get("header")
    if hd:
        s = re.sub(r"<h1>.*?</h1>", "<h1>" + html.escape(hd["title"]) + "</h1>", s, count=1, flags=re.S)
        s = re.sub(r'(</h1>)<p class="s">.*?</p>', r'\1<p class="s">' + html.escape(hd["sub"]).replace("\\", "") + "</p>", s, count=1, flags=re.S)
    # 3. picks: picture and price from the generated catalog
    cards = {}
    for m in re.finditer(r'<a class="card[^"]*" href="([^"]+)"[^>]*>\s*<img src="([^"]+)".*?class="p">([^<]*)<', s, re.S):
        cards.setdefault(m.group(1), (m.group(2), m.group(3)))
    rows = []
    for p in cfg["picks"]:
        if p["link"] not in cards:
            print("skip (not in catalog):", p["link"])
            continue
        img, price = cards[p["link"]]
        num = re.sub(r"[^0-9.]", "", price)
        price = f"฿{int(float(num)):,}" if num else price
        rows.append(f'<a class="rc" href="{html.escape(p["link"])}" rel="nofollow sponsored" target="_blank"><span class="ri"><img src="{img}" alt="" loading="lazy"></span>'
                    f'<span class="rt">{html.escape(p.get("tag", ""))}</span><b>{html.escape(p["title"])}</b><span class="rn">{html.escape(p.get("note", ""))}</span>'
                    f'<span class="rp">{price}</span></a>')
    y = cfg["youtube"]
    lf = ROOT / "custom" / "latest.json"
    lt = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else None
    vurl = lt["url"] if lt else y["url"]
    ver = lt["id"] if lt else "0"
    cap = (f'<span class="ytnew">▶ คลิปล่าสุด</span><span class="ytcap">{html.escape(lt["title"])}</span>' if lt else "")
    chan = y["url"].rstrip("/") + "?sub_confirmation=1"
    top = [START,
           f'<div class="yt"><a class="ytimg" href="{html.escape(vurl)}" target="_blank" rel="noopener"><img src="custom/yt.jpg?v={ver}" alt="คลิปล่าสุดบน YouTube">{cap}<span class="ytplay">▶</span></a>'
           f'<a class="ytbar" href="{html.escape(chan)}" target="_blank" rel="noopener"><span class="ytt"><b>{html.escape(y["title"])}</b><small>{html.escape(y["sub"])}</small></span><span class="yts">{html.escape(y["button"])}</span></a></div>',
           END]
    below = []
    if rows:
        below = [START, f'<section class="rec"><div class="rech"><img class="dj" src="custom/dj.jpg" alt="DJ Gorgai"><div><h2>{html.escape(cfg["picks_title"])}</h2>'
                 f'<small>{html.escape(cfg.get("picks_sub", ""))}</small></div><span class="sw">ปัดดู ›</span></div><div class="rs">' + "\n".join(rows) + "</div></section>", END]
    if s.count('<div class="soc">') != 1 or s.count("</head>") != 1:
        raise SystemExit("index.html layout changed: <div class=\"soc\"> or </head> not found once; nothing written")
    i = s.index('<div class="soc">')
    j = s.index("</div>", i) + len("</div>")
    if s[j:j + 1] == "\n":
        j += 1
    s = s[:i] + "\n".join(top) + "\n" + s[i:j] + ("\n".join(below) + "\n" if below else "") + s[j:]
    s = s.replace("</head>", CSS_LINK + "</head>", 1)
    f.write_text(s, encoding="utf-8")
    print(f"ok: banner + {len(rows)} picks")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "index.html")
