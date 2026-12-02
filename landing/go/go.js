/* /go pages v2: (1) forward the incoming query string onto every CTA so ad UTMs and
   utm_term={{ad.id}} win (page defaults only apply to direct visits; #start is kept);
   (2) sticky bar: shown once the hero CTA (or, without one, the first 420px) has
   scrolled away; hidden while any in-page Start saving button is visible above the
   bar, so it never covers a CTA already on screen. */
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
  var hero = document.querySelector("[data-hero-cta]");
  var ticking = false;
  function inPageCtaVisible() {
    var vh = window.innerHeight;
    var reserve = bar.offsetHeight || 96;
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
    var past = hero ? hero.getBoundingClientRect().bottom < 0 : window.scrollY > 420;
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
  document.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", update);
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", update);
    window.visualViewport.addEventListener("scroll", onScroll, { passive: true });
  }
  update();
})();
