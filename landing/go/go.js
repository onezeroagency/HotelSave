/* /go pages v3: (1) forward the incoming query string onto every CTA so ad UTMs and
   utm_term={{ad.id}} win (page defaults only apply to direct visits; #start is kept);
   (2) sticky bar: shown only once 60% of the page has been scrolled, and hidden
   while any in-page Start saving button is visible above it, so it never covers
   a CTA already on screen. */
(function () {
  var qs = location.search;
  if (qs && qs.length > 1) {
    document.querySelectorAll("a[data-cta]").forEach(function (a) {
      var href = a.getAttribute("href") || "";
      var hash = "";
      var hi = href.indexOf("#");
      if (hi > -1) { hash = href.slice(hi); href = href.slice(0, hi); }
      var qi = href.indexOf("?");
      if (qi > -1) href = href.slice(0, qi);
      a.setAttribute("href", href + qs + hash);
    });
  }
  var bar = document.querySelector(".go-sticky");
  if (!bar) return;
  var ticking = false;
  function inPageCtaVisible() {
    var vh = window.innerHeight;
    var reserve = bar.offsetHeight || 72;
    var nodes = document.querySelectorAll("a[data-cta]");
    for (var i = 0; i < nodes.length; i++) {
      if (bar.contains(nodes[i])) continue;
      var r = nodes[i].getBoundingClientRect();
      var top = Math.max(r.top, 0);
      var bottom = Math.min(r.bottom, vh - reserve + 8);
      if (bottom - top >= 36) return true;
    }
    return false;
  }
  function update() {
    var max = document.documentElement.scrollHeight - window.innerHeight;
    var past = max > 0 && window.scrollY > 0.6 * max;
    var show = past && !inPageCtaVisible();
    bar.classList.toggle("show", show);
    bar.setAttribute("aria-hidden", show ? "false" : "true");
  }
  function onScroll() {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(function () {
      ticking = false;
      update();
    });
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", update);
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", update);
    window.visualViewport.addEventListener("scroll", onScroll, { passive: true });
  }
  update();
})();
