/* Loads the Postclick tracker from the API origin. ?site=xyz overrides the site id (testing). */
(function () {
  var q = new URLSearchParams(location.search), site = q.get('site');
  try { if (site) sessionStorage.setItem('pc_site', site); else site = sessionStorage.getItem('pc_site'); } catch (e) {}
  var s = document.createElement('script');
  s.async = true;
  s.src = '/t.js';
  s.setAttribute('data-site', site || 'demo');
  s.setAttribute('data-path-prefix', '/store');
  document.head.appendChild(s);
})();
