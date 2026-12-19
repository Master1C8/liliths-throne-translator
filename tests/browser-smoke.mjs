import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { setTimeout as sleep } from "node:timers/promises";

const { CHROMIUM, SMOKE_URL, SMOKE_PANEL_TOKEN, SMOKE_GAME_TOKEN, SMOKE_PROFILE } = process.env;
const prefix = "main-11111111-1111-1111-1111-111111111111:";
const source = "Open the door.";
const translated = "Откройте дверь.";
const browser = spawn(CHROMIUM, [
  "--headless", "--no-first-run", "--disable-background-networking", "--disable-sync",
  "--disable-extensions", "--disable-default-apps", "--remote-debugging-port=0",
  "--window-size=1200,800", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
  `--user-data-dir=${SMOKE_PROFILE}`, "about:blank"
], { stdio: "ignore" });

async function until(description, test) {
  const deadline = Date.now() + 9000;
  let last;
  while (Date.now() < deadline) {
    try {
      last = await test();
      if (last) return last;
    } catch (error) {
      last = error;
    }
    await sleep(100);
  }
  throw new Error(`${description} did not finish: ${String(last)}`);
}

async function game(parts, kind = "story", language, action) {
  const response = await fetch(SMOKE_URL + "/lilith/game", {
    method: "POST",
    headers: { "X-VNRevival-Token": SMOKE_GAME_TOKEN, "Content-Type": "application/json" },
    body: JSON.stringify({ language, action, views: [{ role: "main", groups: [
      { id: prefix + "1", kind, parts }
    ] }] })
  });
  assert.equal(response.status, 200);
  return response.json();
}

async function embedded(path, body) {
  const response = await fetch(SMOKE_URL + path, {
    method: body ? "POST" : "GET",
    headers: { "X-VNRevival-Token": SMOKE_GAME_TOKEN, "Content-Type": "application/json" },
    body: body && JSON.stringify(body)
  });
  assert.equal(response.status, 200);
  return response.json();
}

function callProtocol(url) {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(url);
    const pending = new Map();
    const listeners = new Map();
    let id = 0;
    socket.addEventListener("error", reject, { once: true });
    socket.addEventListener("open", () => resolve({
      close: () => socket.close(),
      on: (method, listener) => listeners.set(method, listener),
      call(method, params) {
        return new Promise((done, fail) => {
          const next = ++id;
          pending.set(next, { done, fail });
          socket.send(JSON.stringify({ id: next, method, params }));
        });
      }
    }), { once: true });
    socket.addEventListener("message", ({ data }) => {
      const message = JSON.parse(data);
      if (message.method) listeners.get(message.method)?.(message.params);
      const request = pending.get(message.id);
      if (!request) return;
      pending.delete(message.id);
      if (message.error) request.fail(new Error(message.error.message));
      else request.done(message.result);
    });
  });
}

let protocol;
try {
  const port = await until("Chromium startup", async () => {
    const address = await readFile(`${SMOKE_PROFILE}/DevToolsActivePort`, "utf8");
    return address.split("\n")[0];
  });
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  protocol = await callProtocol(targets.find(({ type }) => type === "page").webSocketDebuggerUrl);
  const evaluate = async (expression) => {
    const reply = await protocol.call("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.exception?.description || reply.exceptionDetails.text);
    return reply.result.value;
  };
  let providerRequests = 0;
  await protocol.call("Fetch.enable", { patterns: [{ urlPattern: "https://translate.googleapis.com/*" }] });
  protocol.on("Fetch.requestPaused", ({ requestId }) => {
    providerRequests += 1;
    void protocol.call("Fetch.fulfillRequest", {
      requestId, responseCode: 200,
      responseHeaders: [
        { name: "Content-Type", value: "application/json" },
        { name: "Access-Control-Allow-Origin", value: "*" }
      ],
      body: Buffer.from(JSON.stringify([[[translated]]])).toString("base64")
    });
  });
  await protocol.call("Page.navigate", { url: SMOKE_URL + "/engine#" + SMOKE_PANEL_TOKEN });
  const part = [[prefix + "2", source]];
  await until("Source mirrored from game", async () => {
    await game(part);
    return evaluate(`document.querySelector("#mirror")?.textContent === ${JSON.stringify(source)}`);
  });
  assert.equal(await evaluate("document.documentElement.dataset.mode"), "engine");
  await game(part, "story", "ru");
  try {
    await until("Translation applied through the real loopback route", async () => {
      const reply = await game(part);
      return reply[prefix + "2"] === translated;
    });
  } catch (error) {
    console.error(await evaluate(`(() => {
      const runtime = window.__vnRevivalTranslator;
      const panel = document.getElementById("vnrevival-translator-liliths-throne").shadowRoot;
      return {
        language: runtime.settings().language, provider: runtime.settings().provider,
        mode: runtime.settings().mode, visibility: document.visibilityState,
        panel: panel.querySelector(".status").textContent,
        mirror: document.querySelector("#mirror").textContent,
        visibleNodes: runtime.collectVisibleTextNodes().length
      };
    })()`));
    throw error;
  }
  assert.equal(providerRequests, 1);
  await game(part, "story", undefined, { sequence: 1, name: "original" });
  await until("Original mode clears the translated game value", async () => {
    return Object.keys(await game(part)).length === 0 && await evaluate(
      'window.__vnRevivalTranslator.settings().language === "ru" && window.__vnRevivalTranslator.settings().mode === "source"'
    );
  });
  await game(part, "story", undefined, { sequence: 2, name: "translated" });
  await until("Cached translation returned", async () => {
    const reply = await game(part);
    return reply[prefix + "2"] === translated;
  });
  assert.equal(providerRequests, 1);
  const next = [[prefix + "3", "A different scene."]];
  assert.deepEqual(await game(next), {});
  const shortcut = prefix + "4";
  const label = prefix + "5";
  const choices = [[shortcut, "Shift + 1", "shortcut"], [label, "New game"]];
  await until("One grouped choice with original shortcut", async () => {
    const patch = await game(choices, "control");
    assert.equal(patch[shortcut], undefined);
    return patch[label] === translated && await evaluate(`(() => {
      const cards = document.querySelectorAll('#mirror [data-kind="control"]');
      return cards.length === 1 && cards[0].querySelector("kbd").textContent === "Shift + 1"
        && cards[0].querySelector("span").textContent === ${JSON.stringify(translated)};
    })()`);
  });
  await game(choices, "control", undefined, { sequence: 3, name: "auto-off" });
  await until("Auto-translation was disabled", () => evaluate("!window.__vnRevivalTranslator.settings().autoTranslate"));
  const manualLabel = prefix + "6";
  const manualChoices = [[shortcut, "Shift + 1", "shortcut"], [manualLabel, "Manual action fixture"]];
  await game(manualChoices, "control");
  await until("New untranslated label mirrored", () => evaluate('document.querySelector("#mirror").textContent.includes("Manual action fixture")'));
  assert.equal((await game(manualChoices, "control"))[manualLabel], undefined);
  await game(manualChoices, "control", undefined, { sequence: 4, name: "translate-now" });
  await until("Manual translation reached game while auto is disabled", async () => {
    return (await game(manualChoices, "control"))[manualLabel] === translated;
  });
  await evaluate("delete document.documentElement.dataset.mode");
  for (const width of [1200, 550, 320]) {
    await protocol.call("Emulation.setDeviceMetricsOverride", {
      width, height: 720, deviceScaleFactor: 1, mobile: false
    });
    assert.equal(await evaluate(`(() => {
      const host = document.querySelector("#panel-slot > div");
      const panel = host.shadowRoot.querySelector(".panel").getBoundingClientRect();
      const card = document.querySelector('[data-kind="control"]').getBoundingClientRect();
      const shortcut = document.querySelector("kbd").getBoundingClientRect();
      return panel.left >= 0 && panel.right <= innerWidth && card.right <= innerWidth
        && shortcut.top < card.bottom && shortcut.bottom > card.top
        && document.documentElement.scrollWidth <= innerWidth;
    })()`), true, `Panel and choice fit at ${width}px`);
  }
  const markup = await until("Same-window settings controls published by the engine", async () => {
    const state = await embedded("/lilith/embedded");
    return state.html.includes("Translation service") && state.html;
  });
  assert.match(markup, /class="provider"[^>]+data-lilith-control="/);
  assert.match(markup, /class="openAICompatibleModel"[^>]+data-lilith-control="/);
  await evaluate(`document.getElementById("vnrevival-translator-liliths-throne").shadowRoot
    .querySelector('input[type="password"]').value = "synthetic-key-that-must-stay-local"`);
  await sleep(650);
  const redacted = await embedded("/lilith/embedded");
  assert.match(redacted.html, /type="password"/);
  assert.ok(!redacted.html.includes("synthetic-key-that-must-stay-local"));
  await evaluate(`document.getElementById("vnrevival-translator-liliths-throne").shadowRoot
    .querySelector('input[type="password"]').value = ""`);
  const checkbox = markup.match(/class="auto"[^>]+data-lilith-control="(\d+)"/);
  assert.ok(checkbox);
  await embedded("/lilith/embedded-event", { target: Number(checkbox[1]), action: "change", checked: true });
  await until("Embedded control updates actual engine settings", () => evaluate("window.__vnRevivalTranslator.settings().autoTranslate"));
  const discord = markup.match(/<button[^>]*data-lilith-control="(\d+)"[^>]*>Discord<\/button>/);
  assert.ok(discord, "The embedded drawer must expose Discord");
  await embedded("/lilith/embedded-event", { target: Number(discord[1]), action: "click" });
  const deleteButton = markup.match(/class="danger cacheDelete"[^>]+data-lilith-control="(\d+)"/);
  assert.ok(deleteButton);
  await embedded("/lilith/embedded-event", { target: Number(deleteButton[1]), action: "click" });
  const prompt = await until("Destructive settings action requests confirmation", async () => {
    const state = await embedded("/lilith/embedded");
    return state.notice?.kind === "confirm" && state.notice;
  });
  await embedded("/lilith/embedded-event", { ...prompt.event, confirm: false });
  console.log("Chromium smoke passed: native language and auto controls, mocked manual translation, original mode, cached replay, stale node rejection, protected shortcuts, responsive layout, embedded settings and confirmation");
} finally {
  protocol?.close();
  browser.kill();
  await new Promise((resolve) => {
    if (browser.exitCode !== null || browser.signalCode !== null) resolve();
    else browser.once("exit", resolve);
  });
}
