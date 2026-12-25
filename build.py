#!/usr/bin/env python3
"""Prompt Lab static API build: the ONLY build (rapp-static-api/1.1). Idempotent, stable-write.

Input (the only hand-authored file): manifest.json - one record per episode; each build names its
content-addressed file in the DATA repo (airaptr/prompt-lab-data, no Pages, raw only) by sha256.
Output: registry.json, api/registry.json (+ api/versions/), api/v1/{index,search,status,badge}.json,
api/v1/episodes/<id>.json, api/v1/builds/index.json, api/v1/episodes.atom, llms.txt, sitemap.xml. search.json shards past 500. This Pages site stays tiny; the build bytes never live here.
Pages for people (written by prompt_pages.py from the same records): index.html, p/<id>/index.html, m/<model>/index.html,
guide/<id>.html + .md. They also use stills/stills.json (tools/stills.py) and shorts/shorts.json when those exist.
Scale: the player reads index.json + one episode record at a time, never the whole list.
Spec: https://github.com/kody-w/rapp-static-apis (SPEC.md)
"""
import json, os, re, datetime

import prompt_pages

ROOT = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
SHARD = 500


def write_stable(path, obj, ts_keys=("generated",)):
    """Keep the old timestamp when nothing else changed, so a rerun is byte-identical."""
    new = json.loads(json.dumps(obj, ensure_ascii=False))
    if os.path.exists(path):
        try:
            old = json.load(open(path))
            if {k: v for k, v in new.items() if k not in ts_keys} == {k: v for k, v in old.items() if k not in ts_keys}:
                for k in ts_keys:
                    if k in old: new[k] = old[k]
        except Exception:
            pass
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(new, f, indent=1, ensure_ascii=False); f.write("\n")
    return new


def write_text(path, text):
    if not os.path.exists(path) or open(path).read() != text:
        open(path, "w").write(text)


import html as _html

GUIDE_CSS = """:root{--bg:#07070d;--ink:#f4f4f8;--dim:rgba(244,244,248,.68);--card:rgba(255,255,255,.045);--line:rgba(255,255,255,.14);--hot:#d81f52;--acc:#4de1ff}
@media (prefers-color-scheme: light){:root:not([data-theme="dark"]){--bg:#f7f7fb;--ink:#15151c;--dim:rgba(21,21,28,.68);--card:#fff;--line:rgba(0,0,0,.12);--acc:#006f8a}}
*{box-sizing:border-box;margin:0;padding:0}body{background:var(--bg);color:var(--ink);font:17px/1.55 -apple-system,'Segoe UI',system-ui,sans-serif;padding:24px 16px 60px}
main{max-width:760px;margin:0 auto}h1{font-size:clamp(26px,6vw,38px);line-height:1.15;margin:6px 0 8px}h2{font-size:21px;margin:34px 0 10px}
.kicker{color:var(--dim);font-size:14px;letter-spacing:.08em;text-transform:uppercase}.lead{color:var(--dim)}
a{color:var(--acc)}.row{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
.btn{display:inline-block;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:11px 18px;font:inherit;font-size:15px;cursor:pointer;text-decoration:none}
.btn.primary{background:var(--hot);border-color:var(--hot);color:#fff;font-weight:700}.btn.big{font-size:17px;padding:13px 22px}
.box{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;white-space:pre-wrap;max-height:320px;overflow:auto;font-size:15.5px}
.cards{display:grid;gap:10px}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;display:flex;align-items:center;gap:12px;justify-content:space-between;flex-wrap:wrap}
.card b{font-size:17px}.card small{display:block;color:var(--dim)}ol.steps{padding-left:22px;color:var(--dim)}ol.steps li{margin:4px 0}
table{width:100%;border-collapse:collapse;font-size:15px}td,th{text-align:left;padding:9px 6px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--dim);font-weight:600}
#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:var(--ink);color:var(--bg);padding:9px 16px;border-radius:999px;opacity:0;transition:opacity .2s}
.foot{margin-top:34px;color:var(--dim);font-size:14px}.print-only{display:none}
@media print{:root{--bg:#fff;--ink:#15151c;--dim:#444;--card:#fff;--line:#ccc}body{padding:0}.box{max-height:none;overflow:visible}.row,.card button,#toast{display:none}.print-only{display:block}h2{break-after:avoid}.card{break-inside:avoid}}"""


def fair_verdict(r):
    """The one-line verdict of a record, unless it names a winner: we never do that ourselves. The record keeps its words."""
    v = r.get("verdict") or ""
    return "" if re.search(r"\b(?:wins?|won|winner|best|beats?)\b", v, re.I) else v


def write_guides(r, m, pages):
    """guide/<id>.html for people (readable prompt, copy buttons hold the shell-safe command) + guide/<id>.md for AIs."""
    E = _html.escape
    note = m.get("prompt_note", "")
    cmd = lambda model: prompt_pages.run_command(model, r["prompt"], note)
    play = r["page"]
    cards = "".join(
        f'<div class="card"><div><b>{E(b["name"])}</b><small>Paste in an empty folder&rsquo;s terminal</small></div>'
        f'<button class="btn" data-copy="{E(cmd(b["model"]))}" data-ok="Command for {E(b["name"])} copied">Copy the command</button></div>'
        for b in r["builds"])
    rows = "".join(f"<tr><td>{E(b['name'])}</td><td>{E(b.get('time') or '?')}</td><td>{E(str(b.get('credits') or '?'))}</td><td>{E(b.get('look') or '')}</td></tr>"
                   for b in r["builds"])
    # 2026-12-06 Kody "enemy method": project-page order borrowed from build-it-yourself course sites (summary, what you'll
    # build, what you need, steps, secret mission). Only this function knows the order; swap it here to change the shape.
    def secs(t):
        n = {u: int(v) for v, u in re.findall(r"(\d+)([hms])", t or "")}
        return n.get("h", 0) * 3600 + n.get("m", 0) * 60 + n.get("s", 0) if n else 10 ** 9
    def num(c):
        try: return float(c)
        except Exception: return 10 ** 9
    bs = r["builds"]
    fast = min(bs, key=lambda b: secs(b.get("time"))); slow = max(bs, key=lambda b: secs(b.get("time")) if secs(b.get("time")) < 10 ** 9 else -1)
    cheap = min(bs, key=lambda b: num(b.get("credits")))
    summary = f"One prompt, {r['title'][:1].lower() + r['title'][1:]}, given word for word to {len(bs)} AIs, one try each. "
    if fast.get("time"):
        summary += (f"{fast['name']} finished first ({fast['time']}); {slow['name']} took longest ({slow['time']}). "
                    f"You can run the same thing yourself in about {fast['time']} and compare.")
        need_time = f"About {E(fast['time'])} for the fastest AI ({E(fast['name'])}), up to {E(slow['time'])} for the slowest."
        hurry = f" Short on time? Run only {E(fast['name'])}."
    else:       # nothing was recorded for this one, so nothing is said about who was fast
        summary += "Their times were not recorded. You can run the same thing yourself and compare."
        need_time, hurry = "Some patience: these runs were not timed.", ""
    need_credits = f"; the cheapest run here used {E(str(cheap['credits']))} AI credits ({E(cheap['name'])})" if cheap.get("credits") else ""
    verdict = fair_verdict(r)
    mission = r.get("mission") or ("Make it yours: change the place, object or style in the prompt to something you know, "
                                   f"run it on {fast['name']}, and put your version next to ours.")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Run it yourself · EP {r['ep']}</title>
<meta name="description" content="Step by step: run the Prompt Lab EP {r['ep']} prompt ({E(r['title'])}) on three AI models yourself.">
<link rel="canonical" href="{E(r['page'])}"><link rel="alternate" type="text/markdown" href="{r['id']}.md"><style>{GUIDE_CSS}</style></head>
<body><main>
<div class="kicker">Prompt Lab · EP {r['ep']} · run it yourself</div>
<h1>{E(r['title'])}</h1>
<p class="lead">Same prompt, three AIs, one shot each. Here is how to do it on your own computer.</p>
<div class="row"><a class="btn primary big" href="{E(play)}">Play the three builds</a><a class="btn" href="{E(r.get('short_url') or '#')}">Watch the Short</a></div>
<h2>30-second summary</h2>
<p>{E(summary)}</p>
<h2>What you&rsquo;ll build</h2>
<p class="lead">{E(verdict or r['title'])}. One file, <b>index.html</b>, that opens in any browser. Here is what each AI made from the same words:</p>
<table><tr><th>AI</th><th>Time</th><th>AI credits</th><th>What it made</th></tr>{rows}</table>
<h2>What you need</h2>
<ol class="steps"><li>A computer with a terminal (Mac, Windows or Linux).</li><li>A GitHub account with Copilot{need_credits}.</li><li>{need_time}</li><li>No art, no downloads: everything is drawn by code.</li></ol>
<h2>1. Copy the prompt</h2>
<div class="box">{E(r['prompt'])}</div>
<div class="row"><button class="btn primary" data-copy="{E(r['prompt'])}" data-ok="Prompt copied">Copy the prompt</button></div>
<p class="lead">{E(r['credit'])}: <a href="{E(r['source_url'])}">source post</a></p>
<h2>2. Install GitHub Copilot CLI</h2>
<ol class="steps"><li>Install it from <a href="https://github.com/github/copilot-cli">github.com/github/copilot-cli</a>.</li><li>Open a terminal, type <b>copilot</b>, and sign in once.</li></ol>
<h2>3. Run it on each AI</h2>
<p class="lead">Make one empty folder per AI, open a terminal in it, and paste that AI&rsquo;s command. The prompt is already inside it.{hurry}</p>
<div class="cards">{cards}</div>
<div class="print-only"><p class="lead">In each folder, type: <b>copilot --model MODEL --allow-all-tools --no-ask-user -p</b> followed by the prompt in quotes, where MODEL is {E(", ".join(b["model"] for b in r["builds"]))}.</p></div>
<p class="lead" style="margin-top:10px">We add one short note to the end of the prompt, the same for every AI: &ldquo;{E(note)}&rdquo;</p>
<h2>4. Open the result</h2>
<p class="lead">Double-click <b>index.html</b> in each folder, then put them side by side.</p>
<h2>Secret mission</h2>
<div class="box">{E(mission)}</div>
<div class="row"><button class="btn" data-copy="{E(mission)}" data-ok="Secret mission copied">Copy the secret mission</button></div>
<h2>Or hand this page to your own AI</h2>
<p class="lead">Copy this page&rsquo;s link, paste it to your AI, and say &ldquo;do every step on this page&rdquo;.</p>
<div class="row"><button class="btn" data-copy="{E(r['guide_page'])}" data-ok="Link copied">Copy this page&rsquo;s link</button></div>
<div class="row"><a class="btn primary" href="{E(play)}">Play the three builds</a></div>
<p class="foot"><a href="{E(r['page'])}">This prompt&rsquo;s page</a> · <a href="{pages}/">All prompts</a> · <a href="{r['id']}.md">Plain text version for AIs</a> · <a href="{pages}/api/v1/episodes/{r['id']}.json">Data</a></p>
</main><div id="toast"></div>
<script>
document.addEventListener('click', async function (e) {{
  var b = e.target.closest('[data-copy]'); if (!b) return;
  var t = b.getAttribute('data-copy');
  try {{ await navigator.clipboard.writeText(t); }} catch (_) {{ var a = document.createElement('textarea'); a.value = t; document.body.appendChild(a); a.select(); document.execCommand('copy'); a.remove(); }}
  var s = document.getElementById('toast'); s.textContent = b.getAttribute('data-ok'); s.style.opacity = 1; clearTimeout(s.h); s.h = setTimeout(function () {{ s.style.opacity = 0; }}, 1500);
  try {{ window.goatcounter && window.goatcounter.count({{ path: 'guide-copy/{r['id']}', title: b.getAttribute('data-ok'), event: true }}); }} catch (_) {{}}
}});
</script>
<script data-goatcounter="https://airaptr.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</body></html>
"""
    md = [f"# Prompt Lab EP {r['ep']}: {r['title']} (run it yourself)", "",
          "Hand this page to your own AI and say \"do every step on this page\".", "",
          f"{r['credit']}: {r['source_url']}", f"Play the three builds: {play}", f"Watch the Short: {r.get('short_url')}", "",
          "## 1. The prompt (copy word for word)", "", "```", r["prompt"], "```", "",
          "## 2. Install GitHub Copilot CLI", "", "Install from https://github.com/github/copilot-cli, run `copilot` once and sign in.", "",
          "## 3. Run it on each model, one shot each (one empty folder per model)", "", "```"]
    md += [cmd(b["model"]) + "\n" for b in r["builds"]]
    md += ["```", "", "## 4. Open index.html in each folder", "", "## What we got (one run each)", "",
           "| Model | Time | AI credits | What it made |", "|---|---|---|---|"]
    md += [f"| {b['name']} | {b.get('time') or '?'} | {b.get('credits') or '?'} | {b.get('look') or ''} |" for b in r["builds"]]
    gd = os.path.join(ROOT, "guide"); os.makedirs(gd, exist_ok=True)
    write_text(os.path.join(gd, f"{r['id']}.html"), page)
    write_text(os.path.join(gd, f"{r['id']}.md"), "\n".join(md) + "\n")


def main():
    m = json.load(open(os.path.join(ROOT, "manifest.json")))
    pages = m["pages_base"].rstrip("/"); raw = m["raw_base"].rstrip("/")
    data_raw = m["data_repo"]["raw_base"].rstrip("/")
    eps = sorted(m["episodes"], key=lambda e: e["ep"])
    gen = max([e.get("added", "") for e in eps] + [""]) or NOW   # generated = newest input date, stable

    data_repo = m["data_repo"]["repo"]
    def build_rec(e, b):
        rel = f"versions/{e['id']}/{b['model']}/{b['sha256'][:12]}.html"
        return {**{k: v for k, v in b.items() if k not in ("sha256", "commit")}, "sha8": b["sha256"][:12],
                "sha256": b["sha256"], "path": rel, "commit": b["commit"],
                "url": f"https://raw.githubusercontent.com/{data_repo}/{b['commit']}/{rel}",
                "deep_link": f"{pages}/#{e['id']}/{b['model']}",
                "player": f"{pages}/play.html#{e['id']}/{b['model']}"}

    V1 = os.path.join(ROOT, "api", "v1")
    recs = []
    for i, e in enumerate(eps):
        r = {"schema": "prompt-lab-episode/1.0", **{k: v for k, v in e.items() if k != "builds"},
             "seq": i + 1, "link": f"{pages}/#{e['id']}",
             "prev": eps[i - 1]["id"] if i else None, "next": eps[i + 1]["id"] if i + 1 < len(eps) else None,
             "guide_page": f"{pages}/guide/{e['id']}.html", "guide_md": f"{pages}/guide/{e['id']}.md",
             "page": f"{pages}/p/{e['id']}/",
             "builds": [build_rec(e, b) for b in e["builds"]]}
        recs.append(r)
        write_guides(r, m, pages)
        write_stable(os.path.join(V1, "episodes", f"{e['id']}.json"), r, ts_keys=())

    def secs(t):
        import re
        n = {u: int(v) for v, u in re.findall(r"(\d+)([hms])", t or "")}
        return n.get("h", 0) * 3600 + n.get("m", 0) * 60 + n.get("s", 0) if n else None

    def line(r):
        timed = [(secs(b.get("time")), b["model"]) for b in r["builds"] if secs(b.get("time"))]
        fast = min(timed) if timed else (None, None)
        return {"fastest_s": fast[0], "fastest_model": fast[1], "vote_url": r.get("vote_url"),
                "added": r.get("added"), "id": r["id"], "ep": r["ep"], "title": r["title"], "author": r["author"],
                "models": [b["model"] for b in r["builds"]], "doc": f"api/v1/episodes/{r['id']}.json",
                "link": r["link"], "short_url": r.get("short_url"), "page": r["page"]}

    people = prompt_pages.write_all(m, recs)   # index.html, p/<id>/, m/<model>/
    site = {"front": pages + "/", "prompt": pages + "/p/<id>/", "model": pages + "/m/<model>/", "player": pages + "/play.html#<id>/<model>"}

    builds = sum(len(r["builds"]) for r in recs)
    first = recs[0]["id"] if recs else None; last = recs[-1]["id"] if recs else None
    summ = {"episodes": len(recs), "builds": builds, "models": len(m["models"])}
    lines = [line(r) for r in reversed(recs)]   # newest first
    if len(lines) <= SHARD:
        write_stable(os.path.join(V1, "search.json"), {"schema": "prompt-lab-search/1.0", "generated": gen,
                     "count": len(lines), "episodes": lines})
    else:   # shard once past SHARD; pages are oldest-first so earlier pages never change
        old_first = list(reversed(lines)); n = (len(old_first) + SHARD - 1) // SHARD
        for p in range(1, n + 1):
            write_stable(os.path.join(V1, "search", f"page-{p}.json"), {"schema": "prompt-lab-search-page/1.0",
                         "page": p, "episodes": old_first[(p - 1) * SHARD:p * SHARD]}, ts_keys=())
        write_stable(os.path.join(V1, "search.json"), {"schema": "prompt-lab-search/1.0", "generated": gen,
                     "count": len(lines), "newest": lines[:50],
                     "pages": [f"api/v1/search/page-{p}.json" for p in range(1, n + 1)]})
    write_stable(os.path.join(V1, "builds", "index.json"), {
        "schema": "prompt-lab-builds/1.0", "generated": gen, "count": builds,
        "served_from": f"https://raw.githubusercontent.com/{data_repo}/<commit>/ (raw only, never Pages; text/plain, so fetch, check sha256, inject)",
        "builds": [{"episode": r["id"], "model": b["model"], "sha256": b["sha256"], "bytes": b["bytes"], "url": b["url"]}
                   for r in recs for b in r["builds"]]})
    write_stable(os.path.join(V1, "index.json"), {
        "schema": "prompt-lab-index/1.0", "title": "Prompt Lab API", "generated": gen,
        "description": m["description"], "summary": summ, "first": first, "last": last,
        "models": [{**x, "page": f"{pages}/m/{x['model']}/"} for x in m["models"]], "site": site,
        "start": ["Find a prompt in api/v1/search.json (newest first).",
                  "Read its api/v1/episodes/<id>.json: prompt, credit, Short, guide, and builds[].",
                  "Fetch a builds[].url (raw, pinned to a commit), check its sha256, open the HTML.",
                  "People: send them to <pages>/#<id>/<model>; the player does the same steps.",
                  "People, better: every prompt has its own page at <pages>/p/<id>/ that plays all its builds."],
        "endpoints": {"search": "api/v1/search.json", "episode": "api/v1/episodes/{id}.json",
                      "builds": "api/v1/builds/index.json", "feed": "api/v1/episodes.atom",
                      "stats": "api/v1/stats.json (upvotes + YouTube views per episode, harvested hourly in CI)",
                      "leaderboard": "api/v1/leaderboard.json", "suggestions": "api/v1/suggestions.json", "status": "api/v1/status.json",
                      "badge": "api/v1/badge.json", "registry": "api/registry.json", "sdk": "sdk.js"},
        "data_repo": m["data_repo"]})
    write_stable(os.path.join(V1, "status.json"),
                 {"schema": "rapp-prompt-lab-status/1.0", "generated": gen, "summary": summ, "last": last})
    write_stable(os.path.join(V1, "badge.json"),
                 {"schemaVersion": 1, "label": "prompt lab", "message": f"{len(recs)} prompts · {builds} builds",
                  "color": "blueviolet"}, ts_keys=())

    # api/v1/episodes.atom: the same episodes as an Atom feed, newest first (feed readers, git-scrapers)
    from xml.sax.saxutils import escape as X
    def ent(r):
        upd = r.get("added") or gen
        alt = f'<link rel="related" href="{X(r["short_url"])}"/>' if r.get("short_url") else ""
        return (f'<entry><id>{X(r["link"])}</id><title>{X(r["title"])}</title><updated>{X(upd)}</updated>'
                f'<author><name>{X(r.get("author") or "Prompt Lab")}</name></author>'
                f'<link rel="alternate" type="text/html" href="{X(r["link"])}"/>{alt}'
                f'<link rel="describedby" type="application/json" href="{pages}/api/v1/episodes/{X(r["id"])}.json"/>'
                f'<link rel="related" type="text/html" title="Prompt page" href="{X(r["page"])}"/>'
                f'<summary>{X((fair_verdict(r) or r.get("hook_title") or r["title"]) + " (" + ", ".join(b["model"] for b in r["builds"]) + ")")}</summary></entry>')
    write_text(os.path.join(V1, "episodes.atom"),
               '<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">'
               f'<id>{pages}/api/v1/episodes.atom</id><title>Prompt Lab</title><subtitle>{X(m["description"])}</subtitle>'
               f'<updated>{X(gen)}</updated><link rel="self" type="application/atom+xml" href="{pages}/api/v1/episodes.atom"/>'
               f'<link rel="alternate" type="text/html" href="{pages}/"/>'
               + "".join(ent(r) for r in reversed(recs)) + "</feed>\n")

    # api/registry.json: every endpoint with sha256 + a permanent copy under api/versions/ (append-only)
    import hashlib
    ents = []
    for dp, _, fs in sorted(os.walk(V1)):
        for f in sorted(fs):
            if not f.endswith(".json"):
                continue
            fp = os.path.join(dp, f); rel = os.path.relpath(fp, ROOT); name = os.path.relpath(fp, V1)[:-5]
            h = hashlib.sha256(open(fp, "rb").read()).hexdigest(); ver = f"api/versions/{name}/{h[:12]}.json"
            vp = os.path.join(ROOT, ver)
            if not os.path.exists(vp):
                os.makedirs(os.path.dirname(vp), exist_ok=True); open(vp, "wb").write(open(fp, "rb").read())
            ents.append({"name": name, "path": rel, "sha256": h, "sha8": h[:12], "version": ver})
    write_stable(os.path.join(ROOT, "api", "registry.json"), {
        "schema": "prompt-lab-api/1.0", "generated": gen, "spec": "rapp-static-api/1.1", "name": m["name"],
        "pages": pages + "/", "raw": raw + "/", "summary": summ, "entries": ents})

    def entry(name, desc, reg, status="api/v1/status.json"):
        return {"name": name, "description": desc, "url": reg, "raw_base": raw, "pages_base": pages + "/",
                "registry": f"{pages}/{reg}", "status": f"{pages}/{status}", "badge": f"{pages}/api/v1/badge.json"}
    write_stable(os.path.join(ROOT, "registry.json"), {
        "schema": "rapp-static-api/1.1", "name": m["name"], "description": m["description"], "generated": gen,
        "pages_base": pages + "/", "raw_base": raw, "data_repo": m["data_repo"], "summary": summ,
        "index": f"{pages}/api/v1/index.json",
        "player": {"url": pages + "/", "deep_link": pages + "/#<id>/<model>", "sdk": f"{pages}/sdk.js", "page": pages + "/play.html"},
        "site": site,
        "entries": [entry("index", "Where to start, counts and every endpoint.", "api/v1/index.json"),
                    entry("search", "One line per prompt, newest first.", "api/v1/search.json"),
                    entry("episodes", "Everything about one prompt (api/v1/episodes/<id>.json).",
                          f"api/v1/episodes/{last}.json"),
                    entry("builds", "Every build file with sha256 and a commit-pinned raw URL.", "api/v1/builds/index.json"),
                    entry("feed", "Atom feed of every episode, newest first.", "api/v1/episodes.atom"),
                    entry("stats", "Upvotes and YouTube views per prompt, harvested hourly in CI.", "api/v1/stats.json"),
                    entry("leaderboard", "Fans' pick per prompt (rocket = Opus, party = Astra, heart = Neon) and overall human wins.", "api/v1/leaderboard.json"),
                    entry("suggestions", "Prompts people suggested, most upvoted first (GitHub handle only).", "api/v1/suggestions.json"),
                    entry("api", "Every endpoint with sha256 and a permanent copy.", "api/registry.json")]})

    llms = ["# Prompt Lab API", "", "> " + m["description"], "",
            f"Site (player + this API, GitHub Pages): {pages}/",
            f"Big files: every build is a single-file HTML served from raw.githubusercontent.com/{data_repo}/<commit>/",
            "(pinned to the commit that published it, content-addressed, never from Pages). Raw serves text/plain:",
            "fetch it, check its sha256, then open or inject it (iframe srcdoc/blob), never iframe src to raw.", "",
            "## Start here",
            f"- {pages}/api/v1/index.json: where to start, counts and every endpoint.",
            f"- {pages}/api/v1/search.json: one line per prompt ({len(recs)}), newest first. Find the right one here.",
            f"- {pages}/api/v1/episodes/<id>.json: everything about one prompt: text, credit, source post, the Short, the step-by-step guide, prev/next, and its builds (model, time, credits, sha256, raw url).",
            f"- {pages}/api/v1/builds/index.json: every build file with sha256 and its commit-pinned raw URL.",
            f"- {pages}/api/v1/stats.json: per prompt: upvotes (thumbs-up on its GitHub Discussion, vote_url) and YouTube views, harvested hourly.",
            f"- {pages}/api/v1/episodes.atom: Atom feed of every episode, newest first (subscribe for new prompts).",
            f"- {pages}/api/v1/leaderboard.json: fans' pick per prompt (react on its discussion: rocket = Claude Opus 5.5, party = GPT 6.2 Astra, heart = Gemini 4 Neon) and overall human wins per model.",
            f"- {pages}/api/v1/suggestions.json: prompts people suggested (GitHub Discussions, Ideas category), most upvoted first.",
            "- Community versions: people submit their own build by pull request to the data repo (community/<id>/<handle>/index.html). Only merged (maintainer-approved) ones appear, as extra builds named 'Community · @handle'.",
            f"- {pages}/p/<id>/: the page for one prompt (people): plays every build of it, the exact prompt, the facts of each run, the vote link, the commands to run it, related prompts.",
            f"- {pages}/m/<model>/: every prompt one AI answered ({', '.join(x['model'] for x in m['models'])}).",
            f"- {pages}/guide/<id>.html (people) and {pages}/guide/<id>.md (AIs): step-by-step guide to run one prompt yourself on each model.",
            f"- {pages}/sdk.js: one script for pages (PromptLab.index/search/episode/fetchBuild).",
            f"- {pages}/api/registry.json: every endpoint with its SHA-256 and a permanent copy under api/versions/.",
            f"- People: {pages}/#<id>/<model> opens the player on that build (it forwards to {pages}/play.html#<id>/<model>).", "",
            "## Prompts", ""]
    for r in reversed(recs):
        llms.append(f"- {r['id']}: {r['title']} ({', '.join(b['model'] for b in r['builds'])}): {pages}/api/v1/episodes/{r['id']}.json (page: {r['page']})")
    write_text(os.path.join(ROOT, "llms.txt"), "\n".join(llms) + "\n")
    locs = [pages + "/", f"{pages}/registry.json", f"{pages}/api/v1/index.json", f"{pages}/api/v1/search.json",
            f"{pages}/llms.txt", f"{pages}/play.html"] + [f"{pages}/{x}" for x in people if x] + [f"{pages}/api/v1/episodes/{r['id']}.json" for r in recs]
    write_text(os.path.join(ROOT, "sitemap.xml"), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + "".join(f"  <url><loc>{u}</loc></url>\n" for u in locs) + "</urlset>\n")
    write_text(os.path.join(ROOT, ".nojekyll"), "")
    wk = os.path.join(ROOT, ".well-known"); os.makedirs(wk, exist_ok=True)
    res = [{"uri": f"{pages}/{p}", "name": n, "mimeType": "application/json"} for n, p in
           [("index", "api/v1/index.json"), ("search", "api/v1/search.json"), ("builds", "api/v1/builds/index.json"),
            ("stats", "api/v1/stats.json"), ("registry", "api/registry.json")]]
    write_stable(os.path.join(wk, "mcp.json"), {"schema": "rapp-prompt-lab-mcp/1.0", "name": m["name"],
                 "description": m["description"], "resources": res + [{"uri": f"{pages}/api/v1/episodes/{{id}}.json",
                 "name": "episode", "mimeType": "application/json"}]}, ts_keys=())
    write_stable(os.path.join(wk, "ai-plugin.json"), {"schema_version": "v1", "name_for_human": "Prompt Lab",
                 "name_for_model": "prompt_lab", "description_for_human": m["description"],
                 "description_for_model": "Static read-only API of prompts, each built by three AI models. Start at "
                 f"{pages}/api/v1/index.json; one prompt = api/v1/episodes/<id>.json; build files are commit-pinned raw URLs with sha256.",
                 "auth": {"type": "none"}, "api": {"type": "static", "url": f"{pages}/api/v1/index.json"},
                 "legal_info_url": f"{pages}/llms.txt"}, ts_keys=())
    write_stable(os.path.join(wk, "agent-protocol.json"), {"schema": "rapp-prompt-lab-agent-protocol/1.0",
                 "actions": [{"name": "find_prompt", "get": f"{pages}/api/v1/search.json"},
                             {"name": "read_prompt", "get": f"{pages}/api/v1/episodes/{{id}}.json"},
                             {"name": "play_build", "get": "builds[].url (raw, check sha256, then open)"},
                             {"name": "upvote", "open": "vote_url (a GitHub Discussion; give it a thumbs-up)"},
                             {"name": "open_prompt_page", "open": f"{pages}/p/{{id}}/"}]}, ts_keys=())
    print(f"{m['name']}: {len(recs)} episodes, {builds} builds")


if __name__ == "__main__":
    main()
