(function () {
  "use strict";
  const bridge = window.__vnRevivalLocalBridge;
  const status = document.getElementById("bridge-status");
  const mirror = document.getElementById("mirror");
  const host = document.getElementById("vnrevival-translator-liliths-throne");
  if (host) {
    document.getElementById("panel-slot").appendChild(host);
    host.shadowRoot.querySelector(".panel").style.maxWidth = "100%";
    host.shadowRoot.querySelector(".bar").style.cursor = "default";
  }
  const rows = new Map();
  const runtime = window.__vnRevivalTranslator;
  const languageSelect = host?.shadowRoot.querySelector(".language");
  const auto = host?.shadowRoot.querySelector(".auto");
  const retry = host?.shadowRoot.querySelector(".retry");
  let acknowledged = 0;
  let stopped = false;
  let pending = false;
  if (!bridge) {
    status.textContent = "Open this panel from the translator launcher.";
    return;
  }

  async function request(path, init = {}) {
    const response = await fetch(path, {
      ...init,
      cache: "no-store",
      headers: { "X-VNRevival-Token": bridge.token, "Content-Type": "application/json" }
    });
    if (response.status === 401) stopped = true;
    if (!response.ok) throw new Error("Local bridge disconnected");
    return response.json();
  }

  function render(views) {
    const seen = new Set();
    let cursor = mirror.firstChild;
    for (const view of views) {
      for (const group of view.groups) {
        seen.add(group.id);
        const signature = JSON.stringify([group.kind, group.parts]);
        let row = rows.get(group.id);
        if (!row || row.signature !== signature) {
          const element = document.createElement("div");
          element.dataset.lilithRow = "";
          element.dataset.kind = group.kind;
          const nodes = group.parts.map(([id, source, kind]) => {
            const shortcut = kind === "shortcut";
            const wrapper = document.createElement(shortcut ? "kbd" : "span");
            if (shortcut) wrapper.dataset.translationPrivate = "";
            const node = document.createTextNode(source);
            wrapper.appendChild(node);
            element.appendChild(wrapper);
            return { id, source, node, shortcut };
          });
          if (row) {
            if (cursor === row.element) cursor = row.element.nextSibling;
            row.element.remove();
          }
          row = { element, nodes, signature };
          rows.set(group.id, row);
        }
        if (row.element !== cursor) mirror.insertBefore(row.element, cursor);
        cursor = row.element.nextSibling;
      }
    }
    for (const [key, row] of rows) {
      if (!seen.has(key)) {
        row.element.remove();
        rows.delete(key);
      }
    }
  }

  function desired() {
    const result = {};
    for (const { nodes } of rows.values()) {
      for (const { id, source, node, shortcut } of nodes) {
        if (!shortcut && node.nodeValue !== source) result[id] = node.nodeValue;
      }
    }
    return result;
  }

  function applyActions(actions) {
    for (const { sequence, name } of actions) {
      if (sequence <= acknowledged) continue;
      switch (name) {
        case "original": runtime.showOriginal(); break;
        case "translated": runtime.showTranslations(); break;
        case "translate-now":
          if (runtime.settings().mode === "source") runtime.showTranslations();
          void runtime.translateScreen();
          break;
        case "retry": retry?.click(); break;
        case "auto-on":
        case "auto-off":
          if (auto) {
            auto.checked = name === "auto-on";
            auto.dispatchEvent(new Event("change", { bubbles: true }));
          }
          break;
      }
      acknowledged = sequence;
    }
  }

  async function tick() {
    if (pending || stopped) return;
    pending = true;
    try {
      const { views, ready, language, revision, actions, embedded, game_version, close_browser: closeBrowser } = await request("/lilith/state");
      if (closeBrowser) {
        stopped = true;
        window.close();
        return;
      }
      if (language && languageSelect && [...languageSelect.options].some(({value}) => value === language)) {
        if (languageSelect.value !== language) {
          languageSelect.value = language;
          languageSelect.dispatchEvent(new Event("change", { bubbles: true }));
        }
        const mode = runtime.settings().mode;
        if (language === "en" && mode !== "source") runtime.showOriginal();
        if (language !== "en" && mode !== "translated") runtime.showTranslations();
      }
      window.LilithGameVersion = game_version;
      render(views);
      applyActions(actions || []);
      if (embedded) await window.LilithPanelProxy.sync(request, host.shadowRoot);
      status.textContent = ready
        ? "Connected. Choose a translation language in the panel."
        : "Waiting for the game…";
      const settings = runtime.settings();
      await request("/lilith/patch", {
        method: "POST",
        body: JSON.stringify({
          text: desired(), language: settings.language, revision, acknowledged,
          mode: settings.mode, auto: settings.autoTranslate, can_retry: Boolean(retry && !retry.disabled)
        })
      });
    } catch (_) {
      status.textContent = stopped ? "Session ended. Open the launcher to reconnect." : "Reconnecting to the game…";
    } finally {
      pending = false;
    }
  }

  void tick();
  setInterval(tick, 500);
})();
