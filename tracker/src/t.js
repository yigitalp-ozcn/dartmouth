import { record } from 'rrweb';

(function () {
  var script = document.currentScript || document.querySelector('script[data-site][src*="t.js"]');
  if (!script || window.postclick) return;
  var SITE = script.getAttribute('data-site');
  if (!SITE) return;
  var BASE = new URL(script.src, location.href).origin;
  var PREFIX = script.getAttribute('data-path-prefix') || '';
  var AD_KEYS = ['ad_id', 'adset_id', 'campaign_id', 'utm_source', 'utm_medium', 'utm_campaign', 'fbclid'];
  var SESSION_MS = 30 * 60 * 1000;
  var UA = navigator.userAgent; // read once at load: some browsers report a different UA while the page unloads
  var LS = safeStore(function () { return window.localStorage; });
  var SS = safeStore(function () { return window.sessionStorage; });
  // ?pc_test=1 marks this tab's traffic as a test: stored, never counted (contracts/metrics.md)
  if (/[?&]pc_test=1(&|$)/.test(location.search)) SS.set('pc_test', '1');
  var TEST = SS.get('pc_test') === '1';
  var uuid = function () {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      var r = (Math.random() * 16) | 0; return (c === 'x' ? r : (r & 3) | 8).toString(16);
    });
  };
  var pageViewId = uuid(), maxScroll = 0, lastScrollThreshold = 0;

  function safeStore(get) {
    var mem = {};
    return {
      get: function (k) { try { var v = get().getItem(k); return v === null ? (mem[k] || null) : v; } catch (e) { return mem[k] || null; } },
      set: function (k, v) { mem[k] = v; try { get().setItem(k, v); } catch (e) {} },
      del: function (k) { delete mem[k]; try { get().removeItem(k); } catch (e) {} }
    };
  }
  function getCookie(n) {
    var m = document.cookie.match(new RegExp('(?:^|; )' + n + '=([^;]*)'));
    return m ? decodeURIComponent(m[1]) : null;
  }
  function setCookie(n, v, expires) {
    var life = expires ? '; expires=' + expires.toUTCString() : '; max-age=1800';
    try { document.cookie = n + '=' + encodeURIComponent(v) + '; path=/' + life + '; SameSite=Lax'; } catch (e) {}
  }
  function delCookie(n) { try { document.cookie = n + '=; path=/; max-age=0; SameSite=Lax'; } catch (e) {} }

  function parse(s) { try { return JSON.parse(s); } catch (e) { return null; } }
  function now() { return Date.now(); }

  // ---- visitor: decided by the site's consent mode (contracts/metrics.md, "Consent mode") ----
  // persistent: localStorage pc_v; daily: cookie pc_vd until the next local midnight, nothing in localStorage;
  // ask_first: daily until postclick.consent(true), then persistent (pc_consent remembers it)
  var MODE = null, visitorId = null, persistentId = false;
  function midnight() { var d = new Date(); d.setHours(24, 0, 0, 0); return d; }
  function dailyId() {
    var day = new Date().toDateString(), c = parse(getCookie('pc_vd'));
    if (c && c.d === day && c.id) return c.id;
    var id = 'd-' + uuid();
    setCookie('pc_vd', JSON.stringify({ d: day, id: id }), midnight());
    return id;
  }
  function forgetPersistent() { ['pc_v', 'pc_first', 'pc_sess', 'pc_consent'].forEach(LS.del); }
  function resolveVisitor() {
    persistentId = MODE === 'persistent' || (MODE === 'ask_first' && LS.get('pc_consent') === '1');
    if (persistentId) {
      visitorId = LS.get('pc_v');
      if (!visitorId) { visitorId = uuid(); LS.set('pc_v', visitorId); }
      delCookie('pc_vd');
    } else {
      forgetPersistent();
      visitorId = dailyId();
    }
  }
  // session state: localStorage with a persistent id, else only the 30-minute cookie
  function getSess() { return parse(persistentId ? LS.get('pc_sess') : getCookie('pc_sid')); }

  // ---- attribution from URL ----
  function readUrlAttr() {
    var q = new URLSearchParams(location.search), a = {}, any = false;
    AD_KEYS.forEach(function (k) { var v = q.get(k); if (v) { a[k] = v.slice(0, 200); any = true; } });
    return any ? a : null;
  }

  // ---- session ----
  var sess = null, isNewSession = false;
  function loadSession() {
    var s = getSess();
    var t = now();
    if (s && s.id && t - s.last < SESSION_MS) { sess = s; sess.last = t; isNewSession = false; }
    else {
      var attr = readUrlAttr();
      var ck = !attr && parse(getCookie('pc_attr'));
      // in-app browsers may lose storage between pages; cookie keeps attribution + session id
      var ckSess = parse(getCookie('pc_sid'));
      if (ckSess && ckSess.id && t - ckSess.last < SESSION_MS) {
        sess = { id: ckSess.id, last: t, seq: ckSess.seq || 0, attr: ckSess.attr || {} };
        isNewSession = false;
      } else {
        sess = { id: 's-' + uuid(), last: t, seq: 0, attr: attr || ck || {} };
        isNewSession = true;
      }
    }
    if (persistentId && !LS.get('pc_first') && sess.attr && sess.attr.ad_id) LS.set('pc_first', JSON.stringify(sess.attr));
    saveSession();
  }
  function saveSession() {
    var j = JSON.stringify(sess);
    if (persistentId) LS.set('pc_sess', j);
    setCookie('pc_sid', j);
    if (sess.attr && Object.keys(sess.attr).length) setCookie('pc_attr', JSON.stringify(sess.attr));
  }
  var rotated = false;
  function touch() {
    var s = getSess();
    var t = now();
    if (s && s.id) {
      if (s.id === sess.id) {
        sess.seq = Math.max(sess.seq, s.seq || 0);
        sess.last = Math.max(sess.last || 0, s.last || 0);
      } else if (t - (s.last || 0) < SESSION_MS) {
        // another tab already rotated and keeps a fresh session: adopt it
        sess = { id: s.id, last: s.last, seq: s.seq || 0, attr: s.attr || {} };
        isNewSession = false;
      }
    }
    if (t - sess.last >= SESSION_MS) {
      // new session after inactivity
      var attr = readUrlAttr();
      sess = { id: 's-' + uuid(), last: t, seq: 0, attr: attr || {} };
      isNewSession = true; rotated = true;
    } else { sess.last = t; }
    saveSession();
  }
  function sharedLast() {
    var s = getSess();
    return Math.max(sess.last || 0, (s && s.id === sess.id && s.last) || 0);
  }

  // ---- helpers ----
  function cleanPath(p) {
    p = p || location.pathname;
    if (PREFIX && p.indexOf(PREFIX) === 0) p = p.slice(PREFIX.length);
    p = p.replace(/index\.html$/, '').replace(/\/+$/, '');
    return p || '/';
  }
  function pageSize() {
    var d = document.documentElement;
    return { w: Math.max(d.scrollWidth, d.clientWidth), h: Math.max(d.scrollHeight, d.clientHeight) };
  }
  function selectorOf(el) {
    var interactive = el.closest && el.closest('a,button,input,select,textarea,label,summary,[role="button"],[data-pc]');
    if (interactive) el = interactive;
    var s = el.tagName ? el.tagName.toLowerCase() : 'unknown';
    if (el.id) return s + '#' + el.id;
    var cls = (typeof el.className === 'string' ? el.className : '').trim().split(/\s+/).filter(Boolean).slice(0, 2);
    if (cls.length) s += '.' + cls.join('.');
    return s;
  }
  function textOf(el) {
    var tag = el.tagName;
    if (tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable) return '';
    if (el.closest && el.closest('[contenteditable]:not([contenteditable="false"])')) return '';
    if (tag === 'INPUT') {
      var ty = String(el.type || '').toLowerCase();
      if (ty !== 'submit' && ty !== 'button') return ''; // never typed values
      return String(el.value || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    }
    var interactive = el.closest && el.closest('a,button,label,summary,[role="button"]');
    var host = interactive || el;
    // a label/button wrapping a field must not leak the field's content
    if (host.querySelector && host.querySelector('textarea,select,[contenteditable]')) return '';
    return String(host.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  }
  var KEEP_Q = /^(utm_|ad_id$|adset_id$|campaign_id$|fbclid$)/;
  function cleanUrl(u) {
    try {
      if (!u) return '';
      var x = new URL(u, location.href);
      x.hash = '';
      if (x.origin !== location.origin) { x.search = ''; return x.toString(); }
      var keep = new URLSearchParams();
      x.searchParams.forEach(function (v, k) { if (KEEP_Q.test(k)) keep.append(k, v); });
      var q = keep.toString();
      x.search = q ? '?' + q : '';
      return x.toString();
    } catch (e) { return ''; }
  }
  function bytes(str) {
    try { return new Blob([str]).size; } catch (e) { return str.length * 3; }
  }
  function cleanProps(p) {
    var out = {}, n = 0;
    try {
      if (!p || typeof p !== 'object') return out;
      for (var k in p) {
        if (n >= 20) break;
        if (!Object.prototype.hasOwnProperty.call(p, k)) continue;
        var v = p[k];
        if (typeof v === 'string') v = v.slice(0, 200);
        else if (typeof v === 'number') { if (!isFinite(v)) continue; }
        else if (typeof v !== 'boolean') continue;
        out[String(k).slice(0, 64)] = v; n++;
      }
    } catch (e) {}
    return out;
  }

  // ---- event queue ----
  var queue = [], pending = [], started = false;
  function push(ev) {
    if (!started) { pending.push(ev); return; }
    touch();
    if (rotated) {
      rotated = false; pageViewId = uuid(); maxScroll = 0; lastScrollThreshold = 0;
      queue.push(pageView());
      // ev was made before touch() noticed the new session.
      ev.props = ev.props || {}; ev.props.page_view_id = pageViewId;
      if (ev.type === 'scroll') { maxScroll = ev.scroll_pct; lastScrollThreshold = ev.scroll_pct; }
      try { record.takeFullSnapshot(true); } catch (e) {}
    }
    queue.push(ev);
  }
  function mk(type, extra) {
    var e = { type: type, ts: new Date().toISOString(), path: cleanPath() };
    for (var k in extra) if (extra[k] !== undefined) e[k] = extra[k];
    e.props = e.props || {}; e.props.page_view_id = pageViewId;
    return e;
  }
  function emit(type, extra) { push(mk(type, extra)); }

  function flush(beacon) {
    if (!started) { if (!beacon) return; start('daily'); }
    if (!queue.length) return;
    var attribution = {}, first = persistentId ? parse(LS.get('pc_first')) : null;
    for (var ak in (sess.attr || {})) attribution[ak] = sess.attr[ak];
    if (first && first.ad_id) attribution.first_ad_id = String(first.ad_id).slice(0, 200);
    var body;
    try {
      body = JSON.stringify({
        site: SITE, visitor_id: visitorId, session_id: sess.id,
        context: ctxExtra({ url: cleanUrl(location.href), referrer: cleanUrl(document.referrer), screen_w: screen.width || window.innerWidth, ua: UA, test: TEST || undefined }),
        attribution: attribution,
        events: queue
      });
    } catch (e) { queue = []; return; }
    queue = [];
    send('/collect', body, beacon);
  }
  function send(path, body, beacon) {
    var url = BASE + path;
    if (beacon && navigator.sendBeacon && bytes(body) < 60000) {
      try { if (navigator.sendBeacon(url, new Blob([body], { type: 'text/plain;charset=UTF-8' }))) return; } catch (e) {}
    }
    try { fetch(url, { method: 'POST', body: body, headers: { 'Content-Type': 'text/plain;charset=UTF-8' }, keepalive: bytes(body) < 60000, mode: 'cors', credentials: 'omit' }).catch(function () {}); } catch (e) {}
  }

  // ---- Meta Pixel (contracts/metrics.md, "Meta Pixel and Conversions API") ----
  // Pixel state on every page view: present = fbq or the fbevents.js script; loaded = fbevents.js has run.
  function pixelState() {
    var f = window.fbq, present = typeof f === 'function', loaded = false;
    try { loaded = present && typeof f.callMethod === 'function'; } catch (e) {}
    if (!present) {
      try { present = !!document.querySelector('script[src*="connect.facebook.net"][src*="fbevents.js"]'); } catch (e) {}
    }
    return { present: present, loaded: loaded };
  }
  function pageView() {
    var ev = mk('page_view', { title: document.title }), st = pixelState();
    ev.props.pixel_present = st.present; ev.props.pixel_loaded = st.loaded;
    // re-read once the Pixel had time to load; the event is normally still waiting for the 3-second send
    setTimeout(function () { var s2 = pixelState(); ev.props.pixel_present = s2.present; ev.props.pixel_loaded = s2.loaded; }, 2500);
    return ev;
  }
  // Every Pixel track call becomes a pixel_event with its eventID; a call without one gets "pc-<uuid>", so the
  // browser event and the server (CAPI) event can be deduplicated by Meta.
  var PIXEL_CALLS = { track: 1, trackCustom: 1, trackSingle: 2, trackSingleCustom: 2 };
  function onPixelCall(args) {
    var method = args && args[0], at = PIXEL_CALLS[method];
    if (!at || typeof args[at] !== 'string') return;
    var opts = args[at + 2], id = opts && typeof opts === 'object' && opts.eventID;
    if (!id) {
      id = 'pc-' + uuid();
      var o2 = {};
      if (opts && typeof opts === 'object') for (var k in opts) o2[k] = opts[k];
      o2.eventID = id;
      if (args[at + 1] === undefined || args[at + 1] === null) args[at + 1] = {};
      args[at + 2] = o2;
      try { if (args.length < at + 3) args.length = at + 3; } catch (e) {}
    }
    emit('pixel_event', { props: { event_name: String(args[at]).slice(0, 60), event_id: String(id).slice(0, 100),
      custom: /Custom$/.test(method) } });
  }
  function wrapFbq(fn) {
    if (typeof fn !== 'function' || fn.__pcWrap || typeof Proxy === 'undefined') return fn;
    try {
      // calls made before this script ran and still waiting in the Pixel stub's queue
      if (typeof fn.callMethod !== 'function' && fn.queue && fn.queue.length) {
        for (var i = 0; i < fn.queue.length; i++) { try { onPixelCall(fn.queue[i]); } catch (e) {} }
      }
    } catch (e) {}
    return new Proxy(fn, {
      apply: function (t, self, args) { try { onPixelCall(args); } catch (e) {} return Reflect.apply(t, self, args); },
      get: function (t, k) { return k === '__pcWrap' ? true : t[k]; }
    });
  }
  try {
    var fbqHolder = wrapFbq(window.fbq);
    // the Pixel may load after this script: wrap whatever is assigned to window.fbq later
    Object.defineProperty(window, 'fbq', { configurable: true, enumerable: true,
      get: function () { return fbqHolder; }, set: function (v) { fbqHolder = wrapFbq(v); } });
  } catch (e) {}
  // Matching parameters for CAPI: _fbp / _fbc cookies (fbc from the session's fbclid when missing); none in
  // ask_first before consent. consent = a persistent id is in use.
  function ctxExtra(ctx) {
    ctx.consent = !!persistentId;
    if (MODE === 'ask_first' && !persistentId) return ctx;
    var fbp = getCookie('_fbp'), fbc = getCookie('_fbc');
    if (!fbc && sess && sess.attr && sess.attr.fbclid) {
      if (!sess.fbcTs) { sess.fbcTs = now(); saveSession(); }
      fbc = 'fb.1.' + sess.fbcTs + '.' + sess.attr.fbclid;
    }
    if (fbp) ctx.fbp = String(fbp).slice(0, 200);
    if (fbc) ctx.fbc = String(fbc).slice(0, 300);
    return ctx;
  }

  // ---- page_view ----
  push(pageView());

  // ---- frustration signals (metrics.md, "Frustration score"): network count, API errors, slow load ----
  var netCount = 0, mutations = 0, leaving = false, apiErrors = 0;
  function isOwn(url) {
    try {
      var u = new URL(url, location.href);
      return u.origin === BASE && /^\/(collect|record|t-config)\/?$/.test(u.pathname);
    } catch (e) { return false; }
  }
  function apiError(status, method, url) {
    if (apiErrors >= 20) return;          // at most 20 a page
    var path = '';
    try { path = new URL(url, location.href).pathname; } catch (e) {}
    apiErrors++;
    // status, method and the URL path only: never the query string or a body
    emit('api_error', { props: { status: status, method: String(method || 'GET').toUpperCase().slice(0, 10), path: path.slice(0, 300) } });
  }
  if (window.fetch) {
    var origFetch = window.fetch;
    window.fetch = function (input, init) {
      var url = '', method = 'GET';
      try {
        url = typeof input === 'string' ? input : (input && input.url) || String(input);
        method = (init && init.method) || (input && input.method) || 'GET';
      } catch (e) {}
      var p = origFetch.apply(this, arguments);
      if (isOwn(url)) return p;
      netCount++;
      return p.then(function (r) {
        try { if (r && r.status >= 400) apiError(r.status, method, url); } catch (e) {}
        return r;
      }, function (err) {
        try { if (!err || err.name !== 'AbortError') apiError(0, method, url); } catch (e) {}
        throw err;
      });
    };
  }
  if (window.XMLHttpRequest && XMLHttpRequest.prototype) {
    var xOpen = XMLHttpRequest.prototype.open, xSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (m, u) {
      try { this.__pc = { m: m, u: String(u) }; } catch (e) {}
      return xOpen.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = function () {
      var x = this, info = x.__pc;
      try {
        if (info && !isOwn(info.u)) {
          netCount++;
          x.addEventListener('abort', function () { x.__pcAbort = true; });
          x.addEventListener('loadend', function () {
            if (x.status >= 400) apiError(x.status, info.m, info.u);
            else if (x.status === 0 && !x.__pcAbort) apiError(0, info.m, info.u);
          });
        }
      } catch (e) {}
      return xSend.apply(this, arguments);
    };
  }
  try {
    new MutationObserver(function (list) { mutations += list.length; })
      .observe(document.documentElement, { childList: true, subtree: true, attributes: true, characterData: true });
  } catch (e) {}
  window.addEventListener('beforeunload', function () { leaving = true; });
  window.addEventListener('pagehide', function () { leaving = true; });
  function checkLoad() {
    try {
      var nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
      var ms = nav ? nav.loadEventEnd - nav.startTime
        : (performance.timing ? performance.timing.loadEventEnd - performance.timing.navigationStart : 0);
      if (ms >= 3000) emit('slow_load', { props: { load_ms: Math.round(ms) } });
    } catch (e) {}
  }
  if (document.readyState === 'complete') setTimeout(checkLoad, 0);
  else window.addEventListener('load', function () { setTimeout(checkLoad, 0); });
  // An element that looks clickable: links, buttons, role=button, submit inputs, summary, onclick, pointer cursor.
  function clickable(el) {
    var t = el.closest && el.closest('a[href],button,[role="button"],input[type="submit"],input[type="button"],summary,[onclick]');
    if (t) return t.tagName === 'A' && t.target === '_blank' ? null : t;   // a new tab changes nothing here
    try { if (getComputedStyle(el).cursor === 'pointer') return el; } catch (e) {}
    return null;
  }

  // ---- clicks + rage ----
  var recent = [], lastRage = 0;
  document.addEventListener('click', function (e) {
    var el = e.target;
    if (!el || !el.tagName) return;
    var sz = pageSize();
    var x = Math.round(e.pageX), y = Math.round(e.pageY), t = now();
    var sel = selectorOf(el);
    var link = el.closest && el.closest('a[href]');
    var href = link && /^https?:/.test(link.href) ? cleanUrl(link.href) : '';
    emit('click', { selector: sel, text: textOf(el), x: x, y: y, page_w: sz.w, page_h: sz.h, props: { href: href } });
    if (clickable(el)) {
      // dead click: no DOM change, no navigation and no network request within 1 s
      var m0 = mutations, n0 = netCount, h0 = location.href, dc = { selector: sel, text: textOf(el), x: x, y: y, page_w: sz.w, page_h: sz.h };
      setTimeout(function () {
        if (leaving || mutations !== m0 || netCount !== n0 || location.href !== h0) return;
        emit('dead_click', dc);
      }, 1000);
    }
    recent = recent.filter(function (c) { return t - c.t <= 1000; });
    recent.push({ t: t, x: x, y: y });
    var near = recent.filter(function (c) { return Math.abs(c.x - x) <= 30 && Math.abs(c.y - y) <= 30; });
    if (near.length >= 3 && t - lastRage > 1000) {
      lastRage = t;
      emit('rage_click', { selector: sel, text: textOf(el), x: x, y: y, page_w: sz.w, page_h: sz.h, props: { count: near.length, href: href } });
    }
  }, true);

  // ---- scroll ----
  function onScroll() {
    var d = document.documentElement, h = Math.max(d.scrollHeight, 1);
    var pct = Math.min(100, Math.round(((window.pageYOffset + window.innerHeight) / h) * 100));
    if (pct > maxScroll) maxScroll = pct;
    var threshold = Math.floor(maxScroll / 25) * 25;
    if (threshold > lastScrollThreshold) {
      // Highest newly crossed threshold; a large jump emits just one event.
      lastScrollThreshold = threshold;
      emit('scroll', { scroll_pct: threshold });
    }
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // ---- forms (never values) ----
  var forms = new WeakMap();
  function formId(f) { return f.id || f.getAttribute('name') || 'form'; }
  function fieldName(el) { return el.getAttribute('name') || el.id || el.type || 'field'; }
  document.addEventListener('focusin', function (e) {
    var el = e.target; if (!el || !el.form) return;
    var st = forms.get(el.form);
    if (!st) { st = { started: true, submitted: false, last: null }; forms.set(el.form, st); emit('form_start', { props: { form_id: formId(el.form), field: fieldName(el) } }); }
    st.last = fieldName(el);
  }, true);
  document.addEventListener('submit', function (e) {
    var f = e.target; if (!f || f.tagName !== 'FORM') return;
    var st = forms.get(f) || { last: null };
    st.submitted = true; forms.set(f, st);
    emit('form_submit', { props: { form_id: formId(f) } });
    flush(true);
  }, true);

  // ---- errors ----
  window.addEventListener('error', function (e) {
    emit('js_error', { props: { message: String(e.message || '').slice(0, 300), file: String(e.filename || '').slice(0, 300), line: e.lineno || 0 } });
  });
  window.addEventListener('unhandledrejection', function (e) {
    var r = e.reason; emit('js_error', { props: { message: String((r && r.message) || r || 'unhandledrejection').slice(0, 300), file: '', line: 0 } });
  });

  // ---- custom API ----
  window.postclick = {
    track: function (name, props) { emit(String(name), { props: cleanProps(props) }); },
    site: SITE,
    /** the id the site may show to the visitor (data requests); null until the mode is known */
    visitorId: function () { return visitorId; },
    /** ask_first: true keeps a persistent id from now on (starting from today's id); false forgets it */
    consent: function (yes) {
      if (yes) {
        LS.set('pc_consent', '1');
        if (MODE === 'ask_first' && !persistentId) { if (!LS.get('pc_v') && visitorId) LS.set('pc_v', visitorId); }
      } else { forgetPersistent(); }
      if (started) { resolveVisitor(); window.postclick.visitor_id = visitorId; saveSession(); }
      if (yes) startRecording(); else if (MODE === 'ask_first') stopRecording();
    },
    visitor_id: null
  };

  (window.__pcq || []).forEach(function (a) { window.postclick.track(a[0], a[1]); });
  window.__pcq = [];

  // ---- rrweb ----
  // Starts once the consent mode is known; in ask_first only after postclick.consent(true) (api.md "Ingestion").
  // Text of [data-pc-mask] and common personal-data elements is masked in every mode; .pc-block is not recorded.
  var MASK_TEXT = '[data-pc-mask], .pc-mask, [itemprop="email"], [itemprop="telephone"], [href^="mailto:"], ' +
    '[href^="tel:"], [autocomplete*="email"], [autocomplete*="tel"], [autocomplete*="cc-"], [autocomplete*="name"], ' +
    '[autocomplete*="address"]';
  var recBuf = [];
  var stopRec = null;
  // rrweb masks text, not attributes: mailto:/tel: hrefs keep only their scheme in the recording
  var CONTACT_HREF = /^\s*(mailto|tel):/i;
  function scrubAttrs(at) {
    if (at && typeof at.href === 'string' && CONTACT_HREF.test(at.href)) at.href = at.href.replace(/^\s*(mailto|tel):.*$/i, '$1:');
  }
  function scrubNode(n) {
    if (!n) return;
    scrubAttrs(n.attributes);
    if (n.childNodes) for (var i = 0; i < n.childNodes.length; i++) scrubNode(n.childNodes[i]);
  }
  function scrubEvent(ev) {
    if (!ev || !ev.data) return;
    if (ev.type === 2) scrubNode(ev.data.node);
    else if (ev.type === 3 && ev.data.source === 0) {
      (ev.data.adds || []).forEach(function (a) { scrubNode(a.node); });
      (ev.data.attributes || []).forEach(function (a) { scrubAttrs(a.attributes); });
    }
  }
  function startRecording() {
    if (stopRec || !started) return;
    if (MODE === 'ask_first' && LS.get('pc_consent') !== '1') return;
    try {
      stopRec = record({
        emit: function (ev) {
          // rrweb Meta events (type 4) carry the full href: apply the same query cleaning as /collect
          if (ev && ev.type === 4 && ev.data && ev.data.href) ev.data.href = cleanUrl(ev.data.href);
          try { scrubEvent(ev); } catch (e) {}
          recBuf.push(ev);
        },
        maskAllInputs: true,
        maskTextSelector: MASK_TEXT,
        blockClass: 'pc-block',
        sampling: { mousemove: 50, scroll: 150 }
      }) || null;
    } catch (e) { stopRec = null; }
  }
  function stopRecording() {
    if (stopRec) { try { stopRec(); } catch (e) {} }
    stopRec = null; recBuf = [];
  }
  function flushRecord(beacon) {
    if (!started) { if (!beacon) return; start('daily'); }
    if (!recBuf.length) return;
    var events = recBuf; recBuf = [];
    // split into <=~55KB pieces for beacons
    var parts = [], cur = [], size = 0;
    events.forEach(function (ev) {
      var js;
      try { js = JSON.stringify(ev); } catch (e) { return; } // drop unserializable event
      var l = bytes(js);
      if (beacon && cur.length && size + l > 55000) { parts.push(cur); cur = []; size = 0; }
      cur.push(ev); size += l;
    });
    if (cur.length) parts.push(cur);
    parts.forEach(function (p) {
      var seq = sess.seq++;
      saveSession();
      var rb;
      try { rb = JSON.stringify({ site: SITE, visitor_id: visitorId, session_id: sess.id, seq: seq, test: TEST || undefined, events: p }); } catch (e) { return; }
      send('/record', rb, beacon);
    });
  }

  // ---- start once the consent mode is known ----
  function start(mode) {
    if (started) return;
    MODE = mode === 'ask_first' || mode === 'persistent' ? mode : 'daily';
    resolveVisitor();
    window.postclick.visitor_id = visitorId;
    loadSession();
    started = true;
    var evs = pending; pending = [];
    evs.forEach(push);
    startRecording();
  }
  try {
    fetch(BASE + '/t-config?site=' + encodeURIComponent(SITE), { credentials: 'omit', mode: 'cors' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (c) { start(c && c.consent_mode); }, function () { start('daily'); });
  } catch (e) { start('daily'); }
  setTimeout(function () { start('daily'); }, 3000);

  // ---- timers + pagehide ----
  setInterval(function () { flush(false); }, 3000);
  setInterval(function () { flushRecord(false); }, 5000);
  var ended = false;
  function end() {
    if (ended) return; ended = true;
    if (!started) start('daily');
    // an idle tab whose session expired must not rotate into a ghost session
    if (now() - sharedLast() >= SESSION_MS) { flush(true); flushRecord(true); return; }
    onScroll();
    // abandoned forms (once per form)
    document.querySelectorAll('form').forEach(function (f) {
      var st = forms.get(f);
      if (st && st.started && !st.submitted && !st.reported) {
        st.reported = true;
        emit('form_abandon', { props: { form_id: formId(f), field: st.last } });
      }
    });
    flush(true); flushRecord(true);
  }
  window.addEventListener('pagehide', end);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') end();
    else ended = false;
  });
})();
