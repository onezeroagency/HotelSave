/* Shared email-field validation UX for the signup/sign-in forms (home,
   /pricing, /dashboard). One behavior everywhere: an invalid submit shows the
   error and marks the field (aria-invalid + aria-describedby onto the
   existing live-region status element); typing a valid address clears the
   message and the marking immediately; a successful submit clears too.
   Loaded as a plain script BEFORE each page's inline form script. */
window.mrwWireEmailField = function (input, statusEl) {
  var showing = false;

  function setInvalid(on) {
    if (on) {
      input.setAttribute("aria-invalid", "true");
      var ids = (input.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
      if (statusEl.id && ids.indexOf(statusEl.id) === -1) ids.push(statusEl.id);
      if (ids.length) input.setAttribute("aria-describedby", ids.join(" "));
    } else {
      input.removeAttribute("aria-invalid");
      var kept = (input.getAttribute("aria-describedby") || "").split(/\s+/).filter(function (x) {
        return x && x !== statusEl.id;
      });
      if (kept.length) input.setAttribute("aria-describedby", kept.join(" "));
      else input.removeAttribute("aria-describedby");
    }
  }

  function valid() {
    var v = (input.value || "").trim();
    return !!v && !input.validity.typeMismatch;
  }

  var api = {
    valid: valid,
    error: function (msg) {
      showing = true;
      statusEl.textContent = msg;
      statusEl.hidden = false;
      statusEl.classList.remove("ok");
      setInvalid(true);
    },
    clear: function () {
      setInvalid(false);
      if (!showing) return;
      showing = false;
      statusEl.hidden = true;
      statusEl.textContent = "";
    }
  };

  input.addEventListener("input", function () {
    if (showing && valid()) api.clear();
  });
  return api;
};
