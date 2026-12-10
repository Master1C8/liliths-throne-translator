(function (namespace, role) {
  "use strict";

  var byNode = new WeakMap();
  var groupIds = new WeakMap();
  var committed = [];
  var nextId = 0;
  var privateSelector = [
    "script", "style", "noscript", "svg", "input", "textarea", "select", "option",
    "[contenteditable]:not([contenteditable='false'])", "[hidden]", "[aria-hidden='true']",
    ".saveLoadButton", ".deleteSaveButton", "[id^='saveSlot']", "[id^='loadSlot']",
    "[id^='playerName']", ".player-name", ".character-name"
  ].join(",");
  var responseSelector = ".response-box,.response-tab,.response-switcher";
  var controlSelector = "button,a,[role='button'],.normal-button,.title-button,.square-button,.button";
  var shortcutSelector = ".hotkey-icon,.response-switcher,kbd";
  var blockSelector = [
    "p", "li", "td", "th", "h1", "h2", "h3", "h4", "blockquote",
    ".description", ".speech", ".content-title", ".response-container"
  ].join(",");

  function closest(element, selector) {
    for (var current = element; current; current = current.parentElement) {
      var matches = current.matches || current.webkitMatchesSelector;
      if (matches && matches.call(current, selector)) return current;
    }
    return null;
  }

  function restore(record) {
    if (record.applied !== null && record.node.nodeValue === record.applied) {
      record.node.nodeValue = record.source;
    }
    record.applied = null;
  }

  function visible(element) {
    if (!element.getClientRects().length) return false;
    var style = window.getComputedStyle(element);
    return style.visibility === "visible";
  }

  function id() {
    return namespace + ":" + (++nextId);
  }

  function sourceRecord(node) {
    var record = byNode.get(node);
    if (!record || (node.nodeValue !== record.applied && node.nodeValue !== record.source)) {
      record = { id: id(), node: node, source: node.nodeValue, applied: null };
      byNode.set(node, record);
    }
    return record;
  }

  function sync(serialized, active) {
    var desired = JSON.parse(serialized);
    var groups = Object.create(null);
    var ordered = [];
    var live = [];
    var liveIds = Object.create(null);
    var characters = 0;
    if (active && document.body) {
      var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);
      for (var node = walker.nextNode(); node && live.length < 1200; node = walker.nextNode()) {
        var parent = node.parentElement;
        if (!parent || !node.nodeValue.trim() || closest(parent, privateSelector) || !visible(parent)) continue;
        var record = sourceRecord(node);
        if (record.source.length > 6000 || characters + record.source.length > 60000) break;
        characters += record.source.length;
        var control = closest(parent, responseSelector) || closest(parent, controlSelector);
        var container = control || closest(parent, blockSelector) || parent;
        var groupId = groupIds.get(container);
        if (!groupId) {
          groupId = id();
          groupIds.set(container, groupId);
        }
        if (!groups[groupId]) {
          var kind = role === "tooltip" ? "tooltip" : (control ? "control" : (role === "main" ? "story" : "ui"));
          groups[groupId] = { id: groupId, kind: kind, parts: [] };
          ordered.push(groups[groupId]);
        }
        var shortcut = closest(parent, shortcutSelector);
        groups[groupId].parts.push(shortcut ? [record.id, record.source, "shortcut"] : [record.id, record.source]);
        if (!shortcut) {
          live.push(record);
          liveIds[record.id] = true;
        }
      }
    }

    committed.forEach(function (record) {
      if (!liveIds[record.id]) restore(record);
    });
    live.forEach(function (record) {
      var translated = desired[record.id];
      if (typeof translated !== "string" || !translated.trim() || translated === record.source) {
        restore(record);
      } else if (record.node.nodeValue === record.source || record.node.nodeValue === record.applied) {
        record.node.nodeValue = translated;
        record.applied = translated;
      }
    });
    committed = live;
    return active ? JSON.stringify({ role: role, groups: ordered }) : "null";
  }

  window.__vnLilithTextBridge = { sync: sync };
  return window.__vnLilithTextBridge;
})
