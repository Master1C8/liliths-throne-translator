(function (namespace, role) {
  "use strict";

  var byNode = new WeakMap();
  var groupIds = new WeakMap();
  var committed = [];
  var fitted = new Map();
  var rtlStyles = new Map();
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
  var proseSelector = "p,li,blockquote,.description,.speech";
  var rtlProperties = ["direction", "text-align"];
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

  function restoreLabel(label, record) {
    label.style.fontSize = record.fontSize;
    label.style.whiteSpace = record.whiteSpace;
    label.style.lineHeight = record.lineHeight;
    label.style.overflowWrap = record.overflowWrap;
  }

  function fitLabel(label) {
    var style = window.getComputedStyle(label);
    var horizontal = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    var available = label.clientWidth - horizontal;
    var range = document.createRange();
    range.selectNodeContents(label);
    var width = range.getBoundingClientRect().width;
    if (available < 12 || width <= available) return;
    var base = parseFloat(style.fontSize);
    var scale = available / width;
    var original = {
      fontSize: label.style.fontSize,
      whiteSpace: label.style.whiteSpace,
      lineHeight: label.style.lineHeight,
      overflowWrap: label.style.overflowWrap
    };
    fitted.set(label, original);
    if (scale >= 0.72) {
      label.style.fontSize = Math.floor(base * scale * 10) / 10 + "px";
    } else {
      // Keep the physical response grid fixed for longer translations.
      var frame = label.parentElement.clientHeight;
      var vertical = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
      var line = Math.max(8, Math.floor((frame - vertical) / 2));
      label.style.fontSize = Math.min(base * 0.85, line) + "px";
      label.style.whiteSpace = "normal";
      label.style.lineHeight = line + "px";
      label.style.overflowWrap = "break-word";
    }
  }

  function syncRtlStyles(blocks) {
    rtlStyles.forEach(function (properties, block) {
      if (blocks.has(block)) return;
      properties.forEach(function (original) {
        block.style.setProperty(original.name, original.value, original.priority);
      });
      rtlStyles.delete(block);
    });
    blocks.forEach(function (block) {
      if (rtlStyles.has(block)) return;
      var properties = window.getComputedStyle(block).textAlign === "center" ? ["direction"] : rtlProperties;
      rtlStyles.set(block, properties.map(function (name) {
        return { name: name, value: block.style.getPropertyValue(name), priority: block.style.getPropertyPriority(name) };
      }));
      block.style.setProperty("direction", "rtl", "important");
      if (properties === rtlProperties) block.style.setProperty("text-align", "right", "important");
    });
  }

  function sync(serialized, active, language) {
    var desired = JSON.parse(serialized);
    var groups = Object.create(null);
    var ordered = [];
    var live = [];
    var liveIds = Object.create(null);
    var characters = 0;
    var labels = new Set();
    var rtl = role === "main" && (language === "fa" || language === "ar" || language === "he");
    var rtlBlocks = new Set();
    var changed = false;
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
          record.rtlBlock = rtl && !control && closest(container, proseSelector) === container ? container : null;
          live.push(record);
          liveIds[record.id] = true;
        }
      }
    }

    committed.forEach(function (record) {
      if (!liveIds[record.id]) {
        if (record.applied !== null) changed = true;
        restore(record);
      }
    });
    live.forEach(function (record) {
      var translated = desired[record.id];
      if (typeof translated !== "string" || !translated.trim() || translated === record.source) {
        if (record.applied !== null) changed = true;
        restore(record);
      } else if (record.node.nodeValue === record.source || record.node.nodeValue === record.applied) {
        if (record.node.nodeValue !== translated) {
          record.node.nodeValue = translated;
          changed = true;
        }
        record.applied = translated;
        if (record.rtlBlock) rtlBlocks.add(record.rtlBlock);
        var label = closest(record.node.parentElement, ".response-text");
        if (label) labels.add(label);
      }
    });
    syncRtlStyles(rtlBlocks);
    fitted.forEach(function (original, label) {
      if (!labels.has(label) || changed || original.viewport !== window.innerWidth) {
        restoreLabel(label, original);
        fitted.delete(label);
      }
    });
    labels.forEach(function (label) {
      if (fitted.has(label)) return;
      fitLabel(label);
      var original = fitted.get(label);
      if (original) original.viewport = window.innerWidth;
    });
    committed = live;
    return active ? JSON.stringify({ role: role, groups: ordered }) : "null";
  }

  window.__vnLilithTextBridge = { sync: sync };
  return window.__vnLilithTextBridge;
})
