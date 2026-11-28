#!/usr/bin/env python3
"""Prompt Lab static API build: the ONLY build (rapp-static-api/1.1). Idempotent, stable-write.

Input (the only hand-authored file): manifest.json - one record per episode; each build names its
content-addressed file in the DATA repo (airaptr/prompt-lab-data, no Pages, raw only) by sha256.
Output: registry.json, api/registry.json (+ api/versions/), api/v1/{index,search,status,badge}.json,
api/v1/episodes/<id>.json, api/v1/builds/index.json, api/v1/episodes.atom, llms.txt, sitemap.xml. search.json shards past 500. This Pages site stays tiny; the build bytes never live here.
Scale: the player reads index.json + one episode record at a time, never the whole list.
Spec: https://github.com/kody-w/rapp-static-apis (SPEC.md)
"""
import json, os, datetime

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
                "deep_link": f"{pages}/#{e['id']}/{b['model']}"}

    V1 = os.path.join(ROOT, "api", "v1")
    recs = []
    for i, e in enumerate(eps):
        r = {"schema": "prompt-lab-episode/1.0", **{k: v for k, v in e.items() if k != "builds"},
             "seq": i + 1, "link": f"{pages}/#{e['id']}",
             "prev": eps[i - 1]["id"] if i else None, "next": eps[i + 1]["id"] if i + 1 < len(eps) else None,
             "builds": [build_rec(e, b) for b in e["builds"]]}
        recs.append(r)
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
                "link": r["link"], "short_url": r.get("short_url")}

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
        "models": m["models"],
        "start": ["Find a prompt in api/v1/search.json (newest first).",
                  "Read its api/v1/episodes/<id>.json: prompt, credit, Short, guide, and builds[].",
                  "Fetch a builds[].url (raw, pinned to a commit), check its sha256, open the HTML.",
                  "People: send them to <pages>/#<id>/<model>; the player does the same steps."],
        "endpoints": {"search": "api/v1/search.json", "episode": "api/v1/episodes/{id}.json",
                      "builds": "api/v1/builds/index.json", "feed": "api/v1/episodes.atom",
                      "stats": "api/v1/stats.json (upvotes + YouTube views per episode, harvested hourly in CI)", "status": "api/v1/status.json",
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
                f'<summary>{X((r.get("verdict") or r.get("hook_title") or r["title"]) + " (" + ", ".join(b["model"] for b in r["builds"]) + ")")}</summary></entry>')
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
        "player": {"url": pages + "/", "deep_link": pages + "/#<id>/<model>", "sdk": f"{pages}/sdk.js"},
        "entries": [entry("index", "Where to start, counts and every endpoint.", "api/v1/index.json"),
                    entry("search", "One line per prompt, newest first.", "api/v1/search.json"),
                    entry("episodes", "Everything about one prompt (api/v1/episodes/<id>.json).",
                          f"api/v1/episodes/{last}.json"),
                    entry("builds", "Every build file with sha256 and a commit-pinned raw URL.", "api/v1/builds/index.json"),
                    entry("feed", "Atom feed of every episode, newest first.", "api/v1/episodes.atom"),
                    entry("stats", "Upvotes and YouTube views per prompt, harvested hourly in CI.", "api/v1/stats.json"),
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
            f"- {pages}/sdk.js: one script for pages (PromptLab.index/search/episode/fetchBuild).",
            f"- {pages}/api/registry.json: every endpoint with its SHA-256 and a permanent copy under api/versions/.",
            f"- People: {pages}/#<id>/<model> opens the player on that build.", "",
            "## Prompts", ""]
    for r in reversed(recs):
        llms.append(f"- {r['id']}: {r['title']} ({', '.join(b['model'] for b in r['builds'])}): {pages}/api/v1/episodes/{r['id']}.json")
    write_text(os.path.join(ROOT, "llms.txt"), "\n".join(llms) + "\n")
    locs = [pages + "/", f"{pages}/registry.json", f"{pages}/api/v1/index.json", f"{pages}/api/v1/search.json",
            f"{pages}/llms.txt"] + [f"{pages}/api/v1/episodes/{r['id']}.json" for r in recs]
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
                             {"name": "upvote", "open": "vote_url (a GitHub Discussion; give it a thumbs-up)"}]}, ts_keys=())
    print(f"{m['name']}: {len(recs)} episodes, {builds} builds")


if __name__ == "__main__":
    main()
