/* Loads the Postclick tracker from the API origin. Writes to the demo site; ?site=xyz on a page targets another
   site for that page only (the recording rig). The API accepts this host only for sites that list it
   (contracts/api.md, "Site boundary"), so a stray ?site= can no longer write into a customer's site. */
(function () {
  var site = new URLSearchParams(location.search).get('site');
  try { sessionStorage.removeItem('pc_site'); } catch (e) {}
  var s = document.createElement('script');
  s.async = true;
  s.src = '/t.js';
  s.setAttribute('data-site', site || 'demo');
  s.setAttribute('data-path-prefix', '/store');
  document.head.appendChild(s);
})();
