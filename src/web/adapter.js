(function () {
  "use strict";
  const row = "[data-lilith-row]";
  window.VNRevivalGameAdapter = Object.freeze({
    contractVersion: 2,
    privateSelectors: ["#bridge-status", "#bridge-heading", "[data-translation-private]"],
    storySelectors: ['[data-kind="story"]'],
    controlSelectors: ['[data-kind="control"]'],
    tooltipSelectors: ['[data-kind="tooltip"]'],
    containerSelectors: [row],
    getGameVersion: () => window.LilithGameVersion || "",
    hasSourceText: (text, core) => core.hasEnglishText(text),
    classifyNode(node) {
      return node.parentElement?.closest(row)?.dataset.kind;
    },
    findContextContainer(node) {
      return node.parentElement?.closest(row);
    }
  });
})();
