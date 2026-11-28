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


def main():
    m = json.load(open(os.path.join(ROOT, "manifest.json")))
    sp = os.path.join(ROOT, "api", "v1", "stats.json")
    old = json.load(open(sp)) if os.path.exists(sp) else {}
    nums = [e["vote_number"] for e in m["episodes"] if e.get("vote_number")]
    up = {}
    if nums and os.environ.get("GITHUB_TOKEN"):
        body = " ".join(f'd{n}:discussion(number:{n}){{reactionGroups{{content reactors{{totalCount}}}}}}' for n in nums)
        repo = gql('{repository(owner:"airaptr",name:"prompt-lab"){' + body + '}}')["data"]["repository"]
        for n in nums:
            g = (repo.get(f"d{n}") or {}).get("reactionGroups") or []
            up[n] = sum(x["reactors"]["totalCount"] for x in g if x["content"] == "THUMBS_UP")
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
    print(f"stats: {len(eps)} episodes, {sum(x['upvotes'] or 0 for x in eps.values())} upvotes, "
          f"{sum(x['views'] or 0 for x in eps.values())} views")


if __name__ == "__main__":
    main()
