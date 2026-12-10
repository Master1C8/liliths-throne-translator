import { readFileSync } from "node:fs";
import "../vendor/coc2/src/panel-view.js";

const embed = readFileSync(process.argv[2], "utf8");
const panel = globalThis.VNRevivalPanelView.render({
  maxSystemPromptChars: 6000, maxGlossaryChars: 6000, siteURL: "https://example.invalid", siteName: "Fixture"
});
process.stdout.write("<!doctype html><meta charset=utf-8><style>" + embed +
  "</style><div id=panel-root>" + panel + "</div>");
