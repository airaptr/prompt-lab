/* Prompt Lab pages: the lanes that run the builds, copy buttons, votes, search and filters. No framework.
 * Builds come only through sdk.js: fetched from their commit-pinned address, checked by sha256, shown from a blob.
 * One build runs at a time, unless a big screen shows all of one prompt's builds side by side. */
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const mouse = matchMedia('(hover: hover) and (pointer: fine)'), wide = matchMedia('(min-width: 760px)');
  const saving = !!(navigator.connection && navigator.connection.saveData);
  const strong = (navigator.hardwareConcurrency || 8) >= 4;
  const BIG = 3e6;   // bytes. Bigger builds never start by themselves and say their size first.
  const size = n => n >= 1e6 ? Math.round(n / 1e6) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const memory = {   // Pause is remembered while the tab is open; storage can be blocked, then it just is not remembered
    get() { try { return sessionStorage.getItem('paused'); } catch (_) { return null; } },
    set(on) { try { if (on) sessionStorage.setItem('paused', '1'); else sessionStorage.removeItem('paused'); } catch (_) {} }
  };
  let moving = !calm && !saving && !memory.get();   // may things start by themselves?

  // the same visit counter the site already used; it counts nothing on localhost
  function count(path) {
    try { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({ path, title: path.split('/')[0], event: true }); } catch (_) {}
  }
  function toast(text) {
    const t = $('#toast'); if (!t) return;
    t.textContent = text; clearTimeout(toast.h); toast.h = setTimeout(() => { t.textContent = ''; }, 1800);
  }

  // ------------------------------------------------------------ one lane: it can run one build
  // touched(how): 'name' = its name, 'open' = its picture while nothing runs in it, 'in' = its running build
  function Lane(el, build, lab, touched) {
    const box = $('.box', el), over = $('.over', box), tag = $('.tag span', box), say = $('.say', box), who = $('.who', el);
    let frame = null, run = 0, timer = 0, gone = () => {}, sizing = 0, fetching = null;

    function state(name, text) {
      box.dataset.state = name; say.textContent = text || '';
      const row = el.parentNode.classList.contains('row-live') && build.bytes <= BIG;   // in a row that plays by itself a click enlarges
      tag.parentNode.classList.toggle('bare', row);
      tag.textContent = name === 'failed' ? 'Try again'
        : row ? 'Enlarge and try it'
        : name === 'live' ? (mouse.matches ? 'Play with it' : 'Open full screen')
        : name === 'loading' ? 'Loading' + (build.bytes > 1e6 ? ' ' + size(build.bytes) : '') + '\u2026'
        : 'Play' + (build.bytes > BIG ? ' (' + size(build.bytes) + ')' : '');
      over.setAttribute('aria-label', build.name + ', ' + build.title + ': ' + tag.textContent);
    }
    const word = () => { if (box.dataset.state !== 'failed') state(box.dataset.state); };
    // Builds are drawn at a comfortable size and scaled into the lane, so a narrow lane still shows the whole scene.
    function fit() {
      const w = box.clientWidth, h = box.clientHeight;
      if (!frame || !w || !h) return;
      const k = Math.min(1, w >= h ? h / 640 : w / 430);
      frame.style.width = Math.ceil(w / k) + 'px'; frame.style.height = Math.ceil(h / k) + 'px';
      frame.style.transform = 'scale(' + k + ')';
    }
    new ResizeObserver(() => { if (!sizing) sizing = setTimeout(() => { sizing = 0; fit(); }, 110); }).observe(box);

    function letGo() {
      if (!el.classList.contains('mine')) return;
      const had = frame && document.activeElement === frame;
      el.classList.remove('mine');
      if (frame) frame.inert = true;
      if (had) over.focus({ preventScroll: true });
    }
    function take() {   // hand mouse and keyboard to the build; Escape or "Let go" gives them back
      if (!frame) return;
      el.classList.add('mine'); frame.inert = false; frame.focus({ preventScroll: true });
    }
    function stop() {
      run++; clearTimeout(timer); gone(); letGo();
      if (fetching) { fetching.abort(); fetching = null; }
      if (frame) { frame.remove(); frame = null; }
      state('still');
    }
    // Resolves when the build shows (or fails), so several can start one after another. calmly: ms to leave a lane that is still opening.
    async function start(calmly) {
      stop(); const me = run, { signal } = fetching = new AbortController();
      state('loading');
      let url;
      try {
        // GitHub's file host drops a request now and then: ask once more before giving up.
        const file = lab.buildUrl(build, { signal }).catch(e => { if (signal.aborted) throw e; return wait(1200).then(() => lab.buildUrl(build, { signal })); });
        [url] = await Promise.all([file, wait(calmly || 0)]);
      } catch (_) {
        if (me === run) state('failed', navigator.onLine === false ? 'You are offline.' : 'This build did not arrive.');
        return;
      }
      if (me !== run) return;
      fetching = null;
      // A new iframe for every run: changing one iframe's address would add steps to the Back button.
      const f = frame = document.createElement('iframe');
      f.title = build.name + '\u2019s build of \u201c' + build.title + '\u201d';
      // Until someone takes control the build can only be watched: no focus grabbing, no swallowed scrolling, no sudden sound.
      f.inert = true;
      f.allow = "fullscreen; gamepad; accelerometer; gyroscope; xr-spatial-tracking; autoplay 'none'";
      f.src = url; fit();
      await new Promise(done => {
        const shown = () => { clearTimeout(timer); if (me === run) state('live'); done(); };
        f.addEventListener('load', () => {
          try { f.contentWindow.addEventListener('keydown', e => { if (e.key === 'Escape') letGo(); }, true); } catch (_) {}
          setTimeout(shown, 250);
        });
        timer = setTimeout(shown, 9000);   // a slow outside library must not hide a build that already draws
        gone = done; box.insertBefore(f, over);
      });
    }
    over.addEventListener('click', e => {
      const s = box.dataset.state;
      if (s === 'live' && !mouse.matches) return;   // a finger needs room: follow the link to the full-screen player
      e.preventDefault();
      if (s !== 'loading' || el.parentNode.classList.contains('row-live')) touched(s === 'live' ? 'in' : 'open');
    });
    who.addEventListener('click', () => touched('name'));
    el.addEventListener('click', e => { if (el.classList.contains('shut') && !e.target.closest('.who,.over')) touched('open'); });
    $('.again', el).addEventListener('click', () => touched('again'));
    $('.free', el).addEventListener('click', letGo);
    state('still');
    return {
      el, build, start, stop, take, letGo, word,
      get busy() { return !!frame || box.dataset.state === 'loading'; },
      show(on, shut) {   // open, or closed beside an open one, or simply one of equals
        el.classList.toggle('open', on); el.classList.toggle('shut', shut);
        who.setAttribute('aria-pressed', String(on)); over.tabIndex = shut ? -1 : 0; word();
      }
    };
  }

  // ------------------------------------------------------------ one prompt's lanes
  const labs = [];
  function Lab(el) {
    const builds = JSON.parse($('script[type="application/json"]', el).textContent), row = $('.lanes', el);
    const mode = el.dataset.start, first = +el.dataset.first || 0, page = document.body.classList.contains('prompt-page');
    const lab = window.PromptLab.create({ base: el.dataset.up });
    let now = null, moved = 0, seen = false, loaded = document.readyState === 'complete', away = 0, turn = 0, byHand = false, tired = false, loops = null;
    const side = () => wide.matches && mouse.matches && strong && !calm && !saving;   // room and power to run a whole row at once
    const lanes = $$('.lane[data-i]', row).map((l, i) => Lane(l, builds[i], lab, how => {
      if (how === 'in') { open(i, true); lanes[i].take(); }                       // it grows, keeps running, and is yours
      else if (how === 'name' && now === i && rowful()) open('all');              // the name of the only open lane: the whole row again
      else if (how === 'again' || (how === 'open' && now === 'all' && builds[i].bytes > BIG) || (how === 'name' && now === i)) {   // start (or restart) it where it is
        if (how === 'name' && lanes[i].busy) return;
        claim(); byHand = true; lanes[i].start();
      }
      else open(i, true, how === 'open');   // "Play (27 MB)" was on the picture: a tap there means yes, a tap on the name does not
    }));
    const rowful = () => side() && (mode === 'all' || mode === 'wait');
    const gentle = b => moving && b.bytes <= BIG;
    const opening = () => calm || !wide.matches ? 0 : Math.max(0, 460 - (performance.now() - moved));   // lanes take 0.4 s to change width

    // k: a lane's number, 'all' side by side, or null = all the same and nothing running
    function open(k, hand, sure) {
      now = k; byHand = !!hand; turn++; moved = performance.now();
      const one = typeof k === 'number';
      lanes.forEach((l, i) => { const on = k === 'all' || k === i; if (!on) l.stop(); else if (!one) l.letGo(); l.show(one && on, one && !on); });
      row.classList.toggle('some', one); if (hand) tired = false;
      row.classList.toggle('row-live', k === 'all' && moving && !tired);
      lanes.forEach(l => l.word()); tell(); stir();
      if (!hand || !one) return wake();
      claim(); count('play/' + builds[k].id + '/' + builds[k].model);
      if (page) history.replaceState(null, '', '#' + builds[k].model);
      if ((sure || builds[k].bytes <= BIG) && !lanes[k].busy) lanes[k].start(opening());
    }
    function claim() { labs.forEach(x => { if (x !== me) x.rest(); }); }
    async function wake() {   // start what is on screen and may start by itself, one after another
      const t = ++turn;
      if (!seen || !loaded || !moving || now === null || labs.some(x => x !== me && x.held())) return;
      if (now === 'all' && !tired) builds.forEach(b => { if (gentle(b)) lab.buildUrl(b).catch(() => {}); });   // fetch together, start in turn
      for (let i = 0; i < lanes.length; i++) {
        if (t !== turn || !seen || !moving) return;   // a newer call has taken over
        if ((now === i || (now === 'all' && (!tired || i === first))) && !lanes[i].busy && gentle(builds[i])) { claim(); await lanes[i].start(opening()); }
      }
      if (t !== turn || now !== 'all' || byHand || tired) return;
      let frames = 0; const t0 = performance.now();   // too much for this computer? then only one keeps running
      while (performance.now() - t0 < 2000) { await new Promise(requestAnimationFrame); frames++; }
      if (t !== turn || now !== 'all' || frames >= 12) return;
      tired = true; row.classList.remove('row-live');
      lanes.forEach((l, i) => { if (i !== first) l.stop(); l.word(); });
    }
    function tell() {   // on a prompt's page, the words under the lanes follow what is on them
      if (!page) return;
      const b = builds[typeof now === 'number' ? now : first], what = typeof now === 'number' ? 'one' : 'all';
      $$('[data-when]').forEach(x => { x.hidden = x.dataset.when !== what; });
      $('[data-name]').textContent = b.name; $('[data-look]').textContent = b.look; $('[data-line]').textContent = b.line;
      if (all) all.hidden = !rowful() || now === 'all';
    }
    // On a phone the pictures of a waiting row move a little: small looping pictures, fetched last, gone at the first touch.
    async function stir() {
      const go = now === null && moving && seen && loaded && !wide.matches && builds.every(b => b.loop);
      if (!go) { if (loops) loops.forEach(i => i.remove()); loops = null; return; }
      if (loops) return;
      const mine = loops = builds.map(b => { const i = new Image(208, 500); i.alt = ''; i.src = b.loop; return i; });
      try { await Promise.all(mine.map(i => i.decode())); } catch (_) { return; }
      if (loops === mine) mine.forEach((i, k) => $('.poster', lanes[k].el).append(i));   // all at once, so they move together
    }
    const all = page ? $('[data-all]') : null;
    if (all) all.addEventListener('click', async () => {
      open('all', true); claim();
      if (!moving) for (const l of lanes) if (now === 'all' && !l.busy && l.build.bytes <= BIG) await l.start();   // paused, but asked for
    });

    const me = {
      rest() { byHand = false; turn++; lanes.forEach(l => l.stop()); },
      held: () => byHand && seen,
      nudge: () => { if (seen) wake(); },
      pause() { if (!moving) me.rest(); row.classList.toggle('row-live', now === 'all' && moving && !tired); lanes.forEach(l => l.word()); stir(); wake(); }
    };
    labs.push(me);
    new IntersectionObserver(es => {
      const e = es[es.length - 1]; clearTimeout(away);
      if (e.intersectionRatio >= .3) { if (!seen) { seen = true; stir(); wake(); } }
      else if (!e.isIntersecting) {   // off screen: stop using the battery, and let whatever is on screen have its turn
        seen = false; stir(); away = setTimeout(me.rest, 2500); labs.forEach(x => { if (x !== me) x.nudge(); });
      }
    }, { threshold: [0, .3] }).observe(row);
    if (!loaded) addEventListener('load', () => { loaded = true; setTimeout(() => { stir(); wake(); }, 200); });
    // how it begins, and again when a window or a turned phone crosses between small and big
    const begin = () => open(mode === 'still' ? null : rowful() ? 'all' : mode === 'wait' && !wide.matches ? null : first);
    wide.addEventListener('change', () => { if (typeof now !== 'number' || !byHand) begin(); else tell(); });
    const asked = page ? builds.findIndex(b => '#' + b.model === decodeURIComponent(location.hash)) : -1;
    if (asked >= 0) open(asked); else begin();
  }

  // ------------------------------------------------------------ the film: silent and by itself while on screen, sound on a tap
  let reel = () => {};
  (function () {
    const block = $('.reel'), slot = $('.filmslot'), band = $('.band');
    const gone = () => { if (block) block.remove(); if (band) band.classList.remove('with-film'); reel = () => {}; };
    if (!block || (block.hasAttribute('data-local') && !/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname))) return gone();
    const v = $('video', block), sound = $('.sound', block), home = block.previousElementSibling, tap = mouse.matches ? 'Click' : 'Tap';
    let inView = false, asked = false;
    const seat = () => { if (wide.matches) slot.append(block); else home.after(block); };   // beside the prompt where there is room
    reel = quiet => {
      if (quiet) { asked = false; v.muted = true; }
      if (inView && (moving || asked)) v.play().catch(() => {}); else v.pause();
      sound.textContent = !moving && !asked ? 'Play it' : v.muted ? tap + ' for sound' : 'Sound off';
    };
    block.hidden = false; v.controls = false; seat(); reel();
    $('.film', block).addEventListener('click', () => { if (!moving && !asked) { asked = true; v.muted = false; } else v.muted = !v.muted; reel(); });
    new IntersectionObserver(es => { inView = es[es.length - 1].isIntersecting; reel(); }, { threshold: .3 }).observe(v);
    wide.addEventListener('change', seat);
    v.addEventListener('error', gone);
  })();

  // ------------------------------------------------------------ one button that stops everything that moves
  const pause = $('.pause');
  if (pause) {
    const show = () => {
      document.documentElement.classList.toggle('paused', !moving);
      pause.setAttribute('aria-pressed', String(!moving)); pause.lastElementChild.textContent = moving ? 'Pause all' : 'Play';
      pause.setAttribute('aria-label', moving ? 'Pause everything that moves' : 'Let things play by themselves');
    };
    show();
    pause.addEventListener('click', () => { moving = !moving; memory.set(!moving); show(); labs.forEach(l => l.pause()); reel(!moving); });
  }

  // ------------------------------------------------------------ the front page types its prompt out, once
  const typed = $('[data-typed]');
  if (typed && moving && scrollY < 200) {
    const said = $('.in', typed), rest = $('.to', typed), line = said.textContent, t0 = performance.now();
    (function type() {
      const n = moving ? Math.round(line.length * Math.min(1, (performance.now() - t0) / 1300)) : line.length;
      said.textContent = line.slice(0, n); rest.textContent = line.slice(n);
      if (n < line.length) requestAnimationFrame(type);
    })();
  }

  // ------------------------------------------------------------ copy, unfold, surprise
  document.addEventListener('click', async e => {
    const c = e.target.closest('[data-copy]');
    if (c) {
      const text = $(c.dataset.copy).textContent;
      try { await navigator.clipboard.writeText(text); }
      catch (_) { const t = document.createElement('textarea'); t.value = text; t.style.position = 'fixed'; document.body.append(t); t.select(); document.execCommand('copy'); t.remove(); c.focus(); }
      toast(c.dataset.done); count(c.dataset.event); return;
    }
    const d = e.target.closest('a[data-save]');   // the same checked file the lanes run; without JavaScript the link still shows it
    if (d && !e.metaKey && !e.ctrlKey) {
      e.preventDefault(); if (d.dataset.busy) return; d.dataset.busy = '1'; toast('Getting the file\u2026');
      try {
        const a = document.createElement('a'); a.href = await window.PromptLab.create({ base: d.dataset.up }).buildUrl({ url: d.href, sha256: d.dataset.sha, path: d.dataset.save });
        a.download = d.dataset.save; document.body.append(a); a.click(); a.remove(); toast('Saved ' + d.dataset.save); count('save-build/' + d.dataset.save);
      } catch (_) { toast(navigator.onLine === false ? 'You seem to be offline.' : 'The file did not arrive. Try again.'); }
      delete d.dataset.busy; return;
    }
    const u = e.target.closest('[data-unfold]');
    if (u) { const box = $('.long'); box.classList.remove('long'); u.remove(); box.tabIndex = -1; box.focus({ preventScroll: true }); return; }
    const r = e.target.closest('[data-random]');
    if (r) {   // the list is already on the front page and on the AIs' pages; elsewhere it is one small file away
      let ids = $$('[data-grid] li').map(x => x.dataset.id);
      try { if (!ids.length) { const s = await (await fetch(r.dataset.random + 'api/v1/search.json')).json(); ids = (s.episodes || s.newest).map(x => x.id); } }
      catch (_) { return toast('You seem to be offline.'); }
      location.href = r.dataset.random + 'p/' + ids[Math.floor(Math.random() * ids.length)] + '/';
    }
  });

  // ------------------------------------------------------------ votes, from the site's own hourly count
  const picks = $('[data-leader]');
  if (picks) new IntersectionObserver(async (es, o) => {
    if (!es.some(e => e.isIntersecting)) return; o.disconnect();
    try {
      const v = ((await (await fetch(picks.dataset.leader)).json()).episodes[picks.dataset.id] || {}).votes; if (!v) return;
      const total = Object.values(v).reduce((a, b) => a + b, 0);
      if (total) $$('[data-votes]', picks).forEach(x => { const n = v[x.dataset.votes] || 0; x.textContent = n + (n === 1 ? ' vote' : ' votes'); });
      else $('[data-tally]').textContent = 'No votes yet. You need a free GitHub account to react.';
    } catch (_) {}
  }, { rootMargin: '300px' }).observe(picks);

  // ------------------------------------------------------------ search and filters over a list that is already in the page
  const grid = $('[data-grid]');
  if (grid) {
    const FIRST = 24, items = $$('li', grid), form = $('.find'), q = form.q, ai = $('[data-ai]', form), chips = $$('[data-theme]', form);
    const found = $('[data-found]'), all = $('[data-more]'), extra = $('#made') ? JSON.parse($('#made').textContent) : { ais: [], made: {} };
    const plain = t => ' ' + t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
    const themeName = {}; chips.forEach(c => { themeName[c.dataset.theme] = c.firstChild.textContent; });
    const cards = items.map(li => {
      const a = $('a', li), small = $('small', li), d = li.dataset, made = extra.made[d.id] || [], said = $$('b,small,q,.txt span', li).map(x => x.textContent);
      return { li, a, small, made, pic: $('.pic', li), mark: $('.mark', li), theme: d.theme, href: a.getAttribute('href'), note: small.textContent,
        text: plain([...said, d.words, d.id, d.id.slice(2), themeName[d.theme], ...made].join(' ')) };
    });
    // With one AI chosen, a card shows that AI's own picture, or else its colour and what it made in words.
    function dress(c, col) {
      const own = col < 0 || (c.mark && c.mark.classList.contains('L' + col % 6));
      let face = $('.face', c.pic);
      if (!own && !face) { face = document.createElement('span'); c.pic.append(face); }
      if (face) { face.hidden = own; if (!own) { face.className = 'face said d L' + col % 6 + (c.made[col].length > 62 ? ' long-look' : ''); face.textContent = c.made[col]; } }
      c.small.textContent = col >= 0 && own ? c.made[col] : c.note;
    }
    const url = new URLSearchParams(location.search);
    let theme = url.get('theme') || '', open = url.has('all');
    if (!(theme in themeName)) theme = '';
    q.value = url.get('q') || ''; if (ai) { ai.value = url.get('ai') || ''; if (ai.selectedIndex < 0) ai.value = ''; }

    function apply(typed) {
      const words = plain(q.value).split(' ').filter(Boolean), who = ai ? ai.value : '', col = extra.ais.indexOf(who);
      const narrowed = !!(words.length || theme || who);
      let n = 0;
      cards.forEach(c => {
        const ok = (!theme || c.theme === theme) && (!who || c.made[col] != null) && words.every(w => c.text.includes(' ' + w));
        if (ok) n++;
        c.li.hidden = !ok || (!narrowed && !open && n > FIRST);
        if (ai) {   // with one AI chosen, each card says what that AI made and opens on it
          c.a.setAttribute('href', c.href + (who ? '#' + who : '')); if (ok) dress(c, col);
        }
      });
      chips.forEach(c => c.setAttribute('aria-pressed', String(c.dataset.theme === theme)));
      found.textContent = !narrowed ? '' : n ? n + (n === 1 ? ' prompt' : ' prompts') : 'Nothing matches. Try one plain word, like \u201cocean\u201d.';
      all.hidden = narrowed || open || items.length <= FIRST;
      if (typed) {   // keep the choice in the address, so Back and shared links bring it back
        const p = new URLSearchParams(); if (open) p.set('all', ''); if (q.value.trim()) p.set('q', q.value.trim()); if (theme) p.set('theme', theme); if (who) p.set('ai', who);
        history.replaceState(null, '', location.pathname + (String(p) ? '?' + String(p).replace('all=', 'all') : '') + location.hash);
      }
    }
    form.addEventListener('input', () => apply(true));
    form.addEventListener('click', e => { const c = e.target.closest('[data-theme]'); if (c) { theme = c.dataset.theme === theme ? '' : c.dataset.theme; apply(true); } });
    all.addEventListener('click', () => { open = true; apply(true); if (cards[FIRST]) cards[FIRST].a.focus({ preventScroll: true }); });
    apply(false);
  }

  if (window.PromptLab) $$('.lab').forEach(Lab);
})();
