/* Prompt Lab pages: the live stage, copy buttons, search and filters. No framework.
 * Builds come only through sdk.js: fetched from their commit-pinned address, checked by sha256, shown from a blob.
 * One build runs at a time unless someone on a big screen asks for all of them. */
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const mouse = matchMedia('(hover: hover) and (pointer: fine)');
  const wide = matchMedia('(min-width: 900px)');
  const saving = !!(navigator.connection && navigator.connection.saveData);
  const BIG = 3e6;   // bytes. Bigger builds never start by themselves and say their size first.
  const size = n => n >= 1e6 ? Math.round(n / 1e6) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';

  // the same visit counter the site already used; it counts nothing on localhost
  function count(path) {
    try { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({ path, title: path.split('/')[0], event: true }); } catch (_) {}
  }
  function toast(text) {
    const t = $('#toast'); if (!t) return;
    t.textContent = text; t.classList.add('on'); clearTimeout(toast.h); toast.h = setTimeout(() => t.classList.remove('on'), 1600);
  }

  // ------------------------------------------------------------ one frame that runs one build at a time
  function Pane(box, lab) {
    const poster = $('.poster', box), over = $('.over', box), chip = $('.chip', box), say = $('.say', box);
    let build = null, frame = null, run = 0, timer = 0, gone = () => {};

    function state(name, text) {
      box.dataset.state = name; say.textContent = text || '';
      chip.textContent = name === 'live' ? (mouse.matches ? 'Click to play with it' : 'Tap to play full screen')
        : name === 'failed' ? 'Try again'
        : name === 'loading' ? 'Loading' + (build.bytes > 1e6 ? ' ' + size(build.bytes) : '') + '\u2026'
        : 'Play' + (build.bytes > BIG ? ' (' + size(build.bytes) + ')' : '');
      over.setAttribute('aria-label', build.name + ', ' + build.title + ': ' + chip.textContent);
    }
    function letGo() {
      if (!box.classList.contains('mine')) return;
      box.classList.remove('mine'); over.hidden = false;
      if (frame) { frame.inert = true; over.focus({ preventScroll: true }); }
    }
    function take() {   // hand mouse and keyboard to the build; Escape gives them back
      if (!frame) return;
      box.classList.add('mine'); over.hidden = true; frame.inert = false; frame.focus({ preventScroll: true });
    }
    function stop() {
      run++; clearTimeout(timer); gone(); letGo();
      if (frame) { frame.remove(); frame = null; }
      if (build) state('still');
    }
    function set(b) {
      stop(); build = b;
      box.className = 'stage ' + b.tone; over.href = b.play;
      poster.textContent = '';
      if (b.still) {
        const i = new Image(480, 360); i.src = b.still; i.alt = 'What ' + b.name + ' built: ' + b.look; i.decoding = 'async'; poster.append(i);
      } else {
        const w = document.createElement('span'), k = document.createElement('small');
        w.className = 'words m ' + b.tone; k.textContent = b.name + ' made'; w.append(k, b.look || b.title); poster.append(w);
      }
      state('still');
    }
    // Resolves when the build shows (or fails), so several can start one after another.
    async function start() {
      stop(); const me = run;
      state('loading');
      let url;
      try {
        // GitHub's file host drops a request now and then: ask once more before giving up
        url = await lab.buildUrl(build).catch(() => new Promise(r => setTimeout(r, 1200)).then(() => lab.buildUrl(build)));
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
      f.src = url;
      await new Promise(done => {
        const shown = () => { clearTimeout(timer); if (me === run) state('live'); done(); };
        f.addEventListener('load', () => {
          try { f.contentWindow.addEventListener('keydown', e => { if (e.key === 'Escape') letGo(); }); } catch (_) {}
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
      if (s === 'live') take(); else if (s !== 'loading') start();
    });
    $('.free', box).addEventListener('click', letGo);
    return { box, set, start, stop, letGo, get busy() { return !!frame || box.dataset.state === 'loading'; }, get build() { return build; } };
  }

  // ------------------------------------------------------------ the switch, the stage and what is said about it
  function Lab(el) {
    const sets = JSON.parse($('script[type="application/json"]', el).textContent);
    const lab = window.PromptLab.create({ base: el.dataset.base });
    const live = $('.live', el), bar = $('.switch', el), film = $('.short', el), onPromptPage = document.body.classList.contains('prompt-page');
    let at = 0, now = sets[0].first || 0, seen = false, loaded = document.readyState === 'complete', together = false, away = 0;
    const single = Pane(addFree($('.stage', live)), lab);
    let panes = [single], turn = 0;
    const builds = () => sets[at].builds;
    const gentle = b => !calm && !saving && b.bytes <= BIG;   // may this one start by itself?
    const on = (sel, f) => { const x = $(sel, el); if (x) x.addEventListener('click', f); return x; };

    function addFree(box) {
      if (!$('.free', box)) { const f = document.createElement('button'); f.type = 'button'; f.className = 'free'; f.textContent = 'Let go (Esc)'; box.append(f); }
      return box;
    }
    function tell() {   // what is said around the stage follows what is on it
      const b = builds()[now], short = el.dataset.view === 'short';
      $('.made b', el).textContent = b.name; $('.look', el).textContent = b.look; $('.line', el).textContent = b.line;
      $('[data-full]', el).href = b.play;
      $$('button[data-i]', bar).forEach((x, i) => {
        x.setAttribute('aria-pressed', String(together || (i === now && (!short || wide.matches))));
        const pic = $('img', x), t = builds()[i]; if (pic && t && t.still) pic.src = t.still;
      });
      const f = $('[data-short]', bar); if (f) f.setAttribute('aria-pressed', String(short));
      if (all) all.textContent = together ? 'One at a time' : all.dataset.label;
      el.classList.toggle('together', together);
    }
    async function wake() {   // start what is on screen and may start by itself, one after another
      const me = ++turn;
      for (const p of panes.slice()) {
        if (me !== turn || !seen || !loaded) return;   // a newer call has taken over
        if (!p.busy && gentle(p.build)) await p.start();
      }
    }
    function apart() {
      if (!together) return;
      together = false; panes.forEach(p => p.stop());
      live.textContent = ''; live.append(single.box); live.classList.remove('all'); panes = [single];
    }
    function join() {   // big screens only: every AI's build side by side, each under its own button
      panes.forEach(p => p.stop()); together = true; el.dataset.view = 'live';
      live.textContent = ''; live.classList.add('all'); live.style.setProperty('--n', builds().length);
      panes = builds().map(b => {
        const fig = document.createElement('figure'), cap = document.createElement('figcaption'), box = single.box.cloneNode(true), line = document.createElement('span');
        line.className = 'line'; line.textContent = b.line; cap.append(b.look + ' ', line); fig.append(box, cap); live.append(fig);
        const p = Pane(box, lab); p.set(b); return p;
      });
      tell(); wake();
    }
    function choose(i, byHand) {
      apart(); now = i;
      if (byHand) el.dataset.view = 'live';
      single.set(builds()[i]); tell(); reel();
      if (!byHand) return wake();
      if (onPromptPage) history.replaceState(null, '', '#' + builds()[i].model);
      if (builds()[i].bytes <= BIG) single.start();
      count('play/' + builds()[i].id + '/' + builds()[i].model);
    }

    let reel = () => {};
    const all = on('[data-all]', () => { if (together) choose(now, true); else join(); });
    if (all) all.dataset.label = all.textContent;
    bar.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.hasAttribute('data-short')) { el.dataset.view = 'short'; single.stop(); tell(); reel(); } else choose(+b.dataset.i, true);
    });
    bar.addEventListener('keydown', e => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!d) return;
      const row = $$('button', bar).filter(b => b.offsetParent), i = row.indexOf(document.activeElement); if (i < 0) return;
      e.preventDefault(); row[(i + d + row.length) % row.length].focus();
    });
    on('[data-again]', () => { if (film && film.isConnected && el.dataset.view === 'short' && !wide.matches) { $('video', film).currentTime = 0; reel(); } else panes.forEach(p => p.start()); });
    on('[data-next]', () => {
      at = (at + 1) % sets.length; const s = sets[at], many = together;
      $('[data-words]', el).textContent = s.words; $('[data-page]', el).href = s.page; now = s.first || 0;
      if (many) join(); else { choose(now, false); if (!single.busy && builds()[now].bytes <= BIG) single.start(); }
      count('another/' + s.id);
    });
    wide.addEventListener('change', () => { if (!wide.matches && together) choose(now, false); else tell(); });

    // the film: silent and by itself while on screen, sound on a tap
    if (film) {
      const v = $('video', film), snd = $('.sound', film);
      const drop = () => { film.remove(); el.classList.remove('has-short'); const f = $('[data-short]', bar); if (f) f.remove(); reel = () => {}; if (el.dataset.view === 'short') { el.dataset.view = 'live'; tell(); } };
      if (film.hasAttribute('data-local') && !/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) drop();
      else {
        film.hidden = false; v.controls = calm; v.addEventListener('error', drop);
        let inView = false;
        reel = () => { if (inView && film.offsetParent && !calm && !saving) v.play().catch(() => { v.controls = true; }); else v.pause(); };
        new IntersectionObserver(es => { inView = es[es.length - 1].isIntersecting; reel(); }, { threshold: .3 }).observe(film);
        const flip = () => { v.muted = !v.muted; snd.textContent = v.muted ? 'Tap for sound' : 'Mute'; if (v.paused) v.play().catch(() => {}); };
        snd.addEventListener('click', flip); v.addEventListener('click', () => { if (!v.controls) flip(); });
      }
    }

    new IntersectionObserver(es => {
      const e = es[es.length - 1]; clearTimeout(away);
      if (e.intersectionRatio >= .3) { seen = true; wake(); }
      else if (!e.isIntersecting) { seen = false; away = setTimeout(() => panes.forEach(p => p.stop()), 2500); }   // off screen: stop using the battery
    }, { threshold: [0, .3] }).observe(live);
    if (!loaded) addEventListener('load', () => { loaded = true; setTimeout(wake, 200); });

    const asked = onPromptPage && builds().findIndex(b => '#' + b.model === decodeURIComponent(location.hash));
    if (onPromptPage && asked >= 0) { el.dataset.view = 'live'; now = asked; }
    single.set(builds()[now]); tell();
    // the front page shows every AI's result at once where there is room and power for it
    if (el.hasAttribute('data-together') && wide.matches && mouse.matches && !calm && !saving && (navigator.hardwareConcurrency || 8) >= 4) join();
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
    if (u) { u.closest('section').querySelector('.said').classList.remove('long'); u.remove(); return; }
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
