# Lilith’s Throne Translator

Real-time translation for the Windows EXE build of Lilith’s Throne v0.4.11.9.

## Play

Extract the entire translator ZIP into Windows. Close any existing Lilith’s
Throne window. Open **Launch Liliths Throne Translator.cmd** and select the
game’s original `LT.exe` if the launcher prompts for it. The first game
window can take a few minutes to appear under Parallels.

Choose your language and provider in the separate translator panel. Keep that
panel open and selected while you play. The game is controlled from its own
window. The panel mirrors text and sends translations back to the game.
Switch the panel to Original, English, or close the panel to restore source
text. Closing the game terminates the launcher and translation service.

The default provider is Google. The optional OpenAI-compatible provider uses
the selected service and the key saved through the panel. Translatable scene
text is sent to the selected provider when translation is enabled. Credentials
use Windows Credential Manager. The borrowed CoC2 runtime stores settings and
translation cache in the panel’s local browser profile. The game’s save
directory stays with the installation selected at launch.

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

## Upstream and integration

The browser runtime, panel, provider definitions, languages, and local
credential service come from CoC2 Translator commit
`3180aa24838b3d25c8cbe93ddc9c7b67430b9b98`. The included CoC2 source files
remain byte-identical to that revision. See `vendor/coc2/LICENSE`.

The JavaFX bridge handles six separate game WebViews. It forwards only
eligible text and never replaces game elements or event handlers. The local
service binds to loopback. The game and panel use separate session tokens.
Timed-out sessions and replaced nodes drop pending translations. Steam and
CrossOver discovery and Electron CDP injection are specific to CoC2. This
mod uses a local Windows game and a separate Chromium panel.
