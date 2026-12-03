/* GA4 (G-J7Z5L5TYRH) shared bootstrap + the site's one attribution store.
   Loaded synchronously right after the async gtag loader on every page, so the
   config queues before first paint and page_view fires from gtag('config')
   alone — no manual page_view anywhere. Consent Mode defaults to granted
   (US-only audience, no banner, same policy as the Meta pixel beside it).
   Exposes:
     mrwGa(name, params)       — gtag('event') in try/catch, mirroring mrwFb
     mrwGaClientId(cb)         — cached GA4 client_id (async until the library
                                 answers once, then instant; also mirrored to
                                 window.mrwGaCid for synchronous readers)
     mrwAttr() / mrwAttrUtms() — campaign params: current URL first, else the
                                 stored last/first touch
     mrwAttribution()          — the attribution object the magic-link request
                                 sends (touch params + fbp/fbc/ga_client_id)
   The store lives in a first-party cookie `mrw_attr` (Domain=.myroomwatch.com
   in production, 90 days) with a localStorage mirror: { first, last, fbc,
   fbc_clid }. First touch is write-once while fresh; last touch updates when
   a visit carries campaign params or lands from an external referrer. */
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
      window.mrwGaCid = cid;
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
  var UTM = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
  var KEYS = UTM.concat(["fbclid", "gclid", "ttclid"]);
  var NINETY_DAYS = 90 * 86400000;

  function readCookie(name) {
    try {
      var m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
      return m ? decodeURIComponent(m[1]) : "";
    } catch (e) { return ""; }
  }
  function readStore() {
    var raw = readCookie("mrw_attr");
    if (raw) { try { return JSON.parse(raw); } catch (e) {} }
    try { return JSON.parse(localStorage.getItem("mrw_attr") || "null"); } catch (e) {}
    return null;
  }
  function writeStore(st) {
    var json = JSON.stringify(st);
    try { localStorage.setItem("mrw_attr", json); } catch (e) {}
    try {
      var c = "mrw_attr=" + encodeURIComponent(json) + ";path=/;max-age=" + (90 * 86400) + ";SameSite=Lax";
      if (location.protocol === "https:") c += ";Secure";
      if (/(^|\.)myroomwatch\.com$/.test(location.hostname)) c += ";domain=.myroomwatch.com";
      document.cookie = c;
    } catch (e) {}
  }

  var current = {};
  try {
    var q = new URLSearchParams(location.search);
    for (var i = 0; i < KEYS.length; i++) {
      var v = q.get(KEYS[i]);
      if (v) current[KEYS[i]] = v;
    }
  } catch (e) {}
  var hasCampaign = UTM.concat(["fbclid", "gclid"]).some(function (k) { return current[k]; });
  var externalRef = !!(document.referrer && document.referrer.indexOf(location.origin) !== 0);

  var st = readStore();
  // Migrate the earlier single-touch shape ({at, params, landing_path}).
  if (st && st.at && st.params && !st.first) {
    var legacy = {};
    for (var k in st.params) legacy[k] = st.params[k];
    legacy.captured_at = new Date(st.at).toISOString();
    legacy.landing_url = location.origin + (st.landing_path || "/");
    st = { first: legacy, last: legacy };
  }
  if (!st || typeof st !== "object") st = {};

  function touchNow() {
    var t = {};
    for (var i = 0; i < KEYS.length; i++) { if (current[KEYS[i]]) t[KEYS[i]] = current[KEYS[i]]; }
    if (externalRef) t.referrer = String(document.referrer).slice(0, 2048);
    t.landing_url = location.href.split("#")[0].slice(0, 2048);
    t.captured_at = new Date().toISOString();
    return t;
  }
  function fresh(touch) {
    return !!(touch && touch.captured_at && (Date.now() - Date.parse(touch.captured_at)) < NINETY_DAYS);
  }

  if (hasCampaign || (externalRef && !fresh(st.last))) {
    var t = touchNow();
    if (!fresh(st.first)) st.first = t; // write-once while valid
    st.last = t;
    writeStore(st);
  }
  // _fbc: prefer Meta's own cookie; else build fb.1.<ms>.<fbclid> the first
  // time this fbclid is seen, and never rebuild with a later timestamp.
  if (current.fbclid && !readCookie("_fbc") && st.fbc_clid !== current.fbclid) {
    st.fbc = "fb.1." + Date.now() + "." + current.fbclid;
    st.fbc_clid = current.fbclid;
    writeStore(st);
  }

  function storedTouch() {
    if (hasCampaign) return touchNow();
    if (fresh(st.last)) return st.last;
    if (fresh(st.first)) return st.first;
    return {};
  }

  window.mrwAttr = function () { return storedTouch(); };
  window.mrwAttrUtms = function () {
    var a = storedTouch(), out = {};
    for (var i = 0; i < UTM.length; i++) out[UTM[i]] = a[UTM[i]] || "";
    return out;
  };
  window.mrwAttribution = function () {
    var t = storedTouch(), out = {};
    var send = UTM.concat(["fbclid", "gclid", "referrer", "landing_url", "captured_at"]);
    for (var i = 0; i < send.length; i++) { if (t[send[i]]) out[send[i]] = t[send[i]]; }
    var fbp = readCookie("_fbp");
    if (fbp) out.fbp = fbp;
    var fbc = readCookie("_fbc") || st.fbc || "";
    if (fbc) out.fbc = fbc;
    if (window.mrwGaCid) out.ga_client_id = window.mrwGaCid;
    return out;
  };
})();
