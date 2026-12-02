/* GA4 (G-J7Z5L5TYRH) shared bootstrap. Loaded synchronously right after the
   async gtag loader on every page, so the config queues before first paint and
   page_view fires from gtag('config') alone — no manual page_view anywhere.
   Consent Mode defaults to granted (US-only audience, no banner, same policy
   as the Meta pixel beside it). Exposes:
     mrwGa(name, params)      — gtag('event') in try/catch, mirroring mrwFb
     mrwGaClientId(cb)        — cached GA4 client_id (async until the library
                                answers once, then instant)
     mrwAttr() / mrwAttrUtms()— campaign params: current URL first, else the
                                stored first-touch (90 days)                 */
window.dataLayer = window.dataLayer || [];
window.gtag = window.gtag || function () { dataLayer.push(arguments); };
gtag("consent", "default", {
  ad_storage: "granted",
  ad_user_data: "granted",
  ad_personalization: "granted",
  analytics_storage: "granted"
});
gtag("js", new Date());
gtag("config", "G-J7Z5L5TYRH", { cookie_flags: "SameSite=Lax;Secure" });

window.mrwGa = function (name, params) {
  try { gtag("event", name, params || {}); } catch (e) {}
};

(function () {
  var cid = null, waiters = [];
  try {
    gtag("get", "G-J7Z5L5TYRH", "client_id", function (id) {
      cid = id || null;
      var w = waiters; waiters = [];
      for (var i = 0; i < w.length; i++) { try { w[i](cid); } catch (e) {} }
    });
  } catch (e) {}
  window.mrwGaClientId = function (cb) {
    if (cid) { try { cb(cid); } catch (e) {} return; }
    waiters.push(cb);
  };
})();

(function () {
  var KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "fbclid", "gclid", "ttclid"];
  var NINETY_DAYS = 90 * 86400000;
  var current = {};
  try {
    var q = new URLSearchParams(location.search);
    for (var i = 0; i < KEYS.length; i++) {
      var v = q.get(KEYS[i]);
      if (v) current[KEYS[i]] = v;
    }
  } catch (e) {}
  // First-touch wins for 90 days; the current URL's params still win for this
  // page's own events via mrwAttr().
  try {
    if (current.utm_source || current.fbclid || current.gclid) {
      var stored = JSON.parse(localStorage.getItem("mrw_attr") || "null");
      var fresh = stored && stored.at && (Date.now() - stored.at) < NINETY_DAYS;
      if (!fresh) {
        localStorage.setItem("mrw_attr", JSON.stringify({
          at: Date.now(), params: current, landing_path: location.pathname
        }));
      }
    }
  } catch (e) {}
  window.mrwAttr = function () {
    if (current.utm_source || current.fbclid || current.gclid) return current;
    try {
      var s = JSON.parse(localStorage.getItem("mrw_attr") || "null");
      if (s && s.at && (Date.now() - s.at) < NINETY_DAYS) return s.params || {};
    } catch (e) {}
    return {};
  };
  window.mrwAttrUtms = function () {
    var a = window.mrwAttr(), out = {};
    var u = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
    for (var i = 0; i < u.length; i++) out[u[i]] = a[u[i]] || "";
    return out;
  };
})();
