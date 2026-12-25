#!/usr/bin/env python3
"""Make stills/share.jpg, the picture shown when someone shares the front page or a prompt that has no still yet.

It is 1200x630 and uses the site's own look: the headline, the first "featured" prompt of manifest.json, and what each
AI made of it (its --each-ai or --tall stills). Run it again after changing the first featured prompt:

    $HOME/.playwright-venv/bin/python tools/share_card.py
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import prompt_pages as pp


def main():
    from playwright.sync_api import sync_playwright
    m = pp.load("manifest.json", {})
    site = pp.Site(m, sorted(m["episodes"], key=lambda e: e["ep"]))
    r, say = site.best[0]
    said = "\u2026" + say if say else pp.quote(r)
    lanes = ""
    for b in r["builds"]:
        pic = site.still(r, b["model"], tall=True) or site.still(r, b["model"])
        if not pic: sys.exit(f"{r['id']} has no still for {b['name']}: run tools/stills.py {r['id']} --each-ai first")
        a, z = pp.split_name(b["name"])
        lanes += f"""<div class="lane {site.lane(b['model'])}"><div class="head"><span class="who">{pp.PLAY}<span class="nm"><b class="d">{pp.E(a)}</b><small>{pp.E(z)}</small></span></span></div>
<div class="box"><div class="poster"><img src="file://{ROOT}/{pic[0]}" alt=""></div></div></div>"""
    page = f"""<!DOCTYPE html><meta charset="utf-8"><link rel="stylesheet" href="file://{ROOT}/site.css"><style>
body{{width:1200px;height:630px;overflow:hidden;display:flex;flex-direction:column}}h1{{font-size:77px;padding:19px 28px 15px;white-space:nowrap}}.typed{{font-size:29px;padding:13px 28px 15px}}
.lanes{{flex:1;min-height:0}}.poster img{{object-position:50% 27%}}.who b{{font-size:32px}}.brand{{position:absolute;right:20px;bottom:18px;z-index:9;background:var(--strip);color:var(--strip-ink);padding:9px 15px 8px;font-size:27px}}</style>
<h1>Same prompt, {site.n} AIs, one try each</h1><p class="strip typed">{pp.E(said)}</p><div class="lanes">{lanes}</div><span class="brand d">{pp.LOGO}Prompt Lab</span>"""
    tmp = os.path.join(ROOT, "stills", ".share.html")
    with open(tmp, "w", encoding="utf-8") as f: f.write(page)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1200, "height": 630}, color_scheme="light")
            pg.goto("file://" + tmp); pg.wait_for_timeout(300)
            out = os.path.join(ROOT, "stills", "share.jpg"); pg.screenshot(path=out, type="jpeg", quality=84); b.close()
    finally:
        os.remove(tmp)
    print(f"stills/share.jpg {os.path.getsize(out)} bytes")


if __name__ == "__main__":
    main()
