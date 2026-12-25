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
  function Lane(el, build, lab, open) {
    const box = $('.box', el), over = $('.over', box), tag = $('.tag span', box), say = $('.say', box), who = $('.who', el);
    let frame = null, run = 0, timer = 0, gone = () => {}, sizing = 0;

    function state(name, text) {
      box.dataset.state = name; say.textContent = text || '';
      tag.textContent = name === 'live' ? (mouse.matches ? 'Play with it' : 'Play it full screen')
        : name === 'failed' ? 'Try again'
        : name === 'loading' ? 'Loading' + (build.bytes > 1e6 ? ' ' + size(build.bytes) : '') + '\u2026'
        : 'Play' + (build.bytes > BIG ? ' (' + size(build.bytes) + ')' : '');
      over.setAttribute('aria-label', build.name + ', ' + build.title + ': ' + tag.textContent);
    }
    // Builds are drawn at a comfortable size and scaled into the lane, so a narrow lane still shows the whole scene.
    function fit() {
      const w = box.clientWidth, h = box.clientHeight;
      if (!frame || !w || !h) return;
      const k = Math.min(1, w >= h ? h / 640 : w / 430);
      frame.style.width = Math.ceil(w / k) + 'px'; frame.style.height = Math.ceil(h / k) + 'px';
      frame.style.transform = 'scale(' + k + ')';
    }
    new ResizeObserver(() => { clearTimeout(sizing); sizing = setTimeout(fit, 120); }).observe(box);

    function letGo() {
      if (!el.classList.contains('mine')) return;
      el.classList.remove('mine');
      if (frame) { frame.inert = true; over.focus({ preventScroll: true }); }
    }
    function take() {   // hand mouse and keyboard to the build; Escape or "Let go" gives them back
      if (!frame) return;
      el.classList.add('mine'); frame.inert = false; frame.focus({ preventScroll: true });
    }
    function stop() {
      run++; clearTimeout(timer); gone(); letGo();
      if (frame) { frame.remove(); frame = null; }
      state('still');
    }
    // Resolves when the build shows (or fails), so several can start one after another.
    async function start() {
      stop(); const me = run;
      state('loading');
      let url;
      try {
        // GitHub's file host drops a request now and then: ask once more before giving up. The lane needs its 0.4 s to open anyway.
        const file = lab.buildUrl(build).catch(() => wait(1200).then(() => lab.buildUrl(build)));
        [url] = await Promise.all([file, wait(calm ? 0 : 460)]);
      } catch (_) {
        if (me === run) state('failed', navigator.onLine === false ? 'You are offline.' : 'This build did not arrive.');
        return;
      }
      if (me !== run) return;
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
      if (s === 'live') take();
      else if (s !== 'loading') { if (el.classList.contains('open')) start(); else open(true); }
    });
    who.addEventListener('click', () => { if (el.classList.contains('open')) open(false); else open(true); });
    el.addEventListener('click', e => { if (el.classList.contains('shut') && !e.target.closest('.who,.over')) open(true); });
    $('.again', el).addEventListener('click', start);
    $('.free', el).addEventListener('click', letGo);
    state('still');
    return {
      el, build, start, stop,
      get busy() { return !!frame || box.dataset.state === 'loading'; },
      show(on, shut) {   // open, or closed beside an open one, or simply one of equals
        el.classList.toggle('open', on); el.classList.toggle('shut', shut);
        who.setAttribute('aria-pressed', String(on)); over.tabIndex = shut ? -1 : 0;
        if (!on) stop();
      }
    };
  }

  // ------------------------------------------------------------ one prompt's lanes
  const labs = [];
  function Lab(el) {
    const builds = JSON.parse($('script[type="application/json"]', el).textContent), row = $('.lanes', el);
    const mode = el.dataset.start, first = +el.dataset.first || 0, page = document.body.classList.contains('prompt-page');
    const lab = window.PromptLab.create({ base: el.dataset.up });
    let film = $('.film', row), now = null, seen = false, loaded = document.readyState === 'complete', away = 0, turn = 0, byHand = false, reel = () => {};
    const side = () => mode === 'all' && wide.matches && mouse.matches && strong && !calm && !saving;   // room and power to run a whole row at once
    // touching a closed lane opens it; touching the name of the only open one shows the whole row again
    const lanes = $$('.lane[data-i]', row).map((l, i) => Lane(l, builds[i], lab, hand => { if (hand || now === 'all') open(i, true); else if (side()) open('all'); }));
    const gentle = b => moving && b.bytes <= BIG;

    // k: a lane's number, 'film', 'all' side by side, or null = all the same width and nothing running
    function open(k, hand) {
      now = k; byHand = !!hand; turn++;
      const one = typeof k === 'number';
      lanes.forEach((l, i) => l.show(k === 'all' || k === i, one ? k !== i : k === 'film'));
      if (film) {
        film.classList.toggle('open', k === 'film'); film.classList.toggle('shut', k !== 'film');
        $('.who', film).setAttribute('aria-pressed', String(k === 'film' || wide.matches));
      }
      row.classList.toggle('some', one || k === 'film');
      tell(); reel();
      if (!hand || !one) return wake();
      claim(); count('play/' + builds[k].id + '/' + builds[k].model);
      if (page) history.replaceState(null, '', '#' + builds[k].model);
      if (builds[k].bytes <= BIG) lanes[k].start();
    }
    function claim() { labs.forEach(x => { if (x !== me) x.rest(); }); }
    async function wake() {   // start what is on screen and may start by itself, one after another
      const t = ++turn;
      if (!seen || !loaded || !moving || labs.some(x => x !== me && x.held())) return;
      if (now === null) {
        if (mode !== 'all') return;
        // the front page on a phone: three pictures first, then the first lane opens once its build has arrived
        try { await lab.buildUrl(builds[first]); await wait(700); } catch (_) { return; }
        if (t === turn && now === null && seen && moving) open(first);
        return;
      }
      for (const l of lanes) {
        if (t !== turn || !seen || !moving) return;   // a newer call has taken over
        if (l.el.classList.contains('open') && !l.busy && gentle(l.build)) { claim(); await l.start(); }
      }
    }
    function tell() {   // on a prompt's page, the words under the lanes follow the open lane
      if (!page) return;
      const b = builds[typeof now === 'number' ? now : first], filmed = $('[data-filmed]');
      $('.made').hidden = now === 'film' || now === 'all'; if (filmed) filmed.hidden = now !== 'film';
      $('[data-name]').textContent = b.name; $('[data-look]').textContent = b.look; $('[data-line]').textContent = b.line;
      if (all) all.textContent = now === 'all' ? 'One at a time' : all.dataset.label;
    }
    const all = page ? $('[data-all]') : null;
    if (all) {
      all.dataset.label = all.textContent;
      all.addEventListener('click', async () => {
        if (now === 'all') return open(first, true);
        open('all'); byHand = true; claim();
        if (!moving) for (const l of lanes) if (now === 'all' && l.build.bytes <= BIG) await l.start();   // paused, but asked for
      });
    }

    // the film: silent and by itself while on screen, sound on a tap
    if (film && film.hasAttribute('data-local') && !/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) { film.remove(); film = null; }
    if (!film) el.classList.remove('has-film');
    else {
      const v = $('video', film), snd = $('.sound', film);
      let inView = false, asked = false;
      const showing = () => wide.matches || film.classList.contains('open');
      film.hidden = false; v.controls = false;
      reel = () => {
        if (!film) return;
        const run = inView && showing() && (moving || asked);
        if (run) v.play().catch(() => {}); else v.pause();
        snd.textContent = !run && !(moving || asked) ? 'Play the short' : v.muted ? 'Tap for sound' : 'Mute';
      };
      const tap = () => {
        if (!showing()) return open('film');
        if (!moving && !asked) { asked = true; v.muted = false; } else v.muted = !v.muted;
        reel();
      };
      film.addEventListener('click', tap);
      new IntersectionObserver(es => { inView = es[es.length - 1].isIntersecting; reel(); }, { threshold: .3 }).observe(film);
      v.addEventListener('error', () => {   // the film is gone: no empty lane
        if (!film) return;
        film.remove(); film = null; el.classList.remove('has-film'); if (now === 'film') open(first);
      });
    }

    const me = {
      rest() { byHand = false; turn++; lanes.forEach(l => l.stop()); },
      held: () => byHand && seen,
      nudge: () => { if (seen) wake(); },
      pause() { if (!moving) me.rest(); reel(); wake(); }
    };
    labs.push(me);
    new IntersectionObserver(es => {
      const e = es[es.length - 1]; clearTimeout(away);
      if (e.intersectionRatio >= .3) { if (!seen) { seen = true; wake(); } }
      else if (!e.isIntersecting) {   // off screen: stop using the battery, and let whatever is on screen have its turn
        seen = false; away = setTimeout(me.rest, 2500); labs.forEach(x => { if (x !== me) x.nudge(); });
      }
    }, { threshold: [0, .3] }).observe(row);
    if (!loaded) addEventListener('load', () => { loaded = true; setTimeout(wake, 200); });
    wide.addEventListener('change', () => {
      if (now === 'all' && !wide.matches) open(first); else if (now === 'film' && wide.matches) open(first); else reel();
    });

    const asked = page ? builds.findIndex(b => '#' + b.model === decodeURIComponent(location.hash)) : -1;
    if (asked >= 0) open(asked);
    else if (mode === 'one') open(film && !wide.matches ? 'film' : first);
    else open(side() ? 'all' : null);
  }

  // ------------------------------------------------------------ one button that stops everything that moves
  const pause = $('.pause');
  if (pause) {
    const show = () => {
      pause.setAttribute('aria-pressed', String(!moving)); pause.lastElementChild.textContent = moving ? 'Pause' : 'Play';
      pause.setAttribute('aria-label', moving ? 'Pause everything that moves' : 'Let things play by themselves');
    };
    show();
    pause.addEventListener('click', () => { moving = !moving; memory.set(!moving); show(); labs.forEach(l => l.pause()); });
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
    const u = e.target.closest('[data-unfold]');
    if (u) { $('.long').classList.remove('long'); u.remove(); return; }
    const r = e.target.closest('[data-random]');
    if (r) {
      const s = await (await fetch(r.dataset.random + 'api/v1/search.json')).json(), all = s.episodes || s.newest;
      location.href = r.dataset.random + 'p/' + all[Math.floor(Math.random() * all.length)].id + '/';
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
      const a = $('a', li), small = $('small', li), d = li.dataset, made = extra.made[d.id] || [];
      return { li, a, small, made, theme: d.theme, href: a.getAttribute('href'), note: small.textContent,
        text: plain([li.textContent, d.words, d.id, d.id.slice(2), themeName[d.theme], ...made].join(' ')) };
    });
    const url = new URLSearchParams(location.search);
    let theme = url.get('theme') || '', open = false;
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
          c.a.setAttribute('href', c.href + (who ? '#' + who : '')); c.small.textContent = (who && c.made[col]) || c.note;
        }
      });
      chips.forEach(c => c.setAttribute('aria-pressed', String(c.dataset.theme === theme)));
      found.textContent = !narrowed ? '' : n ? n + (n === 1 ? ' prompt' : ' prompts') : 'Nothing matches. Try one plain word, like \u201cocean\u201d.';
      all.hidden = narrowed || open || items.length <= FIRST;
      if (typed) {   // keep the choice in the address, so Back and shared links bring it back
        const p = new URLSearchParams(); if (q.value.trim()) p.set('q', q.value.trim()); if (theme) p.set('theme', theme); if (who) p.set('ai', who);
        history.replaceState(null, '', location.pathname + (String(p) ? '?' + p : '') + location.hash);
      }
    }
    form.addEventListener('input', () => apply(true));
    form.addEventListener('click', e => { const c = e.target.closest('[data-theme]'); if (c) { theme = c.dataset.theme === theme ? '' : c.dataset.theme; apply(true); } });
    all.addEventListener('click', () => { open = true; apply(false); if (cards[FIRST]) cards[FIRST].a.focus({ preventScroll: true }); });
    apply(false);
  }

  if (window.PromptLab) $$('.lab').forEach(Lab);
})();
