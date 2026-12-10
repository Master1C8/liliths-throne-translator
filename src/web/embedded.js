(function () {
  "use strict";
  var root = document.getElementById("panel-root");
  var question = document.getElementById("question");
  var input = document.getElementById("question-input");
  var current = null;
  var lastHtml = "";
  var token = "";
  var pending = false;
  var outbound = Promise.resolve();

  function request(path, payload) {
    var headers = { "X-VNRevival-Token": token };
    var options = { headers: headers, cache: "no-store" };
    if (payload) {
      headers["Content-Type"] = "application/json";
      options.method = "POST";
      options.body = JSON.stringify(payload);
    }
    return fetch(path, options).then(function (response) {
      if (!response.ok) throw new Error("Settings connection closed");
      return response.json();
    });
  }

  function send(event) {
    outbound = outbound.catch(function () {}).then(function () {
      return request("/lilith/embedded-event", event);
    });
    outbound.catch(function () {
      if (!lastHtml) root.textContent = "Settings connection unavailable.";
    });
  }

  function show(notice) {
    if (!notice) return;
    if (notice.kind === "clipboard") {
      window.lilithSettingsHost.copyText(notice.text);
      return;
    }
    if (!notice.event) return;
    current = notice;
    document.getElementById("question-text").textContent = notice.text;
    input.hidden = notice.kind !== "prompt";
    input.value = notice.initial || "";
    question.hidden = false;
    if (!input.hidden) input.focus();
    else document.getElementById("question-cancel").focus();
  }

  function answer(accepted) {
    if (!current) return;
    var event = current.event;
    if (current.kind === "confirm") event.confirm = accepted;
    else if (accepted && input.value.trim()) event.prompt = input.value.trim();
    else event = null;
    question.hidden = true;
    current = null;
    if (event) send(event);
  }

  document.getElementById("question-cancel").onclick = function () { answer(false); };
  document.getElementById("question-ok").onclick = function () { answer(true); };
  question.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { event.preventDefault(); answer(false); }
    if (event.key === "Enter" && !input.hidden) { event.preventDefault(); answer(true); }
  });

  function control(target) {
    for (var element = target; element && element !== root; element = element.parentElement) {
      if (element.hasAttribute("data-lilith-control")) return element;
    }
    return null;
  }

  function forward(target, action) {
    send({
      target: Number(target.getAttribute("data-lilith-control")), action: action,
      value: String(target.value || ""), checked: Boolean(target.checked)
    });
  }

  root.addEventListener("click", function (event) {
    var target = control(event.target);
    if (target && target.tagName === "BUTTON") {
      event.preventDefault();
      forward(target, "click");
    }
  });
  root.addEventListener("change", function (event) {
    var target = control(event.target);
    if (!target || target.readOnly) return;
    forward(target, "change");
    if (target.type === "password") target.value = "";
    if (target.tagName === "SELECT") target.blur();
  });
  root.addEventListener("mousedown", function (event) {
    var target = control(event.target);
    if (target && target.classList.contains("openAICompatibleModel")) forward(target, "focus");
  });
  root.addEventListener("keydown", function (event) {
    var target = control(event.target);
    if (target && target.type === "password" && event.key === "Enter" && target.value) {
      event.preventDefault();
      forward(target, "change");
      target.value = "";
      target.blur();
    }
  });

  function tick() {
    if (!token || pending) return;
    pending = true;
    request("/lilith/embedded").then(function (state) {
      var focused = document.activeElement;
      var editing = focused && root.contains(focused) &&
        /^(SELECT|TEXTAREA|INPUT)$/.test(focused.tagName) && focused.type !== "checkbox";
      if (state.html && state.html !== lastHtml && !editing && !current) {
        var scroll = window.pageYOffset;
        root.innerHTML = state.html;
        lastHtml = state.html;
        window.scrollTo(0, scroll);
      }
      show(state.notice);
    }).catch(function () {
      if (!lastHtml) root.textContent = "Waiting for the translator…";
    }).then(function () { pending = false; });
  }

  window.startLilithSettings = function (value) {
    token = value;
    tick();
  };
  setInterval(tick, 450);
})();
