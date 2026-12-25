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


def lang(text):
    """A language tag for the few prompts that are not in English, so screen readers and fonts get them right."""
    return ' lang="ja"' if re.search("[\u3040-\u30ff]", text) else ' lang="zh"' if re.search("[\u4e00-\u9fff]", text) else ""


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
            if len(s.split()) < 5 or s == s.upper() or re.match(r"You are an? ", s):     # too short, a heading in capitals, or a role to play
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
    video = re.match(r"https://(?:www\.)?(?:youtube\.com|youtu\.be)/", u)
    post = re.match(r"https://(?:www\.)?(?:x\.com|twitter\.com|reddit\.com)/", u)
    return ("See the video" if video else "See the post" if post else "See the original"), u


def byline(r, pages, short=False):
    if ours(r, pages): return "Prompt Lab" if short else "Our own prompt"
    return r["author"] if short else re.sub(r"^Our prompt, idea from (.+)$", r"Idea from \1, worded by us", r["credit"])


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
    if not b.get("time") and not b.get("credits"): out.append("Time and credits not recorded")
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

COUNTER = '<script data-goatcounter="https://airaptr.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>'
BARS = '<path fill="{0}" d="M1 0h7v22H1z"/><path fill="{1}" d="M10 0h7v22h-7z"/><path fill="{2}" d="M19 0h7v22h-7z"/><path fill="{3}" d="M0 8h27v6H0z"/>'
LOGO = '<svg viewBox="0 0 27 22" aria-hidden="true">' + BARS.format("var(--c0)", "var(--c1)", "var(--c2)", "currentColor") + "</svg>"
ICON = "data:image/svg+xml," + ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='-2 -4 31 30'><path fill='#f3f0e7' d='M-2-4h31v30H-2z'/>"
                                + BARS.format("#ff7f50", "#3fd39d", "#8aa4ff", "#14120e").replace('"', "'") + "</svg>").replace("#", "%23").replace("<", "%3C").replace(">", "%3E")
PLAY = '<svg viewBox="0 0 13 15" aria-hidden="true"><path fill="currentColor" d="M0 0l13 7.5L0 15z"/></svg>'
ARROW = '<svg viewBox="0 0 20 16" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.6" d="M0 8h17M10.5 1.5L17 8l-6.5 6.5"/></svg>'
AGAIN = '<svg viewBox="0 0 20 15" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.6" d="M5.2 3.3A5.7 5.7 0 1 0 10 1.7"/><path fill="currentColor" d="M10.5-1.5v6.4L5 1.7z"/></svg>'
FULL = '<svg viewBox="0 0 20 15" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.6" d="M12.5 1.4h6v5M7.5 13.6h-6v-5M18.5 1.4l-6 4.6M1.5 13.6l6-4.6"/></svg>'
CLOSE = '<svg viewBox="0 0 20 15" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="3" d="M4.5 2l11 11M15.5 2l-11 11"/></svg>'
HOW = '<span class="touch">Touch {0} to play.</span> <span class="mouse">Click {0} to try it.</span>'     # site.css shows the one that fits


class Site:
    """What every page needs to know: addresses, the AIs, and which pictures and shorts exist."""

    def __init__(self, m, recs):
        self.m, self.recs = m, recs
        self.pages = m["pages_base"].rstrip("/")
        self.models = [x["model"] for x in m["models"]]
        self.names = {x["model"]: x["name"] for x in m["models"]}
        self.n = NUMBER.get(len(self.models), str(len(self.models)))
        self.by = {r["id"]: r for r in recs}
        self.stills = {k: v for k, v in load("stills/stills.json", {}).get("stills", {}).items()
                       if os.path.exists(os.path.join(ROOT, v["file"]))}
        self.shorts = {k: v for k, v in load("shorts/shorts.json", {}).items() if isinstance(v, dict) and v.get("mp4")}
        self.near = related(recs)
        self.year = max([r.get("added", "")[:4] for r in recs] + [""])
        self.ver = {f: hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest()[:8] for f in ("site.css", "site.js", "sdk.js")}
        # manifest "featured": the prompts to show first, chosen by a person
        self.best = [self.by[i] for i in m.get("featured", []) if i in self.by] or list(reversed(recs))[:4]

    def lane(self, model):
        return f"L{self.models.index(model) % 6}" if model in self.models else "Lx"

    def still(self, r, model=None, kind="each"):
        """(file, model that made it) of a prompt's picture, or of one AI's own picture; None when there is none.
        kind: "each" = 480x360, "tall" = a cut-out for a phone's narrow lanes, "loop" = the same, moving."""
        s = self.stills.get(r["id"])
        if not s: return None
        if model is None: return s["file"], s["model"]
        one = s.get(kind, {}).get(model, {}).get("file")
        if one and os.path.exists(os.path.join(ROOT, one)): return one, model
        return (s["file"], model) if s["model"] == model and kind == "each" else None

    def head(self, title, desc, path, up, image=None, image_alt="", kind="website", extra="", first=""):
        url, img = f"{self.pages}/{path}", f"{self.pages}/{image or 'stills/share.jpg'}"
        w, h = (480, 360) if image else (1200, 630)
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">{first}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}{"" if "Prompt Lab" in title else " &middot; Prompt Lab"}</title>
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
<meta property="og:image:alt" content="{E(image_alt or f'Prompt Lab: same prompt, {self.n} AIs, one try each')}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#f3f0e7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#131210" media="(prefers-color-scheme: dark)">
<link rel="preconnect" href="https://raw.githubusercontent.com" crossorigin>
<link rel="icon" href="{ICON}">
<link rel="alternate" type="application/atom+xml" title="Prompt Lab episodes" href="{up}api/v1/episodes.atom">{extra}
<link rel="stylesheet" href="{up}site.css?v={self.ver['site.css']}">
<script>document.documentElement.className = 'js'</script>
</head>
"""

    def top(self, up, skip="play"):
        home = up or "./"
        return f"""<a class="skip" href="#{skip}">Skip to the results</a>
<header class="bar"><a class="brand d" href="{home}">{LOGO}Prompt Lab</a>
<nav aria-label="Site"><a href="{home}#all">All prompts</a><button type="button" class="pause needs-js" aria-pressed="false" aria-label="Pause everything that moves"><i></i><span>Pause all</span></button></nav></header>
"""

    def foot(self, up):
        home = up or "./"
        return f"""<footer class="foot"><h2>How it works</h2>
<ol><li><b class="d">Someone has an idea</b>Often from a post, always with a link back to it. Or we write one ourselves.</li>
<li><b class="d">{self.n.capitalize()} AIs get the same words</b>{E(", ".join(self.names[x] for x in self.models[:-1]))} and {E(self.names[self.models[-1]])}. One try each, not picked from several. They always stand in this order; it is not a ranking.</li>
<li><b class="d">Whatever comes back goes up</b>We never name a winner. You can, on each prompt&rsquo;s own page.</li></ol>
<nav aria-label="More"><a href="{home}#all">All prompts</a>{"".join(f'<a href="{up}m/{E(x)}/">{E(self.names[x])}</a>' for x in self.models)}<a href="{up}play.html">Full-screen player</a><a href="{REPO}/discussions/new?category=ideas">Suggest a prompt</a><a href="{up}api/v1/episodes.atom">Feed</a><a href="{up}llms.txt">Data for AIs</a><a href="{REPO}">Everything on GitHub</a></nav></footer>
<div id="toast" role="status" aria-live="polite"></div>
<script src="{up}sdk.js?v={self.ver['sdk.js']}"></script>
<script src="{up}site.js?v={self.ver['site.js']}"></script>
{COUNTER}
</body>
</html>
"""

    def typed(self, r, href, more, extra="", animate=False):
        """The black strip above the lanes: the words of the prompt, and a way to all of them."""
        text = quote(r, 125)
        lots = " lots" if len(text) > 104 else ""       # smaller on a big screen, so it stays on two lines there
        return (f'<div class="strip"><a class="typed{lots}" href="{href}"><small>We typed</small><span class="txt"{" data-typed" if animate else ""}{lang(text)}>'
                f'<span class="in">{E(text)}</span><span class="to"></span></span><span class="more">{more}</span></a>{extra}</div>')

    # ------------------------------------------------------------ cards

    def card(self, r, up, eager=False):
        pic = self.still(r)
        if pic:
            who = split_name(self.names.get(pic[1], pic[1]))
            face = (f'<img src="{up}{E(pic[0])}" width="480" height="360" alt="" decoding="async"{"" if eager else " loading=lazy"}>'
                    f'<span class="mark d {self.lane(pic[1])}">{E(who[0] or who[1])}</span>')
        else:       # no picture yet: the prompt itself, as if just typed
            text = quote(r, 96)
            face = f'<span class="tile{" s" if len(text) < 62 else ""} L{r["ep"] % 3}"><q{lang(text)}>{E(text)}</q></span>'
        when = day(added(r), True) if added(r) else ""
        if when.endswith(self.year): when = when[:-5]     # this year goes without saying
        return (f'<a href="{up}p/{r["id"]}/"><span class="pic">{face}</span><b class="d">{E(r["title"])}</b>'
                f'<small>{E(byline(r, self.pages, short=True))}{" &middot; " + when if when else ""}</small></a>')

    # ------------------------------------------------------------ the lanes

    def build(self, r, b, up, label=None):
        """What site.js needs to run one build. label replaces the AI's name on the lane (an AI's page has one lane per prompt)."""
        a, z = label or split_name(b["name"])
        wide, tall, loop = (self.still(r, b["model"], kind) for kind in ("each", "tall", "loop"))
        return {"id": r["id"], "model": b["model"], "name": b["name"], "a": a, "z": z, "lane": self.lane(b["model"]), "title": r["title"],
                "url": b["url"], "sha256": b["sha256"], "path": b["path"], "bytes": b["bytes"], "look": b.get("look") or "",
                "line": facts(b) + ("." if not one_try(b) else ". " + one_try(b)), "play": f"{up}play.html#{r['id']}/{b['model']}",
                "wide": up + wide[0] if wide else "", "tall": up + tall[0] if tall else "", "loop": up + loop[0] if loop else ""}

    def one_lane(self, b, i, on, eager):
        name = f"{b['name']}: {b['title']}"
        load_ = " fetchpriority=high" if eager else " loading=lazy"
        if b["wide"]:
            img = f'<img src="{E(b["wide"])}" width="480" height="360" alt="{E("What " + b["name"] + " built: " + b["look"])}" decoding="async"{load_}>'
            if b["tall"]: img = f'<picture><source media="(max-width: 759px)" srcset="{E(b["tall"])}" width="360" height="640">{img}</picture>'
        else:
            img = f'<span class="said d{" long-look" if len(b["look"]) > 62 else ""}"><small>{E(b["name"])} made this</small>{E(b["look"])}</span>'
        return f"""<div class="lane {b['lane']}{on}" data-i="{i}">
<div class="head"><button type="button" class="who" aria-pressed="false" aria-label="{E(name)}">{PLAY}<span class="nm"><b class="d">{E(b['a'] or b['z'])}</b>{f"<small>{E(b['z'])}</small>" if b['a'] else ""}</span></button><button type="button" class="tool again needs-js" aria-label="Start {E(b['name'])}&rsquo;s again">{AGAIN}<span>Again</span></button><a class="tool full needs-js" href="{E(b['play'])}" aria-label="{E(b['name'])}&rsquo;s, full screen">{FULL}<span>Full screen</span></a><button type="button" class="tool free needs-js">{CLOSE}<span>Let go</span></button></div>
<div class="box" data-state="still"><div class="poster">{img}</div><a class="over needs-js" href="{E(b['play'])}"><span class="tag">{PLAY}<span>Play</span></span></a><p class="say" role="status"></p></div>
</div>"""

    def lanes(self, builds, up, first=0, start="one", eager=True, name="The results, one lane per AI"):
        """What site.js does with them once they are on screen. "all": on a big screen every lane plays side by side, on a phone
        lane `first` plays. "wait": the same on a big screen, but on a phone the pictures wait for a touch. "one": lane `first`
        opens and plays. "still": nothing plays until a lane is touched."""
        return f"""<div class="lab" data-up="{up}" data-start="{start}" data-first="{first}">
<div class="lanes" role="group" aria-label="{E(name)}" style="--n:{len(builds)}">
{"".join(self.one_lane(b, i, "", eager) for i, b in enumerate(builds))}
</div>
<script type="application/json">{J(builds)}</script></div>
"""

    def copy(self, target, label, done, event, cls="btn", name=""):
        return (f'<button type="button" class="{(cls + " needs-js").strip()}" data-copy="{target}" data-done="{E(done)}" data-event="{E(event)}"'
                f'{" aria-label=" + chr(34) + E(name) + chr(34) if name else ""}>{E(label)}</button>')

    def fit(self, title):
        """Type size for a headline: long titles get smaller letters so the results stay on the first screen."""
        w = title.split()     # on a phone: at most two lines, split where the longer one is shortest; a letter is about half as wide as high
        longest = min(max(len(" ".join(w[:i])), len(" ".join(w[i:]))) for i in range(len(w))) if len(title) > 10 else len(title)
        return f'style="--fs:{min(14.5, 183 / longest):.1f}vw;--fw:{min(8, max(4, 146 / len(title))):.1f}vw"'


# ---------------------------------------------------------------- one page per prompt

def short_film(site, r, up):
    """(block with the vertical film, address of the film or ""), when shorts/shorts.json has one. A path instead of an https
    address is for local testing: the page keeps it hidden unless it is opened on this computer, because films are not in this repo."""
    s = site.shorts.get(r["id"])
    if not s: return "", ""
    web, poster = s["mp4"].startswith("https://"), s.get("poster") or ""
    if poster and not poster.startswith("https://"): poster = up + poster
    name = f"The {float(s['seconds']):.0f}-second film" if s.get("seconds") else "The film"
    title = s.get("title") or r["title"]
    return f"""<div class="reel"{'' if web else ' data-local hidden'}><div class="film"><video src="{E(s['mp4'] if web else up + s['mp4'])}"{f' poster="{E(poster)}"' if poster else ''} width="1080" height="1920" muted loop playsinline controls preload="{'metadata' if web else 'none'}" aria-label="{E(name + ': ' + title)}"></video><button type="button" class="tag sound needs-js">Tap for sound</button></div>
<div class="told"><b class="d">{E(name)}</b><p>{E(title)}</p><p>All {NUMBER.get(len(r["builds"]), len(r["builds"]))} results, cut together.</p></div></div>
""", s["mp4"] if web else ""


def marked(prompt, piece):
    """The whole prompt, with the piece that says it in one line picked out. Nothing is added or changed."""
    words = piece.strip("\u2026").split()
    m = re.search(r"\s+".join(re.escape(w) for w in words), prompt) if len(words) > 3 else None
    return E(prompt) if not m else E(prompt[:m.start()]) + "<mark>" + E(m.group(0)) + "</mark>" + E(prompt[m.end():])


def prompt_page(site, r):
    up, pages = "../../", site.pages
    names = [b["name"] for b in r["builds"] if b["model"] in site.models] or [b["name"] for b in r["builds"]]
    n = NUMBER.get(len(names), str(len(names)))       # versions sent in by people are shown, but they are not AIs
    pic, src, when = site.still(r), source(r, pages), added(r)
    builds = [site.build(r, b, up) for b in r["builds"]]
    # Which AI plays first on a phone: the one in the picture, else each in turn from prompt to prompt, so nobody is always first.
    first = next((i for i, b in enumerate(r["builds"]) if pic and b["model"] == pic[1]), r["ep"] % len(builds))
    made = builds[first] if pic else None
    desc = f"Same prompt, {n} AIs, one try each: {', '.join(names[:-1])} and {names[-1]}. Play what each one built, right in your browser." if len(names) > 1 \
        else f"One prompt, one try: play what {names[0]} built, right in your browser."
    film, film_url = short_film(site, r, up)

    shared = posted(r)       # the day of the post when it is known, else the day we added it, and it says which
    by = [f"<span>{E(byline(r, pages))}</span>", f"<span>{day(shared, True)}</span>" if shared else f"<span>added {day(when, True)}</span>" if when else ""]
    if src: by.append(f'<span><a href="{E(src[1])}">{E(src[0])}</a></span>')

    note = site.m.get("prompt_note", "")
    long = len(r["prompt"]) > 900 or r["prompt"].count("\n") > 14
    cols = f' style="--n:{len(builds)}"'

    code = lambda raw: f"https://github.com/{site.m['data_repo']['repo']}/blob/{raw['commit']}/{raw['path']}"

    def column(b, raw):
        t = raw.get("time") or ""
        big = f'<p class="time d{" t2" if len(t) > 8 else ""}">{E(t)}</p>' if t else '<p class="time t0 d">Time not recorded</p>'
        rest = [f"<b>{E(raw['credits'])}</b> AI credits" if raw.get("credits") else "Credits not recorded"]
        rest += [f"{E(raw[k])} {k}" for k in ("context", "effort") if raw.get(k)]
        name = " ".join(f"<span>{E(x)}</span>" for x in split_name(b["name"]) if x)
        name = f"<h3><a href=\"{up}m/{E(b['model'])}/\">{name}</a></h3>" if b["lane"] != "Lx" else f"<h3>{name}</h3>"
        return (f'<li class="fact {b["lane"]}">{name}{big}<p>{"<br>".join(rest)}</p>' + (f"<p>{one_try(raw)}</p>" if one_try(raw) else "")
                + f'<p>{E(b["look"])}</p><p class="links"><a href="{E(b["play"])}">Full screen<span class="sr">: {E(b["name"])}</span></a> <a href="{E(code(raw))}">Its code<span class="sr">, by {E(b["name"])}</span></a> <a href="{E(b["url"])}" data-save="{E(r["id"] + "-" + b["model"])}.html" data-sha="{E(b["sha256"])}" data-up="{up}">Save it<span class="sr">: {E(b["name"])}&rsquo;s page as one HTML file</span></a></p></li>\n')

    votes = "".join(f'<li class="{b["lane"]}"><a href="{E(r["vote_url"])}"><i aria-hidden="true">{REACT[b["model"]]}</i><b class="d">{E(b["name"])}</b><small data-votes="{E(b["model"])}"></small></a></li>\n'
                    for b in builds if REACT.get(b["model"])) if r.get("vote_url") else ""
    vote = f"""<section class="vote" id="vote"><div class="strip"><h2>Which one won?</h2></div>
<ul class="cols"{cols} data-leader="{up}api/v1/leaderboard.json" data-id="{r['id']}">
{votes}</ul>
<p class="plain">We never say. You can: each of these opens <a href="{E(r['vote_url'])}">this prompt&rsquo;s own discussion on GitHub</a>. React there with {' or '.join(filter(None, [", ".join(REACT[b["model"]] for b in builds[:-1] if REACT.get(b["model"])), REACT.get(builds[-1]["model"], "")]))} for the one you liked. <span data-tally></span></p></section>
""" if votes else ""

    cmds = "".join(f"""<div class="cmd {b['lane']}"><div class="top"><b class="d">{E(b['name'])}</b>{site.copy(f'#cmd{i}', 'Copy the command', 'Command for ' + b['name'] + ' copied', 'copy-command/' + r['id'], '', 'Copy the command for ' + b['name'])}</div>
<details><summary>copilot --model {E(b['model'])} &hellip;</summary><pre id="cmd{i}">{E(run_command(b['model'], r['prompt'], note))}</pre></details></div>
""" for i, b in enumerate(builds) if b["lane"] != "Lx")

    more = "".join(f"<li>{site.card(x, up)}</li>\n" for x in site.near[r["id"]])
    turn = "".join(f'<a class="{c}" href="{up}p/{x["id"]}/"><small>{t}</small><b class="d">{E(x["title"])}</b></a>'
                   for c, t, x in (("newer", "Newer", site.by.get(r.get("next"))), ("older", "Older", site.by.get(r.get("prev")))) if x)
    tube = f'<a href="{E(r["short_url"])}">Watch the Short on YouTube</a>' if r.get("video_id") else ""
    b = builds[first]

    return site.head(f"{r['title']}: one prompt, {n} AIs", desc, f"p/{r['id']}/", up, pic and pic[0],
                     f"What {made['name']} built: {made['look']}" if made else "", "article",
                     f'\n<link rel="alternate" type="application/json" href="{up}api/v1/episodes/{r["id"]}.json">'
                     f'\n<link rel="alternate" type="text/markdown" href="{up}guide/{r["id"]}.md">'
                     + (f'\n<meta property="og:video" content="{E(film_url)}">' if film_url else "")) + f"""<body class="prompt-page">
{site.top(up)}<main>
<div class="intro"><h1 {site.fit(r['title'])}>{E(r['title'])}</h1>
<p class="by">{" ".join(filter(None, by))}</p></div>
{site.typed(r, "#prompt", "The whole prompt &darr;", f'<p class="same"><b class="d">Same prompt, {n} AIs, one try each</b> <span>Each AI wrote its own code. <span class="do">{HOW.format("one")}</span></span></p>')}
<section id="play" aria-label="The results">
{site.lanes(builds, up, first, "wait" if all(x["tall"] for x in builds) else "all")}<div class="under"><p class="made" aria-live="polite"><span data-when="one"><b data-name>{E(b['name'])}</b> made this: <span data-look>{E(b['look'])}</span>. <span class="line" data-line>{E(b['line'])}</span></span><span data-when="all" hidden>Each one is that AI&rsquo;s only try, not picked from several.</span></p>
<p class="row"><button type="button" class="btn needs-js" data-all hidden>All {n} side by side</button>{tube}</p></div>
{film}<noscript><p class="plain"><b>The results are made of JavaScript, so they need it to run.</b> Everything else on this page works without it.</p></noscript></section>
<section class="band{' with-film' if film else ''}" id="prompt"><h2>The exact prompt</h2>
<div class="words-box{' long' if long else ''}"><pre id="prompt-text"{lang(r['prompt'])}>{marked(r['prompt'], quote(r))}</pre></div>
<p class="row">{site.copy('#prompt-text', 'Copy the prompt', 'Prompt copied', 'copy-prompt/' + r['id'], 'btn big')}{'<button type="button" class="btn needs-js" data-unfold>Show all of it</button>' if long else ''}</p>
<p class="fine">{"We wrote these words from " + E(r["author"]) + "&rsquo;s idea. " if r["credit"].startswith("Our prompt, idea from") else ""}All {n} AIs got them. At the end we add one short note, the same for all of them: &ldquo;{E(note)}&rdquo;{" Added here " + day(when) + "." if shared and when else ""}</p>{'<div class="filmslot"></div>' if film else ''}</section>
<section id="facts"><h2 class="sr">What each run took</h2><ul class="cols"{cols}>
{"".join(column(b, raw) for b, raw in zip(builds, r["builds"]))}</ul>
<p class="plain fine">Time is how long the AI worked. AI credits are what GitHub Copilot counted for the run. Titles and names inside a scene were put there by the AI, not by us. &ldquo;Save it&rdquo; gives you that AI&rsquo;s own file, unchanged. Some of them load a drawing library from the web, so open it while you are online.</p></section>
{vote}<section class="run" id="run"><h2>Run it yourself</h2>
<ol><li>Install <a href="https://github.com/github/copilot-cli">GitHub Copilot CLI</a>, type <code>copilot</code> in a terminal and sign in once.</li>
<li>Make an empty folder for each AI and open a terminal in it.</li>
<li>Paste that AI&rsquo;s command. The prompt is already inside.</li>
<li>When it is done, open <code>index.html</code>. Yours will come out different.</li></ol>
<div class="cmds"{cols}>
{cmds}</div>
<p class="fine" style="margin-top:14px">The same steps on one page you can print: <a href="{up}guide/{r['id']}.html">step-by-step guide</a>. To hand to your own AI: <a href="{up}guide/{r['id']}.md">plain text</a>.</p></section>
<section class="wrap" id="more"><h2>More to play</h2>
<ul class="grid">
{more}</ul>
<p class="row"><a class="btn" href="{up}?theme={theme(r)}#all">Everything in &ldquo;{E(THEME_NAME[theme(r)])}&rdquo;</a><button type="button" class="btn needs-js" data-random="{up}">Surprise me</button></p></section>
<nav class="turn" aria-label="Next prompts">{turn}</nav>
</main>
{site.foot(up)}"""


# ---------------------------------------------------------------- the front page

def more_words(r, shown):
    """What the search box should find besides the words already on the card: each word of the prompt once, fillers left out."""
    split = lambda t: re.findall(r"[^\W_]+", t.lower())
    have = set(split(shown))
    return " ".join(dict.fromkeys(w for w in split(idea(r) + " " + core(r["prompt"])[:600])
                                  if w not in have and w not in STOP and (len(w) > 2 or re.search(r"\d", w))))


def filters(site, recs, model=None, up=""):
    count = collections.Counter(theme(r) for r in recs)
    chips = f'<button type="button" data-theme="" aria-pressed="true">Everything <i>{len(recs)}</i></button>' + "".join(
        f'<button type="button" data-theme="{k}" aria-pressed="false">{E(n)} <i>{count[k]}</i></button>' for k, n, _ in THEMES if count[k])
    ai = "" if model else ('<label class="pick"><span class="sr">What one AI made</span><select data-ai><option value="">Any AI</option>' + "".join(
        f'<option value="{E(x)}">{E(site.names[x])}</option>' for x in site.models) + "</select></label>")
    return f"""<form class="find needs-js" role="search" onsubmit="return false">
<div class="row"><label class="seek"><span class="sr">Search the prompts</span><input type="search" name="q" placeholder="Search: goat, rain, rocket" autocomplete="off" spellcheck="false" enterkeyhint="search"></label>{ai}<button type="button" class="btn" data-random="{up}">Surprise me</button></div>
<div class="chips" role="group" aria-label="Theme">{chips}</div>
<output data-found></output>
</form>"""


FORWARD = ("\n<script>(function(){function go(){if(/^#ep\\d/.test(location.hash)){document.documentElement.style.visibility='hidden';"
           "location.replace('play.html'+location.search+location.hash)}}go();addEventListener('hashchange',go)})()</script>")


def front_page(site):
    recs = list(reversed(site.recs)); up = ""

    def lab(r, start, eager=False):
        pic = site.still(r)
        first = next((i for i, b in enumerate(r["builds"]) if pic and b["model"] == pic[1]), 0)
        return site.lanes([site.build(r, b, up) for b in r["builds"]], up, first, start, eager=eager, name=f"{r['title']}, one lane per AI")

    top = site.best[0]
    rows = "".join(f"""<section class="pickrow"><h2 class="strip"><a href="p/{r['id']}/"><small>{"Next prompt" if k == 0 else "And the next"}</small><span>{E(r['title'])}</span>{ARROW}</a></h2>
{lab(r, "still")}</section>
""" for k, r in enumerate(site.best[1:]))

    # what each AI made, in the order of site.models: search looks through it, and the AI filter shows it on the cards
    made = {r["id"]: [next((b.get("look") or "" for b in r["builds"] if b["model"] == x), None) for x in site.models] for r in recs}
    shown = lambda r: " ".join([r["title"], r["author"]] + [x or "" for x in made[r["id"]]])
    cards = "".join(f'<li data-id="{r["id"]}" data-theme="{theme(r)}" data-words="{E(more_words(r, shown(r)))}">{site.card(r, up)}</li>\n' for r in recs)
    return site.head(f"Prompt Lab: same prompt, {site.n} AIs, one try each",
                     f"One prompt goes to {site.n} AIs, word for word, one try each. Every answer is a real web page you can play right here. {len(recs)} prompts so far.",
                     "", up, first=FORWARD) + f"""<body class="front">
{site.top(up)}<main>
<div class="intro"><h1><span>Same prompt, {site.n} AIs, </span><span>one try each</span></h1>
<p class="sum">Each AI wrote the code for its own version. They run right here. {HOW.format("a picture")}</p>
<noscript><p class="sum"><b>The results are made of JavaScript, so they need it to run.</b> The prompts and pictures below work without it.</p></noscript></div>
<section class="hero" id="play" aria-label="{E(top['title'])}">
{site.typed(top, f"p/{top['id']}/#prompt", "The whole prompt &rarr;", animate=True)}
{lab(top, "wait", True)}</section>
{rows}<section class="wrap" id="all"><h2>{len(recs)} prompts, newest first</h2>
{filters(site, recs)}
<ul class="grid" data-grid>
{cards}</ul>
<p class="row needs-js"><button type="button" class="btn" data-more hidden>Show all {len(recs)}</button></p>
<script type="application/json" id="made">{J({"ais": site.models, "made": made})}</script></section>
<section class="everything" aria-label="By AI"><h2 class="strip">Everything by one AI</h2><ul class="cols" style="--n:{len(site.models)}">
{"".join(f'<li class="{site.lane(x)}"><a href="m/{E(x)}/">{" ".join(f"<b class=d>{E(w)}</b>" for w in split_name(site.names[x]) if w)}<small>{sum(any(b["model"] == x for b in r["builds"]) for r in recs)} prompts</small></a></li>' for x in site.models)}</ul></section>
</main>
{site.foot(up)}"""


# ---------------------------------------------------------------- one page per AI

def model_page(site, model):
    up = "../../"; name = site.names[model]; lane = site.lane(model)
    mine = [(r, b) for r in reversed(site.recs) for b in r["builds"] if b["model"] == model]
    times = sorted(seconds(b) for _, b in mine if seconds(b))
    best = [(r, b) for r in site.best for b in r["builds"] if b["model"] == model]
    rows = []
    for r, b in mine:
        pic = site.still(r, model)      # only a picture of this AI's own build
        face = f'<span class="pic"><img src="{up}{E(pic[0])}" width="480" height="360" alt="" loading=lazy decoding="async"></span>' if pic else ""
        rows.append(f'<li data-id="{r["id"]}" data-theme="{theme(r)}" data-words="{E(more_words(r, r["title"] + " " + (b.get("look") or "")))}">'
                    f'<a href="{up}p/{r["id"]}/#{E(model)}">{face}<span class="txt"><b class="d">{E(r["title"])}</b><span>{E(b.get("look") or "")}</span><small>{E(facts(b))}</small></span></a></li>\n')
    others = " and ".join(f'<a href="{up}m/{E(x)}/">{E(site.names[x])}</a>' for x in site.models if x != model)
    mid = times[(len(times) - 1) // 2] if times else 0
    half = f" Half of its timed runs took {mid // 60} min {mid % 60} s or less ({len(times)} of {len(mine)} have a recorded time)." if times else ""
    pic = site.still(best[0][0], model) if best else None
    return site.head(f"{name}: {len(mine)} prompts, one try each", f"Every prompt {name} answered in Prompt Lab, {len(mine)} so far, one try each. Play what it built, right in your browser.",
                     f"m/{model}/", up, pic and pic[0], f"What {name} built: {best[0][1].get('look')}" if pic else "") + f"""<body class="model-page {lane}">
{site.top(up)}<main>
<div class="intro"><h1 {site.fit(name)}>{E(name)}</h1>
<p class="by">The same prompts, by {others}</p></div>
<div class="strip same d">{len(mine)} prompts, one try each <small>Not picked from several.{half}</small></div>
<section id="play" aria-label="A few of its builds">
{site.lanes([site.build(r, b, up, ("", r["title"])) for r, b in best], up, 0, "one", name="A few of its builds, one lane per prompt") if best else ""}<noscript><p class="plain"><b>The builds are made of JavaScript, so they need it to run.</b> The list below works without it.</p></noscript></section>
<section class="wrap" id="all"><h2>All {len(mine)}, newest first</h2>
{filters(site, [r for r, _ in mine], model, up)}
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
