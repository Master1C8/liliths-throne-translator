# Lilith’s Throne Translator

Real-time translation for the Windows EXE build of Lilith’s Throne v0.4.11.9.

## Play

Extract the entire translator ZIP into Windows. Close any existing Lilith’s
Throne window. Open **Launch Liliths Throne Translator.cmd** and select the
game’s original `LT.exe` if the launcher prompts for it. The first game
window can take a few minutes to appear under Parallels.

Open **Translation** in the upper-right corner of the original game window.
The menu offers language selection, auto-translation, original or translated
text, manual translation, and retry. Showing the original keeps your target
language selected. The game uses its own layout, shortcuts, events, and saves.

Choose **Full settings…** from the same menu to open the CoC2 settings panel
for providers, models, API keys, prompts, glossary overrides, cache, and logs.
The settings open as a drawer inside the game. Use **Close** to dismiss it.

Microsoft Edge or Google Chrome must be installed in Windows. The default
provider is Google. The selected provider, language, and cache are reused on
the next launch. Closing the game ends the background engine. Source text
is sent to the selected provider when translation is enabled. API keys use
Windows Credential Manager.

## Build

Requires Python 3.11 or newer, JDK 17 or newer, and an extracted copy of the
original Windows game. Run:

```sh
python3 build.py --game "/path/to/LT.exe" --javac /path/to/javac --jar /path/to/jar
```

The build pins the original EXE checksum, compiles a Java 8 bridge against
the bundled JavaFX, and packages the pinned Python 3.11.9 embedded runtime.
Use `--python-zip` to reuse a verified official archive. The ZIP is in
`dist/`. It contains neither the game nor a bundled translation corpus.

For VN Revival releases, build with `--release` from a clean checkout whose
commit matches the verified public `origin/main`. That build adds the exact
source commit and package version to `vnrevival-release.json` at the ZIP root.

For archived releases, see [Archive and recovery](docs/ARCHIVAL.md) for exact
downloads, checksums, and a clean rebuild procedure.

## Upstream and integration

The browser runtime, panel, provider definitions, languages, and local
credential service come from CoC2 Translator commit
`3180aa24838b3d25c8cbe93ddc9c7b67430b9b98`. The bundled local service accepts
numeric locale regions such as `es-419` when fetching the VN Revival glossary.
See `vendor/coc2/LICENSE`.

The JavaFX bridge handles six separate game WebViews. It forwards only
eligible text and never replaces game elements or event handlers. The local
service binds to loopback. The game and panel use separate session tokens.
Timed-out sessions and replaced nodes drop pending translations. Steam and
CrossOver discovery and Electron CDP injection are specific to CoC2. This
mod uses the original Windows game window with a native language menu and a background Chromium engine.
