(function () {
  "use strict";

  function node(selector) {
    return document.querySelector(selector);
  }

  [
    ".openAICompatibleBox", ".openAICompatibleAdvanced", ".openAICompatiblePromptEditor",
    ".openAICompatibleGlossaryEditor"
  ].forEach(function (selector) {
    var field = node(selector) || node("#" + selector.slice(1));
    field.hidden = false;
  });
  [".language", ".provider", ".openAICompatibleModel"].forEach(function (selector) {
    var field = node(selector);
    var option = document.createElement("option");
    option.value = "synthetic";
    option.textContent = "Fixture provider with a deliberately long model or language name";
    field.appendChild(option);
    field.value = option.value;
  });
  node(".status").textContent = "A longer provider status must stay readable and must not cross into the Retry control.".repeat(3);
  node(".siteGlossaryStatus").textContent = "Fixture glossary with several entries and a longer status message";
  node(".keyState").textContent = "VeryLongProviderProfileRepresentativeOfAUserSuppliedCustomEndpoint.example";
  node(".keyEdit").hidden = false;

  window.checkLayout = function (expectedWidth) {
    var out = [];
    var rect = function (selector) { return node(selector).getBoundingClientRect(); };
    var check = function (condition, name, metric) {
      out.push((condition ? "OK " : "FAIL ") + name + " " + Math.round(metric));
    };
    var language = rect(".language"), langLabel = rect(".quickLanguageLabel");
    var auto = rect(".auto"), track = rect(".autoToggle");
    var status = rect(".status"), retry = rect(".retry");
    var reasoning = rect(".openAICompatibleReasoningEffort");
    var concurrent = rect(".openAICompatibleConcurrency");
    var keyText = rect(".keyState"), keyChange = rect(".keyEdit");
    var prompt = rect(".openAICompatiblePrompt"), reset = rect(".openAICompatiblePromptReset");
    var glossaryStatus = rect(".siteGlossaryStatus"), glossary = rect(".openAICompatibleSiteGlossary");
    var fields = document.querySelectorAll("select,input:not([type='checkbox']),textarea,button");
    var extent = document.documentElement.clientWidth;
    check(Math.abs(window.innerWidth - expectedWidth) < 18, "WebView viewport", window.innerWidth);
    var escaped = 0;
    for (var i = 0; i < fields.length; i++) {
      var field = fields[i].getBoundingClientRect();
      if (field.width > 0 && (field.left < -1 || field.right > extent + 1)) escaped++;
    }
    check(language.left - langLabel.right >= 7, "Language label gap", language.left - langLabel.right);
    check(Math.abs(auto.top - track.top) < 1 && Math.abs(auto.bottom - track.bottom) < 1
      && Math.abs(auto.left - track.left) < 1 && Math.abs(auto.right - track.right) < 1,
      "Auto hit area stays within its own row", auto.bottom - track.bottom);
    check(retry.top - status.bottom >= 3, "Provider status and retry do not touch", retry.top - status.bottom);
    check(concurrent.left - reasoning.right >= 6 || concurrent.top - reasoning.bottom >= 6,
      "Model fields have a gutter or wrap", Math.max(concurrent.left - reasoning.right, concurrent.top - reasoning.bottom));
    check(keyChange.left - keyText.right >= 6, "Key status and edit button have a gap", keyChange.left - keyText.right);
    check(prompt.top - reset.bottom >= 4, "Prompt heading clears editor", prompt.top - reset.bottom);
    check(glossary.top - glossaryStatus.bottom >= 4, "Glossary status clears editor", glossary.top - glossaryStatus.bottom);
    check(escaped === 0, "Controls inside viewport", escaped);
    return out.join("\n");
  };
})();
