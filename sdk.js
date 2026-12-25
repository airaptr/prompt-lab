/* Prompt Lab SDK (rapp-static-api/1.1 reader). One script, no dependencies.
 * Reads the static API same-origin (relative paths, CDN-cached, never cache-busted) and fetches build
 * bytes from their commit-pinned raw URL, checks sha256, and hands back a blob URL ready for an iframe.
 *   const lab = PromptLab.create();
 *   const idx = await lab.index();            // counts, first/last, endpoints
 *   const ep  = await lab.episode('ep29');    // prompt, credit, short, guide, prev/next, builds[]
 *   const url = await lab.buildUrl(ep.builds[0]);   // verified blob: URL (same bytes as published)
 */
(function (g) {
  'use strict';
  async function sha256hex(buf) {
    const d = await crypto.subtle.digest('SHA-256', buf);
    return Array.from(new Uint8Array(d), b => b.toString(16).padStart(2, '0')).join('');
  }
  function create(opts) {
    const base = ((opts && opts.base) || '').replace(/\/?$/, '/').replace(/^\/$/, '');
    const json = new Map(), builds = new Map();
    function getJSON(path) {
      if (!json.has(path)) {
        json.set(path, fetch(base + path).then(r => { if (!r.ok) throw new Error(path + ' ' + r.status); return r.json(); })
          .catch(e => { json.delete(path); throw e; }));
      }
      return json.get(path);
    }
    function buildUrl(b, opts) {   // opts.signal (an AbortSignal) stops a download nobody waits for any more
      if (!builds.has(b.sha256)) {
        builds.set(b.sha256, (async () => {
          const r = await fetch(b.url, opts && opts.signal ? { signal: opts.signal } : undefined);
          if (!r.ok) throw new Error('build ' + r.status);
          const buf = await r.arrayBuffer();
          const h = await sha256hex(buf);
          if (h !== b.sha256) throw new Error('fingerprint mismatch for ' + b.path);
          return URL.createObjectURL(new Blob([buf], { type: 'text/html;charset=utf-8' }));
        })().catch(e => { builds.delete(b.sha256); throw e; }));
      }
      return builds.get(b.sha256);
    }
    return {
      index: () => getJSON('api/v1/index.json'),
      search: () => getJSON('api/v1/search.json'),
      searchPage: p => getJSON(p),
      episode: id => getJSON('api/v1/episodes/' + id + '.json'),
      buildUrl,
      getJSON
    };
  }
  g.PromptLab = { create, sha256hex };
})(window);
