/* Loads the Postclick tracker from the API origin. ?site=xyz overrides the site id (testing, recording rig). The API accepts
   the store host only for sites that list it (contracts/api.md, "Site boundary"), so an override can no longer write into a
   customer site that does not. */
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
