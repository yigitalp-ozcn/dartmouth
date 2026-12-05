/* Lina Studio demo store: shared chrome, cart (localStorage) and per-page behaviour. */
(function () {
  var PRODUCTS = {
    kaban: { id: 'kaban', name: 'Kış Kabanı', price: 2890, art: 'kaban', url: '/store/products/kaban/' },
    triko: { id: 'triko', name: 'Triko Kazak', price: 1590, art: 'triko', url: '/store/products/triko/' }
  };
  var ART = {
    kaban: '<svg viewBox="0 0 200 260"><path d="M70 20 L100 34 L130 20 L176 52 L190 130 L160 136 L156 250 L44 250 L40 136 L10 130 L24 52 Z" fill="#3b2a20"/><path d="M100 34 L100 250" stroke="#8a6a50" stroke-width="3"/><circle cx="92" cy="90" r="4" fill="#d9c3a5"/><circle cx="92" cy="140" r="4" fill="#d9c3a5"/><circle cx="92" cy="190" r="4" fill="#d9c3a5"/></svg>',
    triko: '<svg viewBox="0 0 200 260"><path d="M72 22 Q100 48 128 22 L180 60 L190 140 L158 144 L154 240 L46 240 L42 144 L10 140 L20 60 Z" fill="#f4e4df"/><path d="M46 200 H154 M46 215 H154 M42 150 H158" stroke="#d9b7ae" stroke-width="3"/></svg>'
  };
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var money = function (n) { return n.toLocaleString('tr-TR', { style: 'currency', currency: 'TRY', minimumFractionDigits: 0, maximumFractionDigits: 2 }); };
  var track = function (n, p) { if (window.postclick) window.postclick.track(n, p); else (window.__pcq = window.__pcq || []).push([n, p]); };

  function getCart() {
    try {
      var saved = JSON.parse(localStorage.getItem('ls_cart') || '[]');
      if (!Array.isArray(saved)) return [];
      // Legacy USD carts store prices: always resolve current catalogue values.
      return saved.filter(function (i) { return i && PRODUCTS[i.id]; }).map(function (i) {
        var p = PRODUCTS[i.id];
        return { id: p.id, name: p.name, price: p.price, art: p.art, size: i.size,
          qty: Math.max(1, Math.min(99, Math.floor(Number(i.qty) || 1))) };
      });
    } catch (e) { return []; }
  }
  function setCart(c) { localStorage.setItem('ls_cart', JSON.stringify(c)); }
  function cartTotal(c) { return c.reduce(function (s, i) { return s + i.price * i.qty; }, 0); }

  // ---- chrome ----
  var hdr = $('#site-header');
  if (hdr) {
    var n = getCart().reduce(function (s, i) { return s + i.qty; }, 0);
    hdr.outerHTML = '<div class="promo">Kış koleksiyonunda ücretsiz kargo — 2 günde kapında</div>' +
      '<header class="hdr"><a class="logo" href="/store/">Lina Studio</a><nav class="nav">' +
      '<a href="/store/products/kaban/">Kaban</a><a href="/store/products/triko/">Triko</a>' +
      '<a href="/store/blog/kis-kombinleri/">Blog</a>' +
      '<a class="cart-link" id="cart-link" href="/store/cart/">Sepet (<span id="cart-count">' + n + '</span>)</a></nav></header>';
  }
  var ftr = $('#site-footer');
  if (ftr) ftr.outerHTML = '<footer class="footer">© 2026 Lina Studio · İstanbul · Ücretsiz iade 30 gün</footer>';
  $$('[data-art]').forEach(function (el) { el.innerHTML = ART[el.getAttribute('data-art')] || ''; });

  function refreshCount() {
    var c = $('#cart-count');
    if (c) c.textContent = getCart().reduce(function (s, i) { return s + i.qty; }, 0);
  }
  function toast(html) {
    var t = $('#toast');
    if (!t) { t = document.createElement('div'); t.id = 'toast'; t.className = 'toast'; document.body.appendChild(t); }
    t.innerHTML = html; t.style.display = 'block';
    setTimeout(function () { t.style.display = 'none'; }, 3500);
  }

  var page = document.body.getAttribute('data-page');

  // ---- newsletter (home, blog) ----
  var nl = $('#newsletter');
  if (nl) nl.addEventListener('submit', function (e) {
    e.preventDefault();
    nl.innerHTML = '<strong>Teşekkürler!</strong> İlk siparişinde %10 indirim kodu e-postanda.';
  });

  // ---- product pages ----
  if (page === 'product') {
    var pid = document.body.getAttribute('data-product'), p = PRODUCTS[pid], size = null;
    track('view_item', { item_id: pid, name: p.name, value: p.price, currency: 'TRY' });
    $$('.size').forEach(function (b) {
      b.addEventListener('click', function () {
        size = b.getAttribute('data-size');
        $$('.size').forEach(function (x) { x.classList.toggle('sel', x === b); });
        $('#size-error').textContent = '';
      });
    });
    $('#add-to-cart').addEventListener('click', function () {
      if (!size) { $('#size-error').textContent = 'Lütfen bir beden seçin.'; return; }
      var cart = getCart(), line = cart.filter(function (i) { return i.id === pid && i.size === size; })[0];
      if (line) line.qty++; else cart.push({ id: pid, name: p.name, price: p.price, size: size, qty: 1, art: p.art });
      setCart(cart); refreshCount();
      track('add_to_cart', { item_id: pid, name: p.name, size: size, value: p.price, currency: 'TRY' });
      toast('Sepete eklendi <a href="/store/cart/">Sepete git</a>');
    });
    var modal = $('#size-modal');
    if (modal) {
      var open = function () { modal.classList.add('open'); track('size_chart_open', { item_id: pid }); };
      var close = function () { modal.classList.remove('open'); };
      $('#size-chart-link').addEventListener('click', open);
      $('#size-close').addEventListener('click', close);
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
      // backdrop click closes the chart, except on small phones (part of the intentional bug)
      modal.addEventListener('click', function (e) {
        if (e.target === modal && !window.matchMedia('(max-width:480px)').matches) close();
      });
    }
  }

  // ---- cart ----
  if (page === 'cart') {
    var box = $('#cart-box');
    var render = function () {
      var cart = getCart();
      if (!cart.length) { box.innerHTML = '<div class="center"><h2>Sepetin boş</h2><p><a class="btn" href="/store/">Alışverişe başla</a></p></div>'; return; }
      box.innerHTML = '<div class="lines">' + cart.map(function (i, idx) {
        return '<div class="line"><div class="thumb pimg ' + i.art + '" style="aspect-ratio:auto;height:80px"></div><div class="grow"><strong>' + i.name +
          '</strong><div style="color:var(--muted);font-size:14px">Beden ' + i.size + ' · ' + i.qty + ' adet</div></div><div class="price">' + money(i.price * i.qty) +
          '</div><button class="link-btn remove" data-i="' + idx + '">Kaldır</button></div>';
      }).join('') + '</div><div class="total"><span>Toplam</span><span id="cart-total">' + money(cartTotal(cart)) +
        '</span></div><a class="btn" id="checkout-btn" href="/store/checkout/" style="width:100%">Ödemeye geç</a>';
      $$('.remove', box).forEach(function (b) {
        b.addEventListener('click', function () { var c = getCart(); c.splice(+b.getAttribute('data-i'), 1); setCart(c); refreshCount(); render(); });
      });
    };
    render();
  }

  // ---- checkout ----
  if (page === 'checkout') {
    var cart2 = getCart(), total = cartTotal(cart2);
    $('#order-total').textContent = money(total);
    track('begin_checkout', { value: total, currency: 'TRY', items: cart2.length });
    var paid = false;
    $('#card').addEventListener('focus', function () {
      if (!paid) { paid = true; track('add_payment_info', { value: total, currency: 'TRY' }); }
    });
    $('#checkout-form').addEventListener('submit', function (e) {
      e.preventDefault();
      // Rare, intentional bug: desktop Safari only
      var ua = navigator.userAgent;
      if (/Safari/.test(ua) && !/Chrome|Chromium|Android|Mobile/.test(ua)) {
        var token = window.__applePayToken;
        throw new TypeError("Cannot read properties of undefined (reading 'paymentToken'): " + token.paymentToken);
      }
      localStorage.setItem('ls_order_v2', JSON.stringify({ value: total, currency: 'TRY', ts: Date.now() }));
      setCart([]);
      location.href = '/store/thanks/';
    });
  }

  // ---- thanks ----
  if (page === 'thanks') {
    var o; try { o = JSON.parse(localStorage.getItem('ls_order_v2') || 'null'); } catch (e) {}
    if (o && o.currency === 'TRY') { track('purchase', { value: o.value, currency: 'TRY' }); localStorage.removeItem('ls_order_v2'); }
    $('#order-no').textContent = 'LS-' + Math.floor(100000 + Math.random() * 900000);
  }
})();
