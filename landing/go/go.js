/* /go pages: forward the incoming query string onto every CTA so Meta's
   utm_term={{ad.id}} and ad UTMs win; each page's default UTMs stay only for
   direct visits with no query string. Also reveals the sticky bar on scroll. */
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
  if (bar) {
    var reveal = function () {
      if (window.scrollY > 420) {
        bar.classList.add("show");
        window.removeEventListener("scroll", reveal);
      }
    };
    window.addEventListener("scroll", reveal, { passive: true });
    reveal();
  }
})();
