(function () {
  "use strict";
  const token = location.hash.slice(1);
  if (location.pathname === "/engine" || location.pathname === "/settings") {
    document.documentElement.dataset.mode = location.pathname.slice(1);
  }
  if (/^[a-f0-9]{64}$/.test(token)) {
    sessionStorage.setItem("lilith.panel.session", token);
    history.replaceState(null, "", location.pathname);
  }
  const session = sessionStorage.getItem("lilith.panel.session");
  if (/^[a-f0-9]{64}$/.test(session || "")) {
    window.__vnRevivalLocalBridge = { baseURL: location.origin, token: session };
  }
})();
