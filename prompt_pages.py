#!/usr/bin/env python3
"""The pages people open: the front page (index.html), one page per prompt (p/<id>/) and one per AI (m/<model>/).

build.py calls write_all() with the same records it writes to api/v1/episodes, so a page cannot disagree with
the API. No network, nothing to install, and the same input always gives the same bytes.
Text from a record is data: E() puts it into HTML, J() into a script tag. It never goes in raw.

Two optional inputs besides the records: stills/stills.json (made by tools/stills.py) and shorts/shorts.json.
"""
import collections, datetime, hashlib, html, json, math, os, re

from harvest_stats import PICK

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = "https://github.com/airaptr/prompt-lab"
EMOJI = {"ROCKET": "\U0001F680", "HOORAY": "\U0001F389", "HEART": "\u2764\uFE0F", "LAUGH": "\U0001F604", "EYES": "\U0001F440"}
REACT = {model: EMOJI.get(name, "") for name, model in PICK.items()}   # model -> the emoji that votes for it
NUMBER = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}
RELATED = 4


def E(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def J(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def write_text(path, text):
    old = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    if old != text:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def load(rel, default):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def run_command(model, prompt, note):
    """The shell command that repeats a run. The guides use it too."""
    full = prompt + ("\n\n" + note if note else "")
    return f"copilot --model {model} --allow-all-tools --no-ask-user -p '" + full.replace("'", "'\"'\"'") + "'"


# ---------------------------------------------------------------- words, themes, related prompts

# The opening lines our own prompts share. They say how to build, not what, so they are skipped when quoting.
SHARED = re.compile(
    r"^(?:Build ONE self-contained index\.html \(inline CSS and JS; three\.js from a CDN is allowed\)\."
    r"|It must play by itself with no input, look finished within 2 seconds of loading, and run smoothly on a laptop\."
    r"|Never wait for a click(?: or a file)? to start(?:, and keep the picture moving the whole time)?\."
    r"|Build this:)\s*", re.I)
LEAD = re.compile(
    r"^(?:build|create|write|make|generate)\b[^.:]{0,40}?\b(?:self-contained|single)\b[^.:(]{0,40}?(?:html file|html page|index\.html)"
    r"(?:\s*\([^)]*\))?(?:\s+(?:named|using|in|with)\s+(?:three\.js|game\.html)[^,:]{0,12}?)?"
    r"\s*(?::|,|with (?=an? )|of (?=an? )|for (?=an? )|showing|that renders|that plays|that)\s*", re.I)
STOP = set("""a an the and or of in on at to for from with without into onto over under by as is are be it its this that these those
you your i we our they their them he she his her not no never only just very more most all any each every one two three four five six ten
first second while then than so but if when where which who what how why there here build make create write render draw using use uses used
made showing shown shows show seen set get keep want let like please add put single self contained html file index js css javascript inline
cdn webgl canvas code web page browser app scene interactive animated animation cinematic photorealistic realistic load loading loaded
external libraries library assets asset step everything entire entirely through real time finished polished piece screen full viewport camera
view must should can may will would could do does done has have had been being also about around across up down out off back between same new
small tiny big large little slow slowly smooth smoothly model models ai ais prompt post video play plays playing itself run runs running
input laptop original whole rebuild called name exact exactly style high quality detail detailed""".split())

# Every prompt gets one theme: the one whose words it uses most, title words counting most. A record can name its own with "theme".
THEMES = [
    ("games", "Games", r"games?|pinball|shooter|racing|race|racer|dungeon|metroidvania|rpg|defense|survival|civilization|levels?|mission|console|dodg\w*|enem\w+|arcade|fps|fighter|crossing"),
    ("space", "Space", r"space|planet\w*|galax\w+|stars?|mars|moon|solar|orbit|rocket|saturn\w*|jupiter|black hole|spacecraft|starship|eclipse|cosmic|universe|omniverse"),
    ("animals", "Animals", r"goat|penguins?|koi|clownfish|jellyfish|squid|ants?|gulls?|dino\w*|t-rex|butterfl\w+|horse|duck|cat|reef|aquarium|sea creatures|whale|camels?|creatures?|coral"),
    ("science", "How things work", r"engine|motor|circuit|pendulums?|virus\w*|currents|ferrofluid|fusion|marbles?|watch|forge|blacksmith|glassblower\w*|electronics|explain\w*|how an?|neural|steganography|atlas|gears?|clockwork|orrery|chain reaction|vacuum tubes|wind tunnel|factory|game of life|cellular|species|digital life"),
    ("apps", "Apps and tools", r"app|tool|dashboard|configurator|desktop|landing page|studio|daw|composer|workstation|picker|control room|widgets?|chat|photobooth|emulat\w+|second brain|blueprint|companion|hub|pc"),
    ("rides", "Cars, trains, boats", r"cars?|trains?|truck|boats?|sailboats?|speedboat|ship|convertible|airplane|submarine|gunship|jet|driv\w+|cyclist|railway|locomotive|subway|viaduct"),
    ("places", "Places", r"city|town|village|street|alley|london|hollywood|new york|cathedral|sagrada|castle|loft|office|museum|pool|home|house|hall|fountain|carousel|island|atlantis|station|portal|skyline|elevator"),
    ("nature", "Nature", r"(?<!pendulum )waves?|beach|storm|tornado|lightning|rain|raindrops?|snow|snowy|blizzard|geyser|wildfire|forest|lake|hills?|leaves|autumn|sunrise|sunset|desert|pond|landscape|nature|wind|ocean|sea|water|underwater|mountains?|flowers?|garden|balloons?"),
    ("art", "Film and art", r"painting|painted|film|dance|music video|video|edit|mandala|kaleidoscope|art|cartoon|masterpiece|character|ad|cellist|music box|history of|recursive|story|paper craft|swarm|nanobots?|robot"),
    ("closeup", "Up close", r"honey|toast|strawberry|ice cream|whiskey|glass|lava lamp|rubber duck|bubbles?|fireplace|drop|jelly|gummy|window|snow globe|bottle|melt\w*"),
]
THEME_NAME = {k: n for k, n, _ in THEMES}
THEME_WORDS = [(k, re.compile(r"\b(?:" + rx + r")\b")) for k, _, rx in THEMES]


def core(prompt):
    p = prompt.strip()
    while True:
        q = SHARED.sub("", p, count=1).lstrip()
        if q == p:
            return p
        p = q


def stem(w):
    if len(w) > 4 and w.endswith("ies"): return w[:-3] + "y"
    for end in ("ing", "ed"):
        if len(w) > len(end) + 2 and w.endswith(end):
            w = w[:-len(end)]
            return w[:-1] if len(w) > 3 and w[-1] == w[-2] else w
    if len(w) > 4 and w.endswith("es") and w[-3] in "shxz": return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"): return w[:-1]
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def tokens(s):
    s = s.lower().replace("\u2019", "'").replace("'s", "")
    return [stem(w) for w in re.findall(r"[a-z][a-z0-9']+", s) if w not in STOP and len(w) > 2]


def idea(r):
    """The hook without its ", three AIs" ending: the prompt's idea in one line."""
    return re.sub(r",\s*(?:\w+)\s+AIs$", "", r.get("hook_title") or r["title"])


def quote(r, n=140):
    """A piece of the prompt, word for word: the sentence that shares most with its title. A cut is marked with an ellipsis."""
    want = set(tokens(r["title"])) | set(tokens(idea(r)))
    best = None
    for line in re.split(r"\n|What the (?:whole )?original (?:app does|page shows on screen):", core(r["prompt"])):
        line = re.sub(r"^\s*(?:[#>*\u2022\u2192-]+|\d+[.)])\s*", "", line).strip()
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\u201c\"'(])", re.sub(r"^task:\s*", "", line)):
            s = re.sub(r"\s+", " ", s).strip()
            if len(s.split()) < 5:
                continue
            t = LEAD.sub("", s, count=1)
            if t != s and len(t) >= 25:
                s = "\u2026" + t
            hits = len(want & set(tokens(s[:n + 20])))
            if best is None or hits > best[0]:
                best = (hits, s)
    s = best[1] if best else re.sub(r"\s+", " ", core(r["prompt"]))
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(" ,;:-\u2013\u2014(") + "\u2026"


def theme(r):
    if r.get("theme") in THEME_NAME:
        return r["theme"]
    title, hook, body = r["title"].lower(), (r.get("hook_title") or "").lower(), core(r["prompt"])[:500].lower()
    score = {k: 5 * len(set(rx.findall(title))) + 2 * len(set(rx.findall(hook))) + min(3, len(set(rx.findall(body)))) for k, rx in THEME_WORDS}
    top = max(THEMES, key=lambda t: score[t[0]])[0]     # a tie goes to the theme listed first
    return top if score[top] else "art"


def related(recs, n=RELATED):
    """For each prompt, the n others that share the most telling words (rare words count more), title words first."""
    vecs = {}
    for r in recs:
        c = collections.Counter()
        for text, weight in ((r["title"], 4), (idea(r), 2), (core(r["prompt"])[:500], .5)):
            for w in tokens(text):
                c[w] += weight
        for b in r["builds"]:
            for w in tokens(b.get("look") or ""):
                c[w] += .4
        vecs[r["id"]] = c
    seen = collections.Counter(w for c in vecs.values() for w in c)
    unit = {}
    for i, c in vecs.items():
        x = {w: (1 + math.log(k) if k >= 1 else k) * math.log((len(recs) + 1) / seen[w]) for w, k in c.items() if seen[w] > 1}
        size = math.sqrt(sum(v * v for v in x.values())) or 1
        unit[i] = {w: v / size for w, v in x.items()}
    by = {r["id"]: r for r in recs}
    kind = {i: theme(r) for i, r in by.items()}
    out = {}
    for i, a in unit.items():
        score = lambda j: round(sum(v * unit[j].get(w, 0) for w, v in sorted(a.items())) + (.08 if kind[i] == kind[j] else 0), 6)
        out[i] = [by[j] for j in sorted((j for j in unit if j != i), key=lambda j: (-score(j), -by[j]["ep"]))[:n]]
    return out


# ---------------------------------------------------------------- facts in plain words

def day(d, short=False):
    return f"{d.day} {d.strftime('%b' if short else '%B')} {d.year}"


def added(r):
    return datetime.datetime.strptime(r["added"][:10], "%Y-%m-%d") if r.get("added") else None


def posted(r):
    """An X post's number holds the moment it was posted, so its date needs no lookup."""
    m = re.search(r"^https://(?:x|twitter)\.com/[^/]+/status/(\d{15,})", r.get("source_url") or "")
    return datetime.datetime.fromtimestamp(((int(m.group(1)) >> 22) + 1288834974657) / 1000, datetime.timezone.utc) if m else None


def ours(r, pages):
    return (r.get("source_url") or "").rstrip("/") in ("", pages)


def source(r, pages):
    """(link text, url) for the source post, or None when the prompt is our own and there is no post."""
    if ours(r, pages):
        return None
    u = r["source_url"]
    when = posted(r)
    if when:
        return f"post on X, {day(when, True)}", u
    for host, text in (("reddit.com", "post on Reddit"), ("youtube.com", "video on YouTube"), ("youtu.be", "video on YouTube"), ("x.com", "post on X")):
        if re.match(r"https://(?:www\.)?" + re.escape(host) + "/", u):
            return text, u
    return "original page", u


def byline(r, pages, short=False):
    return ("Prompt Lab" if short else "Our own prompt") if ours(r, pages) else r["author"] if short else r["credit"]


def took(b):
    t = re.sub(r"(\d+)h", r"\1 h", b.get("time") or "")
    return re.sub(r"(\d+)s", r"\1 s", re.sub(r"(\d+)m", r"\1 min", t))


def seconds(b):
    n = {u: int(v) for v, u in re.findall(r"(\d+)([hms])", b.get("time") or "")}
    return n.get("h", 0) * 3600 + n.get("m", 0) * 60 + n.get("s", 0)


def facts(b):
    """Only what the record holds. A missing time or cost is said, not guessed."""
    out = [took(b)] if b.get("time") else []
    if b.get("credits"): out.append(f"{b['credits']} AI credits")
    if b.get("context"): out.append(f"{b['context']} context")
    if b.get("effort"): out.append(f"{b['effort']} effort")
    if not b.get("time") and not b.get("credits"): out.append("time and credits not recorded")
    return " \u00b7 ".join(out)


def one_try(b):
    return "" if b["model"].startswith("community") or b["name"].startswith("Community") else "One try, not picked from several."


def size(n):
    return f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def split_name(name):
    """'Claude Opus 5.5' -> ('Claude', 'Opus 5.5') for the two-line buttons."""
    a, _, b = name.partition(" ")
    return (a, b) if b else ("", a)


# ---------------------------------------------------------------- shared pieces of HTML

ICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' "
        "font-size='90'%3E%E2%9A%97%3C/text%3E%3C/svg%3E")
COUNTER = '<script data-goatcounter="https://airaptr.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>'


class Site:
    """What every page needs to know: addresses, the AIs, and which pictures and shorts exist."""

    def __init__(self, m, recs):
        self.m, self.recs = m, recs
        self.pages = m["pages_base"].rstrip("/")
        self.models = [x["model"] for x in m["models"]]
        self.names = {x["model"]: x["name"] for x in m["models"]}
        self.by = {r["id"]: r for r in recs}
        self.stills = {k: v for k, v in load("stills/stills.json", {}).get("stills", {}).items()
                       if os.path.exists(os.path.join(ROOT, v["file"]))}
        self.shorts = {k: v for k, v in load("shorts/shorts.json", {}).items() if isinstance(v, dict) and v.get("mp4")}
        self.near = related(recs)
        self.year = max([r.get("added", "")[:4] for r in recs] + [""])
        self.ver = {f: hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest()[:8] for f in ("site.css", "site.js", "sdk.js")}

    def tone(self, model):
        return f"ai{self.models.index(model) % 6}" if model in self.models else "aix"

    def still(self, r, model=None):
        """(file, model that made it) of a prompt's picture, or of one AI's picture; None when there is none."""
        s = self.stills.get(r["id"])
        if not s: return None
        if model is None or s["model"] == model: return s["file"], s["model"]
        one = s.get("each", {}).get(model)
        return (one["file"], model) if one and os.path.exists(os.path.join(ROOT, one["file"])) else None

    def head(self, title, desc, path, up, image=None, image_alt="", kind="website", extra="", first=""):
        url, img = f"{self.pages}/{path}", f"{self.pages}/{image or 'stills/share.jpg'}"
        w, h = (480, 360) if image else (1200, 630)
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">{first}
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{E(url)}">
<meta property="og:site_name" content="Prompt Lab">
<meta property="og:type" content="{kind}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(url)}">
<meta property="og:image" content="{E(img)}">
<meta property="og:image:width" content="{w}">
<meta property="og:image:height" content="{h}">
<meta property="og:image:alt" content="{E(image_alt or 'Prompt Lab: same prompt, three AIs, one try each')}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#fbfbfd" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0c0c12" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{ICON}">
<link rel="alternate" type="application/atom+xml" title="Prompt Lab episodes" href="{up}api/v1/episodes.atom">{extra}
<link rel="stylesheet" href="{up}site.css?v={self.ver['site.css']}">
<script>document.documentElement.className = 'js'</script>
</head>
"""

    def top(self, up, here=""):
        ais = "".join(f'<a href="{up}m/{E(x)}/"{" aria-current=page" if x == here else ""}>{E(split_name(self.names[x])[1])}</a>' for x in self.models)
        return f"""<a class="skip" href="#main">Skip to the page</a>
<header class="top"><a class="logo" href="{up or './'}"><span aria-hidden="true">&#9879;</span> Prompt Lab</a>
<nav aria-label="Site"><a href="{up or './'}#all">All prompts</a><span class="ais">{ais}</span><button type="button" class="needs-js" data-random="{up}">Surprise me</button></nav></header>
"""

    def foot(self, up, more=""):
        return f"""<footer class="foot">
<p><b>How it works.</b> We give one prompt to {NUMBER.get(len(self.models), len(self.models))} AIs, word for word, once each, and publish whatever comes back. We don&rsquo;t pick the best of several tries and we don&rsquo;t name a winner. Times and AI credits are the ones recorded for each run.</p>
<p><a href="{REPO}/discussions/new?category=ideas">Suggest a prompt</a> &middot; <a href="{up or './'}#all">All prompts</a> &middot; <a href="{up}play.html">Full-screen player</a> &middot; <a href="{up}llms.txt">Data for AIs</a> &middot; <a href="{up}api/v1/episodes.atom">Feed</a> &middot; <a href="{REPO}">Code</a>{more}</p>
</footer>
<div id="toast" role="status" aria-live="polite"></div>
<script src="{up}sdk.js?v={self.ver['sdk.js']}"></script>
<script src="{up}site.js?v={self.ver['site.js']}"></script>
{COUNTER}
</body>
</html>
"""

    # a prompt with no picture yet shows its own words, big, on its theme's colour
    def words(self, r, text=None, n=110):
        text = text or quote(r, n)
        length = "s" if len(text) < 60 else "m" if len(text) < 95 else "l"
        return f'<span class="words {length} t-{theme(r)}"><q>{E(text)}</q></span>'

    def card(self, r, up, eager=False):
        pic = self.still(r)
        if pic:
            made = split_name(self.names.get(pic[1], pic[1]))[1]
            face = (f'<img src="{up}{E(pic[0])}" width="480" height="360" alt="" decoding="async"{"" if eager else " loading=lazy"}>'
                    f'<span class="by {self.tone(pic[1])}">{E(made)}</span>')
        else:
            face = self.words(r)
        when = day(added(r), True) if added(r) else ""
        if when.endswith(self.year): when = when[:-5]     # this year goes without saying
        return (f'<a href="{up}p/{r["id"]}/"><span class="pic">{face}</span><b>{E(r["title"])}</b>'
                f'<small>{E(byline(r, self.pages, short=True))}{" &middot; " + when if when else ""}</small></a>')

    # ------------------------------------------------------------ the live stage

    def build(self, r, b, up, label=None):
        pic = self.still(r, b["model"])
        a, z = label or split_name(b["name"])
        return {"id": r["id"], "model": b["model"], "name": b["name"], "a": a, "z": z, "tone": self.tone(b["model"]),
                "url": b["url"], "sha256": b["sha256"], "path": b["path"], "bytes": b["bytes"], "title": r["title"],
                "look": b.get("look") or "", "line": facts(b) + (". " + one_try(b) if one_try(b) else "."),
                "still": up + pic[0] if pic else "", "play": f"{up}play.html#{r['id']}/{b['model']}"}

    def poster(self, b, eager=True):
        if b["still"]:
            return (f'<img src="{E(b["still"])}" width="480" height="360" alt="{E("What " + b["name"] + " built: " + b["look"])}"'
                    f' decoding="async"{" fetchpriority=high" if eager else ""}>')
        return f'<span class="words m {b["tone"]}"><small>{E(b["name"])} made</small>{E(b["look"] or b["title"])}</span>'

    def stage(self, b):
        return f"""<div class="stage {b['tone']}" data-state="still">
<div class="poster">{self.poster(b)}</div>
<a class="over needs-js" href="{E(b['play'])}"><span class="chip">Play</span></a>
<p class="say" role="status"></p>
</div>"""

    def switch(self, builds, first, short=False, name="Choose whose build to play"):
        pics = all(b["still"] for b in builds) and (not short or short.get("poster"))
        img = lambda src: f'<img src="{E(src)}" alt="" width="480" height="360" decoding="async">' if pics else ""
        film = f'<button type="button" class="film" data-short aria-pressed="true">{img(short.get("poster"))}<small>Watch</small><b>Short</b></button>' if short else ""
        return f'<div class="switch needs-js{" pics" if pics else ""}" role="group" aria-label="{name}">{film}' + "".join(
            f'<button type="button" class="{b["tone"]}" data-i="{i}" aria-pressed="{"true" if i == first and not short else "false"}">{img(b["still"])}'
            f'<small>{E(b["a"])}</small><b>{E(b["z"])}</b></button>' for i, b in enumerate(builds)) + "</div>"

    def lab(self, sets, up, film="", short=None, says="", tools="", side_by_side=False, name="Choose whose build to play"):
        """The switch, the stage and what is said about the build on it. site.js runs it; sets[0] is what it starts with."""
        s = sets[0]; b = s["builds"][s["first"]]
        return f"""<section class="lab{' has-short' if film else ''}" data-base="{up}" data-view="{'short' if film else 'live'}"{' data-together' if side_by_side else ''} aria-label="The results, playing">
{says}{self.switch(s['builds'], s['first'], short, name)}
{film}<div class="live">
{self.stage(b)}
</div>
<div class="under"><p class="made"><b>{E(b['name'])}</b> <span class="look">{E(b['look'])}</span> <span class="line">{E(b['line'])}</span></p>
<p class="tools needs-js">{tools}<a data-full href="{E(b['play'])}">Full screen</a></p></div>
<noscript><p class="note">The results are small programs, so they need JavaScript to play here. Everything else on this page works without it.</p></noscript>
<script type="application/json">{J(sets)}</script>
</section>
"""

    def copy(self, target, label, done, event):
        return f'<button type="button" class="btn needs-js" data-copy="{target}" data-done="{E(done)}" data-event="{E(event)}">{E(label)}</button>'


# ---------------------------------------------------------------- one page per prompt

def short_film(site, r, up):
    """The vertical film, when shorts/shorts.json has one. A path instead of an https URL is for local testing:
    the page keeps it hidden unless it is opened on this computer, because films are not in this repo."""
    s = site.shorts.get(r["id"])
    if not s: return "", None
    web, poster = s["mp4"].startswith("https://"), s.get("poster") or ""
    if poster and not poster.startswith("https://"): poster = up + poster
    sec = f"{float(s['seconds']):.0f} seconds" if s.get("seconds") else ""
    html_ = f"""<figure class="short"{'' if web else ' data-local hidden'}>
<video src="{E(s['mp4'] if web else up + s['mp4'])}"{f' poster="{E(poster)}"' if poster else ''} muted loop playsinline controls preload="{'metadata' if web else 'none'}" aria-label="{E('Short film: ' + (s.get('title') or r['title']))}"></video>
<button type="button" class="sound needs-js">Tap for sound</button>
<figcaption>{E(s.get('title') or r['title'])}{', ' + sec if sec else ''}</figcaption>
</figure>
"""
    return html_, {"poster": poster, "url": s["mp4"] if web else ""}


def prompt_page(site, r):
    up, pages = "../../", site.pages
    n = NUMBER.get(len(r["builds"]), str(len(r["builds"])))
    names = [b["name"] for b in r["builds"]]
    pic, src, when = site.still(r), source(r, pages), added(r)
    builds = [site.build(r, b, up) for b in r["builds"]]
    first = next((i for i, b in enumerate(r["builds"]) if pic and b["model"] == pic[1]), 0)
    desc = f"One prompt, {n} AIs, one try each: {', '.join(names[:-1])} and {names[-1]}. Play what each one built, right in your browser." if len(names) > 1 \
        else f"One prompt, one try: play what {names[0]} built, right in your browser."
    made = next((b for b in builds if pic and b["model"] == pic[1]), None)

    by = [f'<span>{E(byline(r, pages))}</span>']
    if src: by.append(f'<a href="{E(src[1])}">{E(src[0])}</a>')
    if when: by.append(f'<span>added {"here " if src else ""}{day(when, True)}</span>')

    tools = '<button type="button" data-again>Start again</button>'
    if len(builds) > 1: tools += f'<button type="button" data-all>All {n} at once</button>'
    if r.get("video_id"): tools += f'<a href="{E(r["short_url"])}">Short on YouTube</a>'
    rows = "".join(f"""<li class="{b['tone']}"><h3><a href="{up}m/{E(b['model'])}/">{E(b['name'])}</a></h3>
<p>{E(b['look'])}</p>
<p class="line">{E(b['line'])}</p>
<p><a href="{E(b['play'])}">Open it full screen</a></p></li>
""" for b in builds)

    picks = "".join(f'<li class="{b["tone"]}"><span aria-hidden="true">{REACT[b["model"]]}</span> {E(b["name"])} <span class="votes" data-votes="{E(b["model"])}"></span></li>'
                    for b in builds if REACT.get(b["model"]))
    vote = f"""<section id="vote"><h2>Which one won?</h2>
<p>You decide. We never pick a winner. This prompt has its own post on GitHub: open it and react with the emoji of the build you like best.</p>
<ul class="picks" data-leader="{up}api/v1/leaderboard.json" data-id="{r['id']}">{picks}</ul>
<p class="row"><a class="btn hot" href="{E(r['vote_url'])}">Vote on this prompt&rsquo;s post</a> <span class="fine" data-tally>You need a free GitHub account to react.</span></p></section>
""" if r.get("vote_url") else ""

    note = site.m.get("prompt_note", "")
    cmds = "".join(f"""<div class="cmd {b['tone']}"><div class="row"><b>{E(b['name'])}</b>{site.copy(f'#cmd{i}', 'Copy the command', 'Command for ' + b['name'] + ' copied', 'copy-command/' + r['id'])}</div>
<pre id="cmd{i}" tabindex="0" role="region" aria-label="Command for {E(b['name'])}">{E(run_command(b['model'], r['prompt'], note))}</pre></div>
""" for i, b in enumerate(builds) if b["tone"] != "aix")

    long = len(r["prompt"]) > 900 or r["prompt"].count("\n") > 14
    more = "".join(f"<li>{site.card(x, up)}</li>" for x in site.near[r["id"]])
    turn = "".join(f'<a class="{c}" href="{up}p/{x["id"]}/"><small>{t}</small> {E(x["title"])}</a>'
                   for c, t, x in (("newer", "Newer", site.by.get(r.get("next"))), ("older", "Older", site.by.get(r.get("prev")))) if x)
    film, short = short_film(site, r, up)

    return site.head(f"{r['title']}: one prompt, {n} AIs", desc, f"p/{r['id']}/", up, pic and pic[0],
                     f"What {made['name']} built: {made['look']}" if made else "", "article",
                     f'\n<link rel="alternate" type="application/json" href="{up}api/v1/episodes/{r["id"]}.json">'
                     f'\n<link rel="alternate" type="text/markdown" href="{up}guide/{r["id"]}.md">'
                     + (f'\n<meta property="og:video" content="{E(short["url"])}">' if short and short["url"] else "")
                     ) + f"""<body class="prompt-page">
{site.top(up)}<main id="main">
<header class="intro">
<h1>{E(r['title'])}</h1>
<p class="sum">Same prompt, {n} AIs, one try each.</p>
<p class="byline">{' &middot; '.join(by)}</p>
</header>
{site.lab([{"id": r["id"], "title": r["title"], "first": first, "builds": builds}], up, film, short, tools=tools)}
<section id="prompt"><h2>The exact prompt</h2>
<div class="said{' long' if long else ''}"><pre id="prompt-text" dir="auto">{E(r['prompt'])}</pre></div>
<p class="row">{site.copy('#prompt-text', 'Copy the prompt', 'Prompt copied', 'copy-prompt/' + r['id'])}{'<button type="button" class="btn quiet needs-js" data-unfold>Show all of it</button>' if long else ''}</p>
<p class="fine">Every AI also got this same short note at the end: &ldquo;{E(note)}&rdquo;</p></section>
<section id="facts"><h2>What each AI made of it</h2>
<ul class="facts">
{rows}</ul></section>
{vote}<section id="run"><h2>Run it yourself</h2>
<ol class="steps">
<li>Install <a href="https://github.com/github/copilot-cli">GitHub Copilot CLI</a>, type <code>copilot</code> in a terminal and sign in once.</li>
<li>Make one empty folder per AI, open a terminal in it and paste that AI&rsquo;s command. The prompt and our note are already inside.</li>
<li>Open the <code>index.html</code> it writes, and put yours next to ours.</li>
</ol>
{cmds}<p class="fine">The same steps on a page you can print: <a href="{up}guide/{r['id']}.html">step-by-step guide</a>. For your own AI: <a href="{up}guide/{r['id']}.md">plain text version</a>.</p></section>
<section id="more"><h2>More like this</h2>
<ul class="grid">{more}</ul></section>
<nav class="turn" aria-label="Next prompts">{turn}</nav>
</main>
{site.foot(up)}"""


# ---------------------------------------------------------------- the front page

def featured(site):
    """The prompts to show first: the ids in the manifest's "featured" list, else the newest that have a picture."""
    picked = [site.by[i] for i in site.m.get("featured", []) if i in site.by]
    return picked or [r for r in reversed(site.recs) if site.still(r)][:4] or list(reversed(site.recs))[:4]


def more_words(r, shown):
    """What the search box should find besides the words already on the card: each word of the prompt once, fillers left out."""
    split = lambda t: re.findall(r"[^\W_]+", t.lower())
    have = set(split(shown))
    return " ".join(dict.fromkeys(w for w in split(idea(r) + " " + core(r["prompt"])[:600])
                                  if w not in have and w not in STOP and (len(w) > 2 or re.search(r"\d", w))))


def filters(site, recs, model=None):
    count = collections.Counter(theme(r) for r in recs)
    chips = f'<button type="button" data-theme="" aria-pressed="true">All <i>{len(recs)}</i></button>' + "".join(
        f'<button type="button" data-theme="{k}" aria-pressed="false">{E(n)} <i>{count[k]}</i></button>' for k, n, _ in THEMES if count[k])
    ai = "" if model else ('<label class="pick"><span>AI</span><select data-ai><option value="">Any AI</option>' + "".join(
        f'<option value="{E(x)}">{E(site.names[x])}</option>' for x in site.models) + "</select></label>")
    return f"""<form class="find needs-js" role="search" onsubmit="return false">
<div class="row"><label class="seek"><span class="sr">Search the prompts</span><input type="search" name="q" placeholder="Search: train, ocean, game&hellip;" autocomplete="off" enterkeyhint="search"></label>{ai}</div>
<div class="chips" role="group" aria-label="Theme">{chips}</div>
<p class="fine" data-found role="status"></p>
</form>"""


FORWARD = ("\n<script>(function(){function go(){if(/^#ep\\d/.test(location.hash)){document.documentElement.style.visibility='hidden';"
           "location.replace('play.html'+location.search+location.hash)}}go();addEventListener('hashchange',go)})()</script>")


def front_page(site):
    recs = list(reversed(site.recs)); up = ""
    n = NUMBER.get(len(site.models), str(len(site.models)))
    best = featured(site)
    sets = []
    for r in best:
        pic = site.still(r)
        sets.append({"id": r["id"], "title": r["title"], "words": quote(r, 160), "page": f"p/{r['id']}/",
                     "first": next((i for i, b in enumerate(r["builds"]) if pic and b["model"] == pic[1]), 0),
                     "builds": [site.build(r, b, up) for b in r["builds"]]})
    says = f"""<div class="ask"><small>The prompt</small><q data-words>{E(sets[0]['words'])}</q></div>
"""
    tools = ('<button type="button" class="hot" data-next>Show me another</button>' if len(sets) > 1 else "") \
        + f'<a data-page href="{E(sets[0]["page"])}">This prompt&rsquo;s page</a><button type="button" data-all>All {n} at once</button>'
    # what each AI made, in the order of site.models: search looks through it, and the AI filter shows it on the cards
    made = {r["id"]: [next((b.get("look") or "" for b in r["builds"] if b["model"] == x), None) for x in site.models] for r in recs}
    shown = lambda r: " ".join([r["title"], r["author"]] + [x or "" for x in made[r["id"]]])
    cards = "".join(f'<li data-id="{r["id"]}" data-theme="{theme(r)}" data-words="{E(more_words(r, shown(r)))}">{site.card(r, up, i < 4)}</li>\n'
                    for i, r in enumerate(recs))
    ais = "".join(f'<li class="{site.tone(x)}"><a href="m/{E(x)}/"><b>{E(site.names[x])}</b> <small>{sum(any(b["model"] == x for b in r["builds"]) for r in recs)} prompts answered</small></a></li>' for x in site.models)
    builds = sum(len(r["builds"]) for r in recs)
    return site.head(f"Prompt Lab: same prompt, {n} AIs, one try each",
                     f"We give one prompt to {n} AIs, word for word, once each. Play what every one of them built, right in your browser: {len(recs)} prompts so far.",
                     "", up, first=FORWARD) + f"""<body class="front">
{site.top(up)}<main id="main">
<header class="intro">
<h1><span>Same prompt,</span> <span>{n} AIs,</span> <span>one try each</span></h1>
<p class="sum">We type one prompt into {n} AIs, once each. What they build runs right here. Play with it.</p>
</header>
{site.lab(sets, up, says=says, tools=tools, side_by_side=True)}
<section id="all"><h2>All {len(recs)} prompts, newest first</h2>
{filters(site, recs)}
<ul class="grid" data-grid>
{cards}</ul>
<p class="row needs-js"><button type="button" class="btn" data-more hidden>Show all {len(recs)}</button></p>
<script type="application/json" id="made">{J({"ais": site.models, "made": made})}</script></section>
<section id="ais"><h2>The {n} AIs</h2><ul class="ais">{ais}</ul></section>
</main>
{site.foot(up)}"""


# ---------------------------------------------------------------- one page per AI

def model_page(site, model):
    up = "../../"; name = site.names[model]; tone = site.tone(model)
    mine = [(r, b) for r in reversed(site.recs) for b in r["builds"] if b["model"] == model]
    times = sorted(seconds(b) for _, b in mine if seconds(b))
    mid = times[len(times) // 2] if times else 0
    best = [(r, b) for r in featured(site) for b in r["builds"] if b["model"] == model]
    sets = [{"id": model, "title": name, "first": 0, "builds": [site.build(r, b, up, ("", r["title"])) for r, b in best]}]
    rows = []
    for r, b in mine:
        pic = site.still(r, model)
        face = f'<img src="{up}{E(pic[0])}" width="480" height="360" alt="" loading=lazy decoding="async">' if pic else f'<span class="words tile t-{theme(r)}" aria-hidden="true">{E(THEME_NAME[theme(r)])}</span>'
        rows.append(f'<li data-id="{r["id"]}" data-theme="{theme(r)}" data-words="{E(more_words(r, r["title"] + " " + (b.get("look") or "")))}">'
                    f'<a href="{up}p/{r["id"]}/#{E(model)}"><span class="pic">{face}</span><span class="txt"><b>{E(r["title"])}</b><span>{E(b.get("look") or "")}</span><small>{E(facts(b))}</small></span></a></li>\n')
    others = " &middot; ".join(f'<a href="{up}m/{E(x)}/">{E(site.names[x])}</a>' for x in site.models if x != model)
    half = f" Half of its timed runs took under {max(1, math.ceil(mid / 60))} minutes ({len(times)} of {len(mine)} runs have a recorded time)." if times else ""
    return site.head(f"{name}: {len(mine)} prompts, one try each", f"Every prompt {name} answered in Prompt Lab, {len(mine)} so far, one try each. Play what it built in your browser.",
                     f"m/{model}/", up, best and site.still(best[0][0], model) and site.still(best[0][0], model)[0],
                     f"What {name} built: {best[0][1].get('look')}" if best else "") + f"""<body class="model-page {tone}">
{site.top(up, model)}<main id="main">
<header class="intro">
<h1>{E(name)}</h1>
<p class="sum">{len(mine)} prompts, one try each, not picked from several.{half}</p>
<p class="byline">The same prompts by {others}</p>
</header>
{site.lab(sets, up, tools='<button type="button" data-again>Start again</button>', name="Choose a build to play")}
<section id="all"><h2>Every prompt it answered, newest first</h2>
{filters(site, [r for r, _ in mine], model)}
<ul class="list" data-grid>
{"".join(rows)}</ul>
<p class="row needs-js"><button type="button" class="btn" data-more hidden>Show all {len(mine)}</button></p></section>
</main>
{site.foot(up)}"""


def write_all(m, recs):
    """recs: the episode records, oldest first. Returns the site-relative paths of every page written."""
    site = Site(m, recs)
    out = [("", "index.html", front_page(site))]
    out += [(f"m/{x}/", f"m/{x}/index.html", model_page(site, x)) for x in site.models]
    out += [(f"p/{r['id']}/", f"p/{r['id']}/index.html", prompt_page(site, r)) for r in recs]
    for _, rel, text in out:
        write_text(os.path.join(ROOT, rel), text)
    return [path for path, _, _ in out]
