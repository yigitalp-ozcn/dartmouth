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

  function safeStore(get) {
    var mem = {};
    return {
      get: function (k) { try { var v = get().getItem(k); return v === null ? (mem[k] || null) : v; } catch (e) { return mem[k] || null; } },
      set: function (k, v) { mem[k] = v; try { get().setItem(k, v); } catch (e) {} }
    };
  }
  function getCookie(n) {
    var m = document.cookie.match(new RegExp('(?:^|; )' + n + '=([^;]*)'));
    return m ? decodeURIComponent(m[1]) : null;
  }
  function setCookie(n, v) {
    try { document.cookie = n + '=' + encodeURIComponent(v) + '; path=/; max-age=1800; SameSite=Lax'; } catch (e) {}
  }
  function parse(s) { try { return JSON.parse(s); } catch (e) { return null; } }
  function now() { return Date.now(); }

  // ---- visitor ----
  var visitorId = LS.get('pc_v');
  if (!visitorId) { visitorId = uuid(); LS.set('pc_v', visitorId); }

  // ---- attribution from URL ----
  function readUrlAttr() {
    var q = new URLSearchParams(location.search), a = {}, any = false;
    AD_KEYS.forEach(function (k) { var v = q.get(k); if (v) { a[k] = v.slice(0, 200); any = true; } });
    return any ? a : null;
  }

  // ---- session ----
  var sess = null, isNewSession = false;
  function loadSession() {
    var s = parse(LS.get('pc_sess'));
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
    if (!LS.get('pc_first') && sess.attr && sess.attr.ad_id) LS.set('pc_first', JSON.stringify(sess.attr));
    saveSession();
  }
  function saveSession() {
    var j = JSON.stringify(sess);
    LS.set('pc_sess', j);
    setCookie('pc_sid', j);
    if (sess.attr && Object.keys(sess.attr).length) setCookie('pc_attr', JSON.stringify(sess.attr));
  }
  var rotated = false;
  function touch() {
    var s = parse(LS.get('pc_sess'));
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
  loadSession();
  function sharedLast() {
    var s = parse(LS.get('pc_sess'));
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
  var queue = [];
  function push(ev) {
    touch();
    if (rotated) { rotated = false; queue.push(mk('page_view', { title: document.title })); try { record.takeFullSnapshot(true); } catch (e) {} }
    queue.push(ev);
  }
  function mk(type, extra) {
    var e = { type: type, ts: new Date().toISOString(), path: cleanPath() };
    for (var k in extra) if (extra[k] !== undefined) e[k] = extra[k];
    return e;
  }
  function emit(type, extra) { push(mk(type, extra)); }

  function flush(beacon) {
    if (!queue.length) return;
    var attribution = {}, first = parse(LS.get('pc_first'));
    for (var ak in (sess.attr || {})) attribution[ak] = sess.attr[ak];
    if (first && first.ad_id) attribution.first_ad_id = String(first.ad_id).slice(0, 200);
    var body;
    try {
      body = JSON.stringify({
        site: SITE, visitor_id: visitorId, session_id: sess.id,
        context: { url: cleanUrl(location.href), referrer: cleanUrl(document.referrer), screen_w: screen.width || window.innerWidth, ua: UA, test: TEST || undefined },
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

  // ---- page_view ----
  emit('page_view', { title: document.title });

  // ---- clicks + rage ----
  var recent = [], lastRage = 0;
  document.addEventListener('click', function (e) {
    var el = e.target;
    if (!el || !el.tagName) return;
    var sz = pageSize();
    var x = Math.round(e.pageX), y = Math.round(e.pageY), t = now();
    var sel = selectorOf(el);
    emit('click', { selector: sel, text: textOf(el), x: x, y: y, page_w: sz.w, page_h: sz.h });
    recent = recent.filter(function (c) { return t - c.t <= 1000; });
    recent.push({ t: t, x: x, y: y });
    var near = recent.filter(function (c) { return Math.abs(c.x - x) <= 30 && Math.abs(c.y - y) <= 30; });
    if (near.length >= 3 && t - lastRage > 1000) {
      lastRage = t;
      emit('rage_click', { selector: sel, text: textOf(el), x: x, y: y, page_w: sz.w, page_h: sz.h, props: { count: near.length } });
    }
  }, true);

  // ---- scroll ----
  var maxScroll = 0;
  function onScroll() {
    var d = document.documentElement, h = Math.max(d.scrollHeight, 1);
    var pct = Math.min(100, Math.round(((window.pageYOffset + window.innerHeight) / h) * 100));
    if (pct > maxScroll) maxScroll = pct;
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
    site: SITE, visitor_id: visitorId
  };

  (window.__pcq || []).forEach(function (a) { window.postclick.track(a[0], a[1]); });
  window.__pcq = [];

  // ---- rrweb ----
  var recBuf = [];
  var recSending = false;
  try {
    record({
      emit: function (ev) {
        // rrweb Meta events (type 4) carry the full href: apply the same query cleaning as /collect
        if (ev && ev.type === 4 && ev.data && ev.data.href) ev.data.href = cleanUrl(ev.data.href);
        recBuf.push(ev);
      },
      maskAllInputs: true,
      sampling: { mousemove: 50, scroll: 150 }
    });
  } catch (e) {}
  function flushRecord(beacon) {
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

  // ---- timers + pagehide ----
  setInterval(function () { flush(false); }, 3000);
  setInterval(function () { flushRecord(false); }, 5000);
  var ended = false;
  function end() {
    if (ended) return; ended = true;
    // an idle tab whose session expired must not rotate into a ghost session
    if (now() - sharedLast() >= SESSION_MS) { flush(true); flushRecord(true); return; }
    emit('scroll', { scroll_pct: maxScroll });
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
