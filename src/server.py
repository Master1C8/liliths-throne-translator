"""Windows game launcher and authenticated loopback bridge for the CoC2 runtime."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import ctypes
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from local_service import (
    BridgeError,
    LocalServiceBridge,
    LocalServiceHTTPServer,
    LocalServiceRequestHandler,
)

PORT = 39767
ORIGIN = f"http://127.0.0.1:{PORT}"
GAME_TYPES = {".exe": "exe64", ".jar": "jar"}
MAX_BODY = 2 * 1024 * 1024
PANEL_LEASE = 5.0
GAME_LEASE = 5.0
ROLES = frozenset({"main", "attributes", "right", "left-buttons", "right-buttons", "tooltip"})
KINDS = frozenset({"story", "ui", "control", "tooltip"})
IDENTIFIER = re.compile(r"[a-z-]{1,16}-[a-f0-9-]{36}:[1-9][0-9]{0,9}")
HERE = Path(__file__).resolve().parent
LANGUAGE_CODE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?")
PLAYER_ACTIONS = frozenset({
    "original", "translated", "translate-now", "retry", "auto-on", "auto-off",
})




def parse_views(payload: dict) -> tuple[list, set[str]]:
    views = payload.get("views")
    if not isinstance(views, list) or len(views) > len(ROLES):
        raise ValueError("Invalid game views")
    roles = set()
    node_ids = set()
    group_ids = set()
    translatable_ids = set()
    for view in views:
        if not isinstance(view, dict):
            raise ValueError("Invalid game view")
        role = view.get("role")
        groups = view.get("groups")
        if not isinstance(role, str) or role not in ROLES or role in roles or not isinstance(groups, list):
            raise ValueError("Invalid view role")
        if len(groups) > 1200:
            raise ValueError("Too many text groups")
        roles.add(role)
        part_count = 0
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError("Invalid text group")
            key, kind, parts = group.get("id"), group.get("kind"), group.get("parts")
            if (not isinstance(key, str) or not IDENTIFIER.fullmatch(key) or not key.startswith(role + "-")
                    or key in group_ids or not isinstance(kind, str) or kind not in KINDS
                    or not isinstance(parts, list) or not parts):
                raise ValueError("Invalid text group")
            group_ids.add(key)
            part_count += len(parts)
            if part_count > 1200:
                raise ValueError("Too many text parts")
            for part in parts:
                if (not isinstance(part, list) or len(part) not in (2, 3)
                        or (len(part) == 3 and part[2] != "shortcut")):
                    raise ValueError("Invalid text part")
                node, source = part[:2]
                if (not isinstance(node, str) or not IDENTIFIER.fullmatch(node) or not node.startswith(role + "-")
                        or node in node_ids or not isinstance(source, str) or len(source) > 6000):
                    raise ValueError("Invalid text part")
                node_ids.add(node)
                if len(part) == 2:
                    translatable_ids.add(node)
    return views, translatable_ids


class Mirror:
    def __init__(self):
        self.lock = threading.Lock()
        self.views: list = []
        self.game_version = ""
        self.ids: set[str] = set()
        self.desired: dict[str, str] = {}
        self.game_seen = 0.0
        self.panel_seen = 0.0
        self.language = "en"
        self.requested_language: str | None = None
        self.revision = 0
        self.mode = "translated"
        self.auto = True
        self.can_retry = False
        self.actions: list[dict] = []
        self.last_action = 0
        self.browser_closing = False
        self.embedded_until = 0.0
        self.embedded_html = ""
        self.embedded_notice: dict | None = None
        self.embedded_events: list[dict] = []

    def exchange(self, payload: dict) -> tuple[dict[str, str], dict[str, str]]:
        views, ids = parse_views(payload)
        version = payload.get("game_version")
        if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9.+_-]{1,64}", version):
            version = ""
        language = payload.get("language")
        if language is not None and (not isinstance(language, str) or not LANGUAGE_CODE.fullmatch(language)):
            raise ValueError("Invalid target language")
        action = payload.get("action")
        if action is not None and (not isinstance(action, dict) or type(action.get("sequence")) is not int
                or not 1 <= action["sequence"] <= 2147483647
                or not isinstance(action.get("name"), str) or action["name"] not in PLAYER_ACTIONS):
            raise ValueError("Invalid player action")
        with self.lock:
            if action is not None and action["sequence"] > self.last_action:
                name = action["name"]
                if len(self.actions) >= 32:
                    raise ValueError("Too many pending player actions")
                self.actions.append({"sequence": action["sequence"], "name": name})
                if name in ("original", "translated"):
                    self.revision += 1
                    self.desired.clear()
                self.last_action = action["sequence"]
            if language is not None and language != (self.requested_language or self.language):
                self.requested_language = language
                self.revision += 1
                self.desired.clear()
            self.views = views
            self.game_version = version
            self.ids = ids
            self.game_seen = time.monotonic()
            connected = self.game_seen - self.panel_seen <= PANEL_LEASE
            if not connected:
                self.desired.clear()
            self.desired = {key: value for key, value in self.desired.items() if key in ids}
            return self.desired.copy(), {
                "X-Lilith-Language": self.requested_language or self.language,
                "X-Lilith-Connected": str(connected).lower(),
                "X-Lilith-Mode": self.mode,
                "X-Lilith-Auto": str(self.auto).lower(),
                "X-Lilith-Retry": str(self.can_retry).lower(),
            }

    def read(self) -> dict:
        with self.lock:
            live = time.monotonic() - self.game_seen <= GAME_LEASE
            return {
                "views": self.views if live else [],
                "ready": live and bool(self.views),
                "game_version": self.game_version if live else "",
                "language": self.requested_language,
                "revision": self.revision,
                "actions": list(self.actions),
                "close_browser": self.browser_closing,
                "embedded": time.monotonic() <= self.embedded_until,
            }

    def patch(self, payload: dict) -> None:
        text = payload.get("text")
        if not isinstance(text, dict) or len(text) > 7200:
            raise ValueError("Invalid translation map")
        if any(not isinstance(value, str) or len(value) > 16000 for value in text.values()):
            raise ValueError("Invalid translation value")
        revision = payload.get("revision", 0)
        language = payload.get("language")
        acknowledged = payload.get("acknowledged", 0)
        mode = payload.get("mode", "translated")
        auto = payload.get("auto", True)
        can_retry = payload.get("can_retry", False)
        if (type(acknowledged) is not int or acknowledged < 0 or mode not in ("source", "translated")
                or type(auto) is not bool or type(can_retry) is not bool):
            raise ValueError("Invalid player settings")
        if type(revision) is not int or (language is not None and (
                not isinstance(language, str) or not LANGUAGE_CODE.fullmatch(language))):
            raise ValueError("Invalid panel settings")
        with self.lock:
            self.panel_seen = time.monotonic()
            if revision != self.revision or (self.requested_language is not None and language != self.requested_language):
                return
            if acknowledged > self.last_action:
                raise ValueError("Invalid action receipt")
            if language is not None:
                self.language = language
                self.requested_language = None
            self.actions = [action for action in self.actions if action["sequence"] > acknowledged]
            self.mode, self.auto, self.can_retry = mode, auto, can_retry
            self.desired = {key: value for key, value in text.items() if key in self.ids} if mode == "translated" else {}

    def read_embedded(self) -> dict:
        with self.lock:
            if time.monotonic() > self.embedded_until:
                self.embedded_events.clear()
                self.embedded_notice = None
            self.embedded_until = time.monotonic() + PANEL_LEASE
            notice, self.embedded_notice = self.embedded_notice, None
            return {"html": self.embedded_html, "notice": notice}

    def embedded_event(self, payload: dict) -> None:
        target = payload.get("target")
        action = payload.get("action")
        value = payload.get("value", "")
        checked = payload.get("checked", False)
        confirm = payload.get("confirm")
        prompt = payload.get("prompt")
        if (type(target) is not int or not 0 <= target < 200
                or action not in ("click", "change", "focus")
                or not isinstance(value, str) or len(value) > 65536
                or type(checked) is not bool
                or (confirm is not None and type(confirm) is not bool)
                or (prompt is not None and (not isinstance(prompt, str) or len(prompt) > 1024))):
            raise ValueError("Invalid settings interaction")
        with self.lock:
            if time.monotonic() > self.embedded_until or len(self.embedded_events) >= 32:
                raise ValueError("The embedded settings session is unavailable")
            self.embedded_events.append({
                "target": target, "action": action, "value": value, "checked": checked,
                "confirm": confirm, "prompt": prompt,
            })

    def publish_embedded(self, payload: dict) -> dict:
        html, notice = payload.get("html"), payload.get("notice")
        if (not isinstance(html, str) or len(html) > 450000
                or (notice is not None and (not isinstance(notice, dict)
                    or notice.get("kind") not in ("confirm", "prompt", "clipboard")
                    or not isinstance(notice.get("text"), str) or len(notice["text"]) > 2 * 1024 * 1024))):
            raise ValueError("Invalid settings snapshot")
        with self.lock:
            if time.monotonic() > self.embedded_until:
                self.embedded_events.clear()
                return {"events": []}
            self.embedded_html = html
            if notice is not None:
                self.embedded_notice = notice
            events, self.embedded_events = self.embedded_events, []
            return {"events": events}

    def request_browser_close(self) -> None:
        with self.lock:
            self.browser_closing = True


class TranslationService(LocalServiceBridge):
    def openai_translate(self, target, target_name, text, model, *args, **kwargs):
        if isinstance(model, str) and "astra" in model.casefold():
            raise BridgeError("unsupported_model", "Astra models are disabled for this mod.", 400)
        return super().openai_translate(target, target_name, text, model, *args, **kwargs)


class PanelHandler(LocalServiceRequestHandler):
    assets = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/engine": ("index.html", "text/html; charset=utf-8"),
        "/embedded": ("embedded.html", "text/html; charset=utf-8"),
        "/embedded.css": ("embedded.css", "text/css; charset=utf-8"),
        "/embedded.js": ("embedded.js", "text/javascript; charset=utf-8"),
        "/panel-proxy.js": ("panel-proxy.js", "text/javascript; charset=utf-8"),
        "/bootstrap.js": ("bootstrap.js", "text/javascript; charset=utf-8"),
        "/mirror.js": ("mirror.js", "text/javascript; charset=utf-8"),
        "/panel.css": ("panel.css", "text/css; charset=utf-8"),
        "/translator.js": ("translator.js", "text/javascript; charset=utf-8"),
    }

    def setup(self):
        self.request.settimeout(5.0)
        super().setup()

    def _same_origin(self):
        authority = f"127.0.0.1:{self.server.server_address[1]}"
        return (self.headers.get("Host") == authority
                and self.headers.get("Origin") in (None, f"http://{authority}")
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"))

    def _require_auth(self):
        self._check_token(self.server.auth_token)

    def _check_token(self, expected):
        actual = self.headers.get("X-VNRevival-Token", "")
        if not re.fullmatch(r"[a-f0-9]{64}", actual) or not secrets.compare_digest(actual, expected):
            raise BridgeError("unauthorized", "Invalid local helper token", 401)

    def _respond(self, status, data, content_type, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; frame-ancestors 'none'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "connect-src 'self' https://translate.googleapis.com; base-uri 'none'; form-action 'none'")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _json(self, status, data, headers=None):
        self._respond(status, json.dumps(data, ensure_ascii=True).encode(), "application/json; charset=utf-8", headers)

    def _headers(self, status=200):
        # The inherited credential and provider routes are same-origin here.
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def _read_mirror(self):
        length = self.headers.get("Content-Length", "")
        limit = 4 * 1024 * 1024 if self.path == "/lilith/panel-sync" else MAX_BODY
        if not re.fullmatch(r"[0-9]{1,7}", length) or not 0 < int(length) <= limit:
            raise ValueError("Invalid message size")
        payload = json.loads(self.rfile.read(int(length)))
        if not isinstance(payload, dict):
            raise ValueError("Invalid message")
        return payload

    def do_OPTIONS(self):
        self._json(405, {"error": "method_not_allowed"})

    def do_GET(self):
        if not self._same_origin():
            self._json(403, {"error": "invalid_origin"})
            return
        if self.path in self.assets:
            name, content_type = self.assets[self.path]
            self._respond(200, (self.server.web_root / name).read_bytes(), content_type)
            return
        if self.path in ("/lilith/state", "/lilith/embedded"):
            try:
                if self.path == "/lilith/embedded":
                    self._check_token(self.server.game_token)
                    self._json(200, self.server.mirror.read_embedded())
                else:
                    self._require_auth()
                    self._json(200, self.server.mirror.read())
            except BridgeError as error:
                self._json(error.status, {"error": error.code})
            return
        super().do_GET()

    def do_POST(self):
        if not self._same_origin():
            self._json(403, {"error": "invalid_origin"})
            return
        if self.path not in ("/lilith/game", "/lilith/patch", "/lilith/embedded-event", "/lilith/panel-sync"):
            super().do_POST()
            return
        try:
            if self.path == "/lilith/game":
                self._check_token(self.server.game_token)
                translations, headers = self.server.mirror.exchange(self._read_mirror())
                self._json(200, translations, headers)
            elif self.path == "/lilith/embedded-event":
                self._check_token(self.server.game_token)
                self.server.mirror.embedded_event(self._read_mirror())
                self._json(200, {"ok": True})
            elif self.path == "/lilith/panel-sync":
                self._require_auth()
                self._json(200, self.server.mirror.publish_embedded(self._read_mirror()))
            else:
                self._require_auth()
                self.server.mirror.patch(self._read_mirror())
                self._json(200, {"ok": True})
        except BridgeError as error:
            self._json(error.status, {"error": error.code})
        except (ValueError, UnicodeError):
            self._json(400, {"error": "invalid_message"})


def server_for(port, service, web_root):
    server = LocalServiceHTTPServer(("127.0.0.1", port), PanelHandler, service, secrets.token_hex(32))
    server.game_token = secrets.token_hex(32)
    server.web_root = web_root
    server.mirror = Mirror()
    return server


def powershell(script, *args):
    script = "$ErrorActionPreference='Stop'; " + script
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    env = os.environ.copy()
    env.update({f"LILITH_ARG_{index}": value for index, value in enumerate(args)})
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-EncodedCommand", encoded],
        check=True, capture_output=True, env=env, timeout=180,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout.decode("utf-8", errors="replace").strip()


def find_game(explicit, local, data, select_game=False):
    if explicit:
        path = Path(explicit)
        if path.is_dir():
            old_exe = path / "LT.exe"
            if old_exe.is_file():
                return old_exe
            candidates = sorted(path.glob("*.jar"))
            if len(candidates) == 1:
                return candidates[0]
        return path
    if not select_game:
        config = data / "game-path.txt"
        try:
            selected = Path(config.read_text(encoding="utf-8").strip())
            if selected.is_file():
                return selected
        except OSError:
            pass
        candidates = sorted((local / "Games").glob("LilithsThrone-*/*/LT.exe"))
        if len(candidates) == 1:
            return candidates[0]
    selected = powershell("""
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.OpenFileDialog
        $dialog.Title = "Select the extracted Lilith's Throne game"
        $dialog.Filter = "Lilith's Throne (*.exe;*.jar)|*.exe;*.jar"
        if ($dialog.ShowDialog() -eq [Windows.Forms.DialogResult]::OK) { $dialog.FileName }
    """)
    return Path(selected) if selected else None


def validate_game(game):
    game_type = GAME_TYPES.get(game.suffix.lower())
    if not game_type or not game.is_file():
        raise ValueError("Choose the original Lilith's Throne EXE or JAR.")
    try:
        with ZipFile(game) as classes:
            classes.getinfo("com/lilithsthrone/main/Main.class")
    except (BadZipFile, KeyError) as error:
        raise ValueError("The selected file does not contain Lilith's Throne's Java entry point.") from error
    if not (game.parent / "res").is_dir():
        raise ValueError("Extract the complete game archive, including its res folder.")
    return game_type


def bundled_java_homes(game):
    for home in sorted(game.parent.iterdir()):
        if home.is_dir() and home.name.lower().startswith(("jre", "jdk", "runtime")):
            yield home


def java_command(game, game_type, executable=None):
    if executable:
        candidates = [Path(executable).resolve()]
    else:
        homes = list(bundled_java_homes(game))
        if java_home := os.environ.get("JAVA_HOME"):
            homes.append(Path(java_home))
        candidates = [home / "bin" / "java.exe" for home in homes]
        if system_java := shutil.which("java.exe"):
            candidates.append(Path(system_java))
    classpath = os.pathsep.join((str(HERE / "lilith-bridge.jar"), str(game)))
    errors = []
    for java in dict.fromkeys(candidates):
        if not java.is_file():
            continue
        base = [str(java), f"-Dbuild.type={game_type}", "-Dprism.order=sw", "-XX:TieredStopAtLevel=1"]
        commands = [base]
        if javafx_home := os.environ.get("JAVAFX_HOME"):
            module_path = Path(javafx_home).resolve()
            if (module_path / "lib").is_dir():
                module_path /= "lib"
            commands.append(base + ["--module-path", str(module_path), "--add-modules",
                                    "javafx.controls,javafx.fxml,javafx.web,javafx.swing,javafx.media"])
        for command in commands:
            command += ["-cp", classpath, "lilith.Launch"]
            try:
                result = subprocess.run(command + ["--check-compatibility"], cwd=game.parent,
                                        capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
            except (OSError, subprocess.TimeoutExpired) as error:
                errors.append(str(error))
                continue
            if result.returncode == 0 and result.stdout.strip() == b"LILITH_BRIDGE_COMPATIBLE":
                windowless = java.with_name("javaw.exe")
                if windowless.is_file():
                    command[0] = str(windowless)
                return command
            message = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
            if message:
                errors.append(message[0])
    details = f"\n{errors[-1]}" if errors else ""
    raise ValueError("A compatible Java runtime with JavaFX is required. Set JAVA_HOME to its location "
                     "(and JAVAFX_HOME if JavaFX is separate), or use the game's bundled Java." + details)


def start_browser(url, profile):
    candidates = (
        ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
        ("ProgramFiles", "Microsoft/Edge/Application/msedge.exe"),
        ("LOCALAPPDATA", "Microsoft/Edge/Application/msedge.exe"),
        ("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
        ("ProgramFiles(x86)", "Google/Chrome/Application/chrome.exe"),
        ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe"),
    )
    for variable, relative in candidates:
        root = os.environ.get(variable)
        browser = Path(root) / relative if root else None
        if browser and browser.is_file():
            command = [str(browser), f"--user-data-dir={profile}", "--no-first-run",
                       "--disable-background-mode", "--disable-sync", "--disable-background-timer-throttling",
                       "--disable-renderer-backgrounding"]
            command.extend(("--headless=new", "--disable-gpu", "--window-size=1450,5000", url))
            return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raise ValueError("Microsoft Edge or Google Chrome is required for the translator engine.")


def stop_browser(browser, mirror):
    if browser.poll() is not None:
        return
    mirror.request_browser_close()
    try:
        browser.wait(timeout=3)
    except subprocess.TimeoutExpired:
        browser.terminate()
        browser.wait(timeout=5)


def launch(game, command, server, data):
    already_open = powershell(r"""
        $path = $env:LILITH_ARG_0
        $name = [IO.Path]::GetFileName($path)
        $gameArgument = '(?:^|[;"\s])' + [regex]::Escape($path) + '(?=$|[;"\s])'
        Get-CimInstance Win32_Process | Where-Object {
            $_.ExecutablePath -eq $path -or
            ($_.Name -in @('java.exe','javaw.exe') -and $_.CommandLine -and
              ($_.CommandLine -match $gameArgument -or
               $_.CommandLine -match ('(?i)\s-jar\s+"?' + [regex]::Escape($name) + '(?=$|["\s])')))
        } |
            ForEach-Object { $_.ProcessId }
    """, str(game))
    if already_open:
        raise ValueError("Close the current Lilith's Throne window before launching the translator.")
    env = os.environ.copy()
    env["LILITH_BRIDGE_TOKEN"] = server.game_token
    browser = start_browser(f"{ORIGIN}/engine#{server.auth_token}", data / "engine-profile")
    try:
        process = subprocess.Popen(command, cwd=game.parent, env=env,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        result = process.wait()
        if result:
            raise ValueError(f"Lilith’s Throne exited with Windows status {result}.")
        return result
    finally:
        stop_browser(browser, server.mirror)


def main():
    parser = argparse.ArgumentParser(description="Lilith's Throne Translator")
    parser.add_argument("game", nargs="?", help="Path to the original Lilith's Throne EXE or JAR")
    parser.add_argument("--java", type=Path, help="Path to java.exe for a JavaFX-enabled runtime")
    parser.add_argument("--select-game", action="store_true", help="Select a different game file")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise ValueError("Run this launcher in Windows.")
    local = Path(os.environ["LOCALAPPDATA"])
    data = local / "VN Revival" / "Liliths Throne Translator"
    data.mkdir(parents=True, exist_ok=True)
    game = find_game(args.game, local, data, args.select_game)
    if game is None:
        return 0
    game = game.resolve(strict=True)
    command = java_command(game, validate_game(game), args.java)
    service = TranslationService(data, credential_id="liliths-throne")
    with server_for(PORT, service, HERE / "web") as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            (data / "game-path.txt").write_text(str(game), encoding="utf-8")
            return launch(game, command, server, data)
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, str(error), "Lilith’s Throne Translator", 0x10)
        else:
            print(error, file=sys.stderr)
        raise SystemExit(1)
