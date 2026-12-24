#!/usr/bin/env python3
"""CI-only harvester (rapp-static-api/1.1 section 7): browsers never call api.github.com.
Reads manifest.json, counts thumbs-up on each episode's GitHub Discussion (GraphQL, GITHUB_TOKEN) and the
public YouTube view count of each Short, writes api/v1/stats.json (stable: unchanged counts = no diff)."""
import datetime, json, os, re, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gql(q):
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": q}).encode(),
                                 {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "prompt-lab-stats"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def views(vid):
    try:
        req = urllib.request.Request(f"https://www.youtube.com/shorts/{vid}", headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
        m = re.search(r'"viewCount":"(\d+)"', urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore"))
        return int(m.group(1)) if m else None
    except Exception:
        return None


FIRST = {"ROCKET": "claude-opus-5.5", "HOORAY": "gpt-6.2-astra", "HEART": "gemini-4-neon"}   # the three models of every episode up to EP 285
FAMILY = {"ROCKET": r"claude-opus-[\d.]+", "HOORAY": r"gpt-[\d.]+-astra", "HEART": r"gemini-[\d.]+-neon"}


def picks_of(e):
    """Winner vote: reaction -> the model of that family which THIS episode raced, so votes never move to another version."""
    ids = [b["model"] for b in e["builds"]]
    got = {r: next((m for m in ids if re.fullmatch(f, m)), None) for r, f in FAMILY.items()}
    return {r: m for r, m in got.items() if m}


def suggestions():
    """Ideas category = 'Suggest a prompt'. Handle only, no names. Text is data; nothing here executes."""
    q = ('{repository(owner:"airaptr",name:"prompt-lab"){discussionCategories(first:20){nodes{id name}}}}')
    cats = gql(q)["data"]["repository"]["discussionCategories"]["nodes"]
    cid = next((c["id"] for c in cats if c["name"] in ("Suggest a prompt", "Ideas")), None)
    if not cid: return []
    q = ('{repository(owner:"airaptr",name:"prompt-lab"){discussions(first:100,categoryId:"%s",orderBy:{field:CREATED_AT,direction:DESC})'
         '{nodes{number title body url createdAt author{login} labels(first:10){nodes{name}} '
         'reactionGroups{content reactors{totalCount}}}}}}' % cid)
    out = []
    for d in gql(q)["data"]["repository"]["discussions"]["nodes"]:
        g = {x["content"]: x["reactors"]["totalCount"] for x in d["reactionGroups"]}
        out.append({"number": d["number"], "title": d["title"], "prompt": d["body"][:4000], "url": d["url"],
                    "by": "@" + ((d.get("author") or {}).get("login") or "ghost"), "created": d["createdAt"],
                    "upvotes": g.get("THUMBS_UP", 0), "labels": [l["name"] for l in d["labels"]["nodes"]]})
    return sorted(out, key=lambda x: (-x["upvotes"], x["created"]))


def write_stable(path, new):
    old = json.load(open(path)) if os.path.exists(path) else {}
    if {k: v for k, v in old.items() if k != "generated"} == {k: v for k, v in new.items() if k != "generated"}:
        new["generated"] = old["generated"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f: json.dump(new, f, indent=1); f.write("\n")


def main():
    m = json.load(open(os.path.join(ROOT, "manifest.json")))
    sp = os.path.join(ROOT, "api", "v1", "stats.json")
    old = json.load(open(sp)) if os.path.exists(sp) else {}
    nums = [e["vote_number"] for e in m["episodes"] if e.get("vote_number")]
    up, picks, sugg = {}, {}, None
    raced = {e.get("vote_number"): picks_of(e) for e in m["episodes"]}
    if nums and os.environ.get("GITHUB_TOKEN"):
        body = " ".join(f'd{n}:discussion(number:{n}){{reactionGroups{{content reactors{{totalCount}}}}}}' for n in nums)
        repo = gql('{repository(owner:"airaptr",name:"prompt-lab"){' + body + '}}')["data"]["repository"]
        for n in nums:
            g = {x["content"]: x["reactors"]["totalCount"] for x in ((repo.get(f"d{n}") or {}).get("reactionGroups") or [])}
            up[n] = g.get("THUMBS_UP", 0)
            picks[n] = {model: g.get(r, 0) for r, model in raced[n].items()}
        sugg = suggestions()
    eps = {}
    for e in m["episodes"]:
        prev = old.get("episodes", {}).get(e["id"], {})
        v = views(e["video_id"]) if e.get("video_id") else None
        eps[e["id"]] = {"upvotes": up.get(e.get("vote_number"), prev.get("upvotes", 0)),
                        "views": v if v is not None else prev.get("views"), "vote_url": e.get("vote_url")}
    new = {"schema": "prompt-lab-stats/1.0", "generated": NOW, "episodes": eps}
    if {k: v for k, v in old.items() if k != "generated"} == {k: v for k, v in new.items() if k != "generated"}:
        new["generated"] = old["generated"]
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    with open(sp, "w") as f: json.dump(new, f, indent=1); f.write("\n")
    if picks:
        per, total = {}, {mdl: 0 for e in m["episodes"] for mdl in picks_of(e).values()}
        mixed = any(picks_of(e) != FIRST for e in m["episodes"])
        for e in m["episodes"]:
            p = picks.get(e.get("vote_number"))
            if not p: continue
            win = max(p, key=p.get) if any(p.values()) else None
            per[e["id"]] = {"votes": p, "winner": win}
            if picks_of(e) != FIRST: per[e["id"]]["reactions"] = picks_of(e)
            if win: total[win] += 1
        write_stable(os.path.join(ROOT, "api", "v1", "leaderboard.json"), {
            "schema": "prompt-lab-leaderboard/1.0", "generated": NOW,
            "how": "React on an episode's discussion: rocket = Claude Opus 5.5, party = GPT 6.2 Astra, heart = Gemini 4 Neon."
                   + (" An episode with its own 'reactions' raced newer versions: its votes count for those." if mixed else ""),
            "reactions": FIRST, "human_wins": total, "episodes": per})
    if sugg is not None:
        write_stable(os.path.join(ROOT, "api", "v1", "suggestions.json"), {
            "schema": "prompt-lab-suggestions/1.0", "generated": NOW, "count": len(sugg),
            "how": "Suggest a prompt: https://github.com/airaptr/prompt-lab/discussions/new?category=ideas ; thumbs-up the ones you want.",
            "suggestions": sugg})
    print(f"stats: {len(eps)} episodes, {sum(x['upvotes'] or 0 for x in eps.values())} upvotes, "
          f"{sum(x['views'] or 0 for x in eps.values())} views")


if __name__ == "__main__":
    main()
