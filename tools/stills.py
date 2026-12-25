#!/usr/bin/env python3
"""Take the small picture (the "still") that stands for each prompt on the site.

For each prompt this opens the pages the AIs built, watches each one for about
half a minute, keeps the best moment of each, and saves ONE picture, from the
liveliest build: stills/<id>.webp, 480x360, at most 30,000 bytes. It is the
prompt's card on the front page and its share-card image. Which AI it came from,
and at which second, is written to stills/stills.json.

Run this after adding prompts:

    $HOME/.playwright-venv/bin/python tools/stills.py --newest 24

It only takes pictures that are missing or whose build has changed. More ways to run it:

    tools/stills.py                    every prompt on the site, newest first
    tools/stills.py ep108 ep180        just these
    tools/stills.py ep108 --redo       take it again, although there is one
    tools/stills.py ep108 --each-ai    also one picture per AI: stills/ep108.<model>.webp
    tools/stills.py --pick ep265=gemini-4-neon@18    you choose the AI and the second
    tools/stills.py --tall ep108=gpt-6.2-astra@4.6:606,482,480    a tall cut-out for phones
    tools/stills.py --loop ep108       moving pictures for phones, along the camera paths in stills.json
    tools/stills.py --jobs 3           three pages open at once (default 2, never more than 3)

Needs Playwright with its Chromium, and Pillow. The builds are not our code: they
run only inside the headless browser, and nothing they say is ever printed here.
"""
import argparse
import asyncio
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from pathlib import Path

def borrow_pillow():
    """A venv hides the packages of the Python it was made from. Pillow is often there, so ask that Python where."""
    maker = getattr(sys, "_base_executable", None)
    if sys.prefix == sys.base_prefix or not maker:
        return
    answer = subprocess.run([maker, "-c", "import os, PIL; print(os.path.dirname(PIL.__path__[0]))"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    if answer.returncode == 0:
        sys.path.append(answer.stdout.strip())


if importlib.util.find_spec("PIL") is None:
    borrow_pillow()
try:
    from PIL import Image, ImageChops, ImageFilter, ImageStat
    from playwright.async_api import async_playwright
except ImportError as missing:
    package = {"PIL": "pillow"}.get(missing.name, missing.name)
    sys.exit("stills.py needs %s, which this Python does not have. Install it once with:\n"
             "    %s -m pip install %s" % (package, sys.executable, package))

ROOT = Path(__file__).resolve().parent.parent
STILLS = ROOT / "stills"
RECORDS = STILLS / "stills.json"

WINDOW = {"width": 960, "height": 720}  # in smaller windows the builds' labels crowd the picture
SIZE = (480, 360)
TALL = (360, 640)
LOOP, LOOP_FPS, LOOP_SECONDS, LOOP_QUALITY = (208, 500), 9, 4, 36
MAX_BYTES = 30000
BIG_BUILD = 12000000                    # bytes; opened only when a prompt's other builds all fail

# Seconds on the build's own clock. A busy computer draws fewer frames, and most builds then run in slow
# motion, because they let one frame count for 0.05 s at most. Counting the same way keeps "second 18"
# the same moment on every run, and the one a visitor sees.
MOMENTS = (2.5, 4, 5, 6, 7, 8, 9, 10, 11.5, 13, 14.5, 16, 18, 20, 22, 24)
GAP = 0.3                               # between the two looks that show what moves
PRESS_AFTER = 4                         # still on a start screen by now: press start, once

FLAGS = ["--enable-gpu", "--ignore-gpu-blocklist", "--mute-audio",
         "--autoplay-policy=no-user-gesture-required"]
if sys.platform == "darwin":
    FLAGS.append("--use-angle=metal")   # the real graphics chip; other systems choose for themselves
BROWSER = {"args": FLAGS, "chromium_sandbox": sys.platform == "darwin"}  # Linux often has no sandbox to use

# Runs before the build: no extra windows, start its clock, and note the words it draws on a canvas
# (the page's own text leaves those out).
BEFORE_BUILD = """(() => {
  window.open = () => null;
  const nextFrame = requestAnimationFrame;
  let last = performance.now();
  window.__clock = 0;
  (function tick(now) {
    window.__clock += Math.min(0.05, Math.max(0, now - last) / 1000);
    last = now;
    nextFrame(tick);
  })(last);
  const drawn = window.__drawnWords = new Map();
  for (const name of ['fillText', 'strokeText']) {
    const draw = CanvasRenderingContext2D.prototype[name];
    CanvasRenderingContext2D.prototype[name] = function (words) {
      if (this.canvas.isConnected && drawn.size < 5000) drawn.set(String(words), performance.now());
      return draw.apply(this, arguments);
    };
  }
})()"""

# For a second that a person chose. The build's clock is turned by hand, a 50th of a second per frame, and
# its dice are loaded: the same second is the same picture on every run, however busy the computer is.
EXACT_CLOCK = """(() => {
  let now = 0, count = 0, seed = 7;
  const frames = new Map();
  performance.now = () => now;
  Date.now = () => 1.79e12 + now;
  Math.random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  requestAnimationFrame = draw => (frames.set(++count, draw), count);
  cancelAnimationFrame = id => frames.delete(id);
  window.__frames = frames;
  window.__step = () => {
    now += 20;
    const due = [...frames.values()];
    frames.clear();
    for (const draw of due) try { draw(now); } catch (e) {}
  };
})()"""

# Every short piece of text in view right now, where it is, and whether it can be clicked.
READ_WORDS = """() => {
  const found = [], W = innerWidth, H = innerHeight;
  const solid = e => { let o = 1; for (; e; e = e.parentElement) o *= getComputedStyle(e).opacity; return o; };
  for (const e of [...document.querySelectorAll('body *')].slice(0, 4000)) {
    const label = e.matches('input[type=file]') ? 'choose a file' : e.matches('input') ? e.value : e.textContent;
    const words = (label.trim() || e.getAttribute('aria-label') || '').replace(/\\s+/g, ' ');
    if (!words || words.length > 160) continue;
    const box = e.getBoundingClientRect(), style = getComputedStyle(e);
    if (box.width < 4 || box.height < 4 || box.right < 0 || box.bottom < 0 || box.left > W || box.top > H) continue;
    if (style.visibility !== 'visible' || solid(e) < 0.3) continue;
    found.push({words, x: box.left + box.width / 2, y: box.top + box.height / 2, area: box.width * box.height,
                button: style.cursor === 'pointer' || e.matches('button, input, [role=button]')});
  }
  for (const [words, when] of window.__drawnWords || [])
    if (performance.now() - when < 1000) found.push({words, x: W / 2, y: H / 2, area: 0, button: false});
  return found;
}"""

# ---- Is this a start screen? ----

LOADING = re.compile(
    r"^\W*(now |still )?(loading|initiali[sz]ing|compiling|please wait)"
    r"(\W+(the )?(assets?|textures?|models?|scene|world|game|level|data|shaders?|engine|audio|fonts?|three\S*))?"
    r"[\W\d]*$", re.I)
WAITING = re.compile(
    r"\b(click|tap|press|hit|touch|push)\b.{0,40}\bto (start|begin|play|enter|continue|launch|race|drive|fly|go)\b"
    r"(?! (the )?(sound|music|audio))"
    r"|\bpress (any key|start)\b|\binsert coin\b", re.I)
FILE_PICKER = re.compile(
    r"\b(drop|drag|choose|select|upload|open|pick) (a|an|your|any)\b.{0,20}\b(file|image|photo|picture|video|song)\b", re.I)
START_BUTTON = re.compile(
    r"^\W*(click to |tap to |press to )?(start|play|begin|launch|enter|go|let'?s go|ready|continue|new game)\b.{0,30}$"
    r"|^\s*[▶►⏵]", re.I)
PLAY_BUTTON = re.compile(r"^\W*play\b.{0,30}$|^\s*[▶►⏵]", re.I)


def start_screen(words, still):
    """Is this a loading or start screen? Returns (what to call it, the thing to press) or (None, None)."""
    def in_the_middle(w):  # the same words along the edges are just controls
        return 240 < w["x"] < 720 and 150 < w["y"] < 620 and w["area"] > 2500

    if any(LOADING.search(w["words"]) for w in words):
        return "still loading", None
    for w in words:
        if w["button"] and START_BUTTON.search(w["words"]) and in_the_middle(w):
            return "stuck on its start screen", w
        if w["button"] and PLAY_BUTTON.search(w["words"]) and still:
            return "stuck on its start screen", w
    for w in sorted(words, key=lambda w: len(w["words"])):
        if WAITING.search(w["words"]) or (FILE_PICKER.search(w["words"]) and in_the_middle(w)):
            return "stuck on its start screen", w
    return None, None


async def press_start(page, target):
    """Try once to get past a start screen: click what says start, else press the key it asks for."""
    if target["button"] or re.search(r"click|tap|touch", target["words"], re.I):
        await page.mouse.click(target["x"], target["y"])
    else:
        await page.keyboard.press("Space" if re.search("space", target["words"], re.I) else "Enter")


# ---- What can be measured in a picture ----

def measure(picture, later):
    """The numbers one moment is judged by. `later` is the same page a third of a second on."""
    small, after = (p.convert("L").resize((240, 180), Image.BOX) for p in (picture, later))
    light = ImageStat.Stat(small)
    # A flash of lightning brightens everything at once; that alone is not movement.
    shift = light.mean[0] - ImageStat.Stat(after).mean[0]
    moved = ImageChops.difference(small, after.point(lambda v: max(0, min(255, round(v + shift))))).histogram()
    shades = small.histogram()
    # Colourfulness: how far the red-green and yellow-blue balance strays from grey (Hasler and Suesstrunk).
    red, green, blue = picture.resize((120, 90), Image.BOX).split()
    red_green = ImageStat.Stat(ImageChops.subtract(red, green, 1, 128))
    yellow_blue = ImageStat.Stat(ImageChops.subtract(Image.blend(red, green, 0.5), blue, 1, 128))
    return {
        "bright": light.mean[0],
        "contrast": light.stddev[0],
        "dark": sum(shades[:20]) / 43200.0,
        "white": sum(shades[236:]) / 43200.0,
        "motion": sum(moved[10:]) / 43200.0,
        "detail": ImageStat.Stat(small.filter(ImageFilter.FIND_EDGES).crop((1, 1, 239, 179))).mean[0],
        "colour": math.hypot(red_green.stddev[0], yellow_blue.stddev[0])
        + 0.3 * math.hypot(red_green.mean[0] - 128, yellow_blue.mean[0] - 128),
    }


def bad_picture(m):
    """Why this moment can never be the still, or None."""
    if m["dark"] > 0.97 or m["bright"] < 8:
        return "nearly black"
    if m["contrast"] < 10:
        return "nearly empty"
    if m["white"] > 0.85 or (m["bright"] > 170 and m["contrast"] < 30):
        return "washed out"
    return None


def best_moment(moments):
    """The moment with the most going on, compared with the same build's other moments."""
    good = [m for m in moments if not m["bad"]]
    # Later is a little better: many builds save their big moment for the end.
    for name, weight in (("detail", 1), ("colour", 0.5), ("motion", 0.75), ("at", 0.15)):
        values = [math.log(m[name] + 0.01) if name == "motion" else m[name] for m in good]
        usual, spread = statistics.mean(values), statistics.pstdev(values) or 1
        for m, value in zip(good, values):
            m["score"] = m.get("score", 0) + weight * max(-2.5, min(2.5, (value - usual) / spread))
    return max(good, key=lambda m: m["score"])


def liveliness(best, moments):
    """How one build's best moment compares with another build's: detail x colour x how much it usually moves."""
    usual_motion = statistics.median(m["motion"] for m in moments if not m["bad"])
    return best["detail"] * best["colour"] * (0.01 + min(0.4, usual_motion)) ** 0.3


# ---- Watching one build ----

class NoPicture(Exception):
    """Says in plain words why a build gave no picture."""


def download(url, sha256):
    """Fetch a build and check it is exactly the file the manifest names. The host times out now and then."""
    for wait in (1, 2, 4, 8, 0):
        try:
            with urllib.request.urlopen(url, timeout=20) as reply:
                data = reply.read()
            if hashlib.sha256(data).hexdigest() == sha256:
                return data
        except OSError:
            pass
        time.sleep(wait)
    raise NoPicture("could not be downloaded")


async def look(page):
    png = await page.screenshot(type="png", timeout=10000)
    return Image.open(io.BytesIO(png)).convert("RGB").resize(SIZE, Image.LANCZOS)


async def ask(page, script):
    return await asyncio.wait_for(page.evaluate(script), 10)


async def wait_until(page, second):
    """Wait for this second on the build's own clock, and return the time it then shows."""
    while True:
        now = await ask(page, "window.__clock")
        if now >= second:
            return now
        await asyncio.sleep(max(0.01, second - now))


async def look_on(browser, file, moments):
    """Open the build and add what it shows at each of the MOMENTS to `moments`."""
    page = await browser.new_page(viewport=WINDOW, device_scale_factor=1)
    await page.add_init_script(BEFORE_BUILD)
    await page.goto(file.as_uri(), wait_until="domcontentloaded", timeout=30000)
    await ask(page, "window.__clock = 0")
    pressed, missed = False, 0
    for second in MOMENTS:
        try:
            at = await wait_until(page, second)
            picture = await look(page)
            await wait_until(page, at + GAP)
            moment = measure(picture, await look(page))
            words = await ask(page, READ_WORDS)
        except Exception:
            missed += 1
            if missed == 3:
                return  # frozen or crashed; what was seen before still counts
            continue
        waiting, target = start_screen(words, still=moment["motion"] < 0.002)
        moment.update(at=round(at, 1), picture=picture, bad=waiting or bad_picture(moment))
        moments.append(moment)
        if waiting and at < 6:
            for earlier in moments:  # it was there from the beginning, even if its words blink
                earlier["bad"] = earlier["bad"] or waiting
        if target and at >= PRESS_AFTER and not pressed:
            pressed = True
            await press_start(page, target)


async def watch(playwright, file):
    """Everything one build showed. Each build gets its own browser, so a broken one cannot hurt the next."""
    moments = []
    browser = await playwright.chromium.launch(**BROWSER)
    try:
        await asyncio.wait_for(look_on(browser, file, moments), 90)
    except Exception:
        pass  # out of time, or it never opened: whatever was seen until then still counts
    finally:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(browser.close(), 30)
    return moments


async def exact_picture(playwright, file, second, window, sharpness=1, cut=None):
    """What a build shows at exactly this second: the whole window, or only the part `cut`."""
    async def go_there():
        page = await browser.new_page(viewport=window, device_scale_factor=sharpness)
        await page.add_init_script(BEFORE_BUILD)
        await page.add_init_script(EXACT_CLOCK)
        await page.goto(file.as_uri(), wait_until="domcontentloaded", timeout=30000)
        began = time.monotonic()
        with contextlib.suppress(Exception):  # its first frame may have to wait for a library
            await page.wait_for_function("window.__frames.size > 0", polling=100, timeout=10000)
        for frame in range(round(second * 50)):
            await ask(page, "__step()")
            if frame == PRESS_AFTER * 50:
                target = start_screen(await ask(page, READ_WORDS), still=False)[1]
                if target:
                    await press_start(page, target)
        await asyncio.sleep(max(0, began + second - time.monotonic()))  # timers and CSS keep real time
        return await page.screenshot(type="png", clip=cut, timeout=30000)

    browser = await playwright.chromium.launch(**BROWSER)
    try:
        png = await asyncio.wait_for(go_there(), 60 + 10 * second)
        return Image.open(io.BytesIO(png)).convert("RGB")
    except Exception:
        raise NoPicture("could not be opened at %g s" % second)
    finally:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(browser.close(), 30)


# ---- One prompt ----

def to_webp(picture):
    """Encode, lowering the quality step by step until the file is small enough."""
    for quality in range(86, -1, -4):
        out = io.BytesIO()
        picture.save(out, "WEBP", quality=quality, method=6)
        if out.tell() <= MAX_BYTES:
            return out.getvalue()
    raise NoPicture("does not fit in %d bytes" % MAX_BYTES)


async def fetch(studio, episode, build):
    """Put a build in the temporary folder and return where it is."""
    url = "https://raw.githubusercontent.com/%s/%s/versions/%s/%s/%s.html" % (
        studio["repo"], build["commit"], episode["id"], build["model"], build["sha256"][:12])
    file = studio["folder"] / (build["sha256"] + ".html")
    file.write_bytes(await asyncio.to_thread(download, url, build["sha256"]))
    return file


async def take_still(studio, episode, old, picks, each_ai):
    """Choose and save the picture for one prompt. Returns (its record or None, what to tell the person)."""
    best, lively, trouble = {}, {}, {}

    async def try_build(build):
        model = build["model"]
        async with studio["slots"]:
            try:
                file = await fetch(studio, episode, build)
                if model in picks:
                    picture = await exact_picture(studio["playwright"], file, picks[model], WINDOW)
                    best[model] = {"at": picks[model], "picture": picture.resize(SIZE, Image.LANCZOS)}
                    return
                moments = await watch(studio["playwright"], file)
                file.unlink()  # a long run would otherwise pile up hundreds of builds
                if all(m["bad"] for m in moments):
                    reasons = Counter(m["bad"] for m in moments).most_common(1)
                    raise NoPicture(reasons[0][0] if reasons else "never showed a picture")
                best[model] = best_moment(moments)
                lively[model] = liveliness(best[model], moments)
            except NoPicture as reason:
                trouble[model] = str(reason)
            except Exception as problem:
                trouble[model] = "failed (%s)" % type(problem).__name__

    # A hand pick changes only the AIs it names, unless the others should have a picture of their own and have none.
    everyone = not picks or (each_ai and "each" not in (old or {}))
    builds = [b for b in episode["builds"] if everyone or b["model"] in picks]
    await asyncio.gather(*(try_build(b) for b in builds if b["bytes"] <= BIG_BUILD or b["model"] in picks))
    for build in sorted(builds, key=lambda b: b["bytes"]):
        if not best and build["model"] not in trouble:  # the huge ones, smallest first, as a last resort
            await try_build(build)

    problems = "; ".join("%s %s" % item for item in trouble.items())
    winner = next(iter(picks), None) or (max(lively, key=lively.get) if lively else None)
    if winner not in best:
        return None, ("no new picture, the earlier one stays: " if old else "no picture: ") + problems

    def save(name, model):
        data = to_webp(best[model]["picture"])
        (STILLS / name).write_bytes(data)
        return {"file": "stills/" + name, "at": best[model]["at"], "bytes": len(data)}

    STILLS.mkdir(exist_ok=True)
    main = save(episode["id"] + ".webp", winner)
    sha256 = {b["model"]: b["sha256"] for b in episode["builds"]}
    record = {"file": main["file"], "model": winner, "at": main["at"], "w": SIZE[0], "h": SIZE[1],
              "bytes": main["bytes"], "build": sha256[winner][:12]}
    if each_ai:
        each = dict((old or {}).get("each", {}))  # an AI that failed this time keeps its earlier picture
        each.update((model, save("%s.%s.webp" % (episode["id"], model), model)) for model in best)
        record["each"] = {model: each[model] for model in sha256 if model in each}
    for by_hand in ("tall", "loop"):  # their spots and camera paths were set by a person, so they stay
        if old and by_hand in old:
            record[by_hand] = old[by_hand]
    note = "%s at %.1f s, %s bytes" % (winner, main["at"], format(main["bytes"], ","))
    return record, note + (" (%s)" % problems if problems else "")


async def take_tall(studio, episode, model, second, x, y, height, wide):
    """A tall cut-out around the spot (x, y), for the narrow lanes on a phone. Returns its entry for stills.json."""
    build = next(b for b in episode["builds"] if b["model"] == model)
    width = height * TALL[0] / TALL[1]
    cut = {"x": min(max(x - width / 2, 0), wide - width), "y": min(max(y - height / 2, 0), 900 - height),
           "width": width, "height": height}
    async with studio["slots"]:
        file = await fetch(studio, episode, build)
        picture = await exact_picture(studio["playwright"], file, second, {"width": wide, "height": 900}, 2, cut)
    data = to_webp(picture.resize(TALL, Image.LANCZOS))
    name = "%s.%s.tall.webp" % (episode["id"], model)
    (STILLS / name).write_bytes(data)
    return {"file": "stills/" + name, "at": second, "cut": "%g,%g,%g,%g" % (x, y, height, wide), "bytes": len(data)}


async def take_loop(studio, episode, model, plan):
    """A small picture that moves, for the narrow lanes on a phone. The build's clock is turned by hand while a tall
    crop follows plan["path"], a list of [second, centre x, centre y, height]. Returns plan with file and bytes."""
    build = next(b for b in episode["builds"] if b["model"] == model)
    path, wide = plan["path"], plan["window"]

    def camera(second):
        for before, after in zip(path, path[1:]):
            if second <= after[0]:
                part = max(0, (second - before[0]) / (after[0] - before[0]))
                return [a + (b - a) * part for a, b in zip(before[1:], after[1:])]
        return path[-1][1:]

    async def film():
        page = await browser.new_page(viewport={"width": wide, "height": 900}, device_scale_factor=1)
        await page.add_init_script(BEFORE_BUILD)
        await page.add_init_script(EXACT_CLOCK)
        await page.goto(file.as_uri(), wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_function("window.__frames.size > 0", polling=100, timeout=20000)
        frames, steps = [], 0
        for number in range(LOOP_FPS * LOOP_SECONDS):
            second = plan["start"] + number / LOOP_FPS
            while steps < round(second * 50):
                await ask(page, "__step()")
                steps += 1
            looks = [camera(second + shake / 25) for shake in range(-4, 5)]  # an average of near moments: a soft camera
            x, y, height = (sum(values) / len(looks) for values in zip(*looks))
            width = height * LOOP[0] / LOOP[1]
            cut = {"x": min(max(x - width / 2, 0), wide - width), "y": min(max(y - height / 2, 0), 900 - height),
                   "width": width, "height": height}
            png = await page.screenshot(type="png", clip=cut, timeout=30000)
            frames.append(Image.open(io.BytesIO(png)).convert("RGB").resize(LOOP, Image.LANCZOS))
        return frames

    async with studio["slots"]:
        file = await fetch(studio, episode, build)
        browser = await studio["playwright"].chromium.launch(args=FLAGS)
        try:
            frames = await film()
        finally:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(browser.close(), 30)
    name = "%s.%s.loop.webp" % (episode["id"], model)
    frames[0].save(STILLS / name, "WEBP", save_all=True, append_images=frames[1:], duration=round(1000 / LOOP_FPS),
                   loop=0, quality=LOOP_QUALITY, method=6)
    return dict(plan, file="stills/" + name, bytes=(STILLS / name).stat().st_size)


# ---- All of them ----

def read_records():
    return json.loads(RECORDS.read_text(encoding="utf-8"))["stills"] if RECORDS.exists() else {}


def write_record(prompt_id, record):
    records = read_records()  # read again: another run may have added some
    records[prompt_id] = record
    in_order = sorted(records, key=lambda i: int(re.sub(r"\D", "", i) or 0))
    text = json.dumps({"schema": "prompt-lab-stills/1.0", "stills": {i: records[i] for i in in_order}}, indent=1)
    draft = RECORDS.with_suffix(".tmp")
    draft.write_text(text + "\n", encoding="utf-8")
    draft.replace(RECORDS)


def up_to_date(episode, record, each_ai):
    """Is the picture there, and made from the build that is on the site now?"""
    if not record or (each_ai and "each" not in record):
        return False
    files = [record["file"]] + [e["file"] for e in record.get("each", {}).values()]
    now = {b["model"]: b["sha256"][:12] for b in episode["builds"]}
    return now.get(record["model"]) == record["build"] and all((ROOT / f).exists() for f in files)


def read_command(episodes):
    about, examples = __doc__.split("Run this after adding prompts:")
    parser = argparse.ArgumentParser(description=about, epilog="examples:" + examples,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("prompts", nargs="*", metavar="ep108", help="only these prompts (default: all of them)")
    parser.add_argument("--newest", type=int, metavar="N", help="only the N newest prompts")
    parser.add_argument("--redo", action="store_true", help="take the picture again, even if there is a good one")
    parser.add_argument("--each-ai", action="store_true",
                        help="also save one picture per AI, stills/<id>.<model>.webp "
                             "(a prompt that has these keeps getting them)")
    parser.add_argument("--pick", action="append", default=[], metavar="ep265=gemini-4-neon@18",
                        help="choose the AI and the second yourself; can be repeated. Twice for one prompt: "
                             "the first is the card, the others only set the second for that AI's own picture")
    parser.add_argument("--tall", action="append", default=[], metavar="ep108=gpt-6.2-astra@4.6:606,482,480",
                        help="save a tall 360x640 cut-out, stills/<id>.<model>.tall.webp: open that build at 1200x900 "
                             "and at that second cut around x,y with that height. A fourth number is the width of "
                             "the window, if 1200 is too narrow. Can be repeated")
    parser.add_argument("--loop", action="append", default=[], metavar="ep108",
                        help="make the moving pictures of a prompt again, stills/<id>.<model>.loop.webp: 4 seconds along "
                             "the camera path kept in stills.json under loop. For a new one, write its path there first: "
                             "start (second), window (width, height is 900) and path: [[second, centre x, centre y, height], ...]")
    parser.add_argument("--jobs", type=int, default=2, choices=(1, 2, 3), help="pages open at once (default 2)")
    args = parser.parse_args()

    def understand(option, text, pattern, example):
        match = re.match(r"([^=]+)=([^@]+)@(\d+(?:\.\d+)?)" + pattern + "$", text)
        if not match:
            parser.error("%s looks like this: %s" % (option, example))
        prompt_id, model, second = match.groups()[:3]
        models = [b["model"] for b in episodes.get(prompt_id, {"builds": []})["builds"]]
        if model not in models:
            parser.error("%s %s: %s" % (option, text, "choose from " + ", ".join(models) if models else "no such prompt"))
        return prompt_id, model, float(second), match.groups()[3:]

    picks, talls = {}, []
    for text in args.pick:
        prompt_id, model, second, _ = understand("--pick", text, "", "ep265=gemini-4-neon@18")
        picks.setdefault(prompt_id, {})[model] = second
    for text in args.tall:
        prompt_id, model, second, numbers = understand(
            "--tall", text, r":(\d+),(\d+),(\d+)(?:,(\d+))?", "ep108=gpt-6.2-astra@4.6:606,482,480")
        x, y, height, wide = (int(n or 1200) for n in numbers)
        if not 100 <= height <= 900:
            parser.error("--tall %s: the height goes from 100 to 900" % text)
        talls.append((prompt_id, model, second, x, y, height, wide))
    unknown = [i for i in args.prompts if i not in episodes]
    if unknown:
        parser.error("no such prompt: " + ", ".join(unknown))

    newest_first = sorted(episodes, key=lambda i: -episodes[i]["ep"])
    named = set(args.prompts) | set(picks) | set(newest_first[:max(0, args.newest or 0)])
    for prompt_id in args.loop:
        if not read_records().get(prompt_id, {}).get("loop"):
            parser.error("--loop %s: write its camera paths into stills.json first (see --help)" % prompt_id)
    everything = not (named or talls or args.loop or args.newest is not None)
    return args, picks, talls, [i for i in newest_first if everything or i in named]


async def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    episodes = {e["id"]: e for e in manifest["episodes"]}
    args, picks, talls, wanted = read_command(episodes)
    records = read_records()
    todo = [i for i in wanted
            if args.redo or i in picks or not up_to_date(episodes[i], records.get(i), args.each_ai)]
    if len(todo) < len(wanted):
        print("already done: %d (--redo takes them again)" % (len(wanted) - len(todo)), flush=True)
    failed = 0

    with tempfile.TemporaryDirectory(prefix="stills-") as folder:
        async with async_playwright() as playwright:
            studio = {"playwright": playwright, "folder": Path(folder), "repo": manifest["data_repo"]["repo"],
                      "slots": asyncio.Semaphore(args.jobs)}

            async def one(prompt_id):
                nonlocal failed
                old = records.get(prompt_id)
                each_ai = args.each_ai or "each" in (old or {})
                try:
                    record, note = await take_still(studio, episodes[prompt_id], old, picks.get(prompt_id, {}), each_ai)
                    if record:
                        write_record(prompt_id, record)
                except Exception as problem:
                    record, note = None, "no picture: failed (%s)" % type(problem).__name__
                failed += not record
                print("%s  %s" % (prompt_id, note), flush=True)

            async def one_tall(prompt_id, model, *where):
                nonlocal failed
                try:
                    if prompt_id not in read_records():
                        raise NoPicture("take this prompt's still first")
                    entry = await take_tall(studio, episodes[prompt_id], model, *where)
                    record = read_records()[prompt_id]
                    record.setdefault("tall", {})[model] = entry
                    write_record(prompt_id, record)
                    note = "at %.1f s, %s bytes" % (entry["at"], format(entry["bytes"], ","))
                except Exception as problem:
                    failed += 1
                    note = "no picture: %s" % (problem if isinstance(problem, NoPicture) else type(problem).__name__)
                print("%s  tall %s %s" % (prompt_id, model, note), flush=True)

            async def one_loop(prompt_id, model, plan):
                nonlocal failed
                try:
                    entry = await take_loop(studio, episodes[prompt_id], model, plan)
                    record = read_records()[prompt_id]
                    record["loop"][model] = entry
                    write_record(prompt_id, record)
                    note = "%s bytes" % format(entry["bytes"], ",")
                except Exception as problem:
                    failed += 1
                    note = "no picture: %s" % (problem if isinstance(problem, NoPicture) else type(problem).__name__)
                print("%s  loop %s %s" % (prompt_id, model, note), flush=True)

            loops = [(i, model, plan) for i in args.loop for model, plan in records[i]["loop"].items()]
            await asyncio.gather(*(one(i) for i in todo))
            await asyncio.gather(*(one_tall(*t) for t in talls))
            await asyncio.gather(*(one_loop(*each) for each in loops))
    if todo or talls or loops:
        print("%d taken, %d without a picture" % (len(todo) + len(talls) + len(loops) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))  # so the temporary folder goes away too
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit("stopped")
