(function () {
  "use strict";
  const selectors = "button, select, input, textarea, a.contactIcon.discord";
  let notice = null;
  let activeEvent = null;

  function ask(kind, text, initial) {
    if (!activeEvent) return kind === "confirm" ? false : null;
    const answer = activeEvent[kind];
    if (answer !== null && answer !== undefined) return answer;
    notice = { kind, text, initial, event: activeEvent };
    return kind === "confirm" ? false : null;
  }

  window.confirm = (text) => ask("confirm", String(text));
  window.prompt = (text, initial) => ask("prompt", String(text), String(initial || ""));
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: async (text) => { notice = { kind: "clipboard", text: String(text) }; } }
  });

  function snapshot(root, controls) {
    const shell = document.createElement("div");
    for (const child of root.children) shell.appendChild(child.cloneNode(true));
    const copies = shell.querySelectorAll(selectors);
    controls.forEach((control, index) => {
      const clone = copies[index];
      clone.dataset.lilithControl = index;
      if (control instanceof HTMLSelectElement) {
        Array.from(clone.options).forEach((option, i) => {
          option.toggleAttribute("selected", control.options[i].selected);
        });
      } else if (control instanceof HTMLTextAreaElement) {
        clone.textContent = control.value;
      } else if (control instanceof HTMLInputElement) {
        if (control.type === "password") clone.removeAttribute("value");
        else clone.setAttribute("value", control.value);
        if (control.type === "checkbox") clone.toggleAttribute("checked", control.checked);
      }
    });
    // The JavaFX drawer handles its own visibility and only contains settings.
    shell.querySelector(".panel")?.classList.remove("collapsed");
    // JavaFX blocks popups. Forward a native drawer button through the normal control proxy.
    const discord = shell.querySelector("a.contactIcon.discord");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary";
    button.textContent = "Discord";
    button.dataset.lilithControl = discord.dataset.lilithControl;
    shell.querySelector(".site").replaceWith(button);
    shell.querySelectorAll(".collapseToggle,.screenshotBatchRow").forEach(node => node.remove());
    return shell.innerHTML;
  }

  function apply(event, controls) {
    const target = controls[event.target];
    if (!target || target.disabled || target.readOnly) return;
    activeEvent = event;
    try {
      if (event.action === "focus" && target.matches(".openAICompatibleModel")) {
        target.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
      } else if (event.action === "click" && target.matches("button, a.contactIcon.discord")) {
        target.click();
      } else if (event.action === "change" && !(target instanceof HTMLButtonElement)) {
        if (target.type === "checkbox") target.checked = event.checked;
        else target.value = event.value;
        target.dispatchEvent(new Event("change", { bubbles: true }));
      }
    } finally {
      if (target.type === "password") target.value = "";
      activeEvent = null;
    }
  }

  async function sync(request, root) {
    const controls = Array.from(root.querySelectorAll(selectors));
    const outgoing = notice;
    const { events } = await request("/lilith/panel-sync", {
      method: "POST", body: JSON.stringify({ html: snapshot(root, controls), notice: outgoing })
    });
    if (notice === outgoing) notice = null;
    for (const event of events) apply(event, controls);
  }

  window.LilithPanelProxy = Object.freeze({ sync });
})();
