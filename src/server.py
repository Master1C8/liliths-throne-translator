"""Windows game launcher and authenticated loopback bridge for the CoC2 runtime."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import ctypes
from pathlib import Path

from local_service import (
    BridgeError,
    LocalServiceBridge,
    LocalServiceHTTPServer,
    LocalServiceRequestHandler,
)

PORT = 39767
ORIGIN = f"http://127.0.0.1:{PORT}"
GAME_HASH = "08e5cdf0faffdfce57a24ebc67042ec84c217dc2e8d0ee09fafb32a368934ca0"
INSTALL_FOLDER = "Lilith's Throne (exe version)"
MAX_BODY = 2 * 1024 * 1024
PANEL_LEASE = 5.0
GAME_LEASE = 5.0
ROLES = frozenset({"main", "attributes", "right", "left-buttons", "right-buttons", "tooltip"})
KINDS = frozenset({"story", "ui", "control", "tooltip"})
IDENTIFIER = re.compile(r"[a-z-]{1,16}-[a-f0-9-]{36}:[1-9][0-9]{0,9}")
HERE = Path(__file__).resolve().parent
LANGUAGE_CODE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?")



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
        self.ids: set[str] = set()
        self.desired: dict[str, str] = {}
        self.game_seen = 0.0
        self.panel_seen = 0.0
        self.language = "en"
        self.requested_language: str | None = None
        self.revision = 0

    def exchange(self, payload: dict) -> dict:
        views, ids = parse_views(payload)
        language = payload.get("language")
        if language is not None and (not isinstance(language, str) or not LANGUAGE_CODE.fullmatch(language)):
            raise ValueError("Invalid target language")
        with self.lock:
            if language is not None and language != (self.requested_language or self.language):
                self.requested_language = language
                self.revision += 1
                self.desired.clear()
            self.views = views
            self.ids = ids
            self.game_seen = time.monotonic()
            if self.game_seen - self.panel_seen > PANEL_LEASE:
                self.desired.clear()
            self.desired = {key: value for key, value in self.desired.items() if key in ids}
            return self.desired.copy()

    def game_status(self) -> dict[str, str]:
        with self.lock:
            return {
                "X-Lilith-Language": self.requested_language or self.language,
                "X-Lilith-Connected": str(time.monotonic() - self.panel_seen <= PANEL_LEASE).lower(),
            }

    def read(self) -> dict:
        with self.lock:
            live = time.monotonic() - self.game_seen <= GAME_LEASE
            return {
                "views": self.views if live else [],
                "ready": live and bool(self.views),
                "language": self.requested_language,
                "revision": self.revision,
            }

    def patch(self, payload: dict) -> None:
        text = payload.get("text")
        if not isinstance(text, dict) or len(text) > 7200:
            raise ValueError("Invalid translation map")
        if any(not isinstance(value, str) or len(value) > 16000 for value in text.values()):
            raise ValueError("Invalid translation value")
        revision = payload.get("revision", 0)
        language = payload.get("language")
        if type(revision) is not int or (language is not None and (
                not isinstance(language, str) or not LANGUAGE_CODE.fullmatch(language))):
            raise ValueError("Invalid panel settings")
        with self.lock:
            self.panel_seen = time.monotonic()
            if revision != self.revision or (self.requested_language is not None and language != self.requested_language):
                return
            if language is not None:
                self.language = language
                self.requested_language = None
            self.desired = {key: value for key, value in text.items() if key in self.ids}


class TranslationService(LocalServiceBridge):
    def openai_translate(self, target, target_name, text, model, *args, **kwargs):
        if isinstance(model, str) and "astra" in model.casefold():
            raise BridgeError("unsupported_model", "Astra models are disabled for this mod.", 400)
        return super().openai_translate(target, target_name, text, model, *args, **kwargs)


class PanelHandler(LocalServiceRequestHandler):
    assets = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/engine": ("index.html", "text/html; charset=utf-8"),
        "/settings": ("index.html", "text/html; charset=utf-8"),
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
        if not re.fullmatch(r"[0-9]{1,7}", length) or not 0 < int(length) <= MAX_BODY:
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
        if self.path == "/lilith/state":
            try:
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
        if self.path not in ("/lilith/game", "/lilith/patch"):
            super().do_POST()
            return
        try:
            if self.path == "/lilith/game":
                self._check_token(self.server.game_token)
                translations = self.server.mirror.exchange(self._read_mirror())
                self._json(200, translations, self.server.mirror.game_status())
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


def find_game(explicit, local, data):
    if explicit:
        path = Path(explicit)
        return path / "LT.exe" if path.is_dir() else path
    config = data / "game-path.txt"
    try:
        selected = Path(config.read_text(encoding="utf-8").strip())
        if selected.is_file():
            return selected
    except OSError:
        pass
    known = local / "Games" / "LilithsThrone-0.4.11.9" / INSTALL_FOLDER / "LT.exe"
    if known.is_file():
        return known
    selected = powershell("""
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.OpenFileDialog
        $dialog.Title = "Select Lilith's Throne v0.4.11.9"
        $dialog.Filter = "Lilith's Throne (LT.exe)|LT.exe"
        if ($dialog.ShowDialog() -eq [Windows.Forms.DialogResult]::OK) { $dialog.FileName }
    """)
    return Path(selected) if selected else None


def validate_game(game):
    if not game.is_file() or game.name.casefold() != "lt.exe":
        raise ValueError("Choose LT.exe from Lilith's Throne v0.4.11.9.")
    with game.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != GAME_HASH:
            raise ValueError("This mod supports the original v0.4.11.9 Windows EXE build.")
    java = game.parent / "jre1.8.0_172" / "bin" / "javaw.exe"
    if not java.is_file() or not (game.parent / "res").is_dir():
        raise ValueError("Extract the complete game archive, including Java and res, before launching.")
    return java


def start_browser(url, profile, show_settings):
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
                       "--disable-background-mode", "--disable-sync"]
            if show_settings:
                command.append(f"--app={url}")
            else:
                command.extend(("--headless=new", "--disable-gpu", "--window-size=1450,5000", url))
            return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raise ValueError("Microsoft Edge or Google Chrome is required for the translator engine.")


def launch(game, java, server, data, show_settings=False):
    already_open = powershell(r"""
        $path = $env:LILITH_ARG_0
        $root = [IO.Path]::GetDirectoryName($path)
        Get-CimInstance Win32_Process -Filter "Name='LT.exe' OR Name='java.exe' OR Name='javaw.exe'" |
            Where-Object { $_.ExecutablePath -eq $path -or ($_.ExecutablePath -and
                $_.ExecutablePath.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase) -and
                $_.CommandLine -match '\bLT\.exe\b') } |
            ForEach-Object { $_.ProcessId }
    """, str(game))
    if already_open:
        raise ValueError("Close the current Lilith's Throne window before launching the translator.")
    env = os.environ.copy()
    env["LILITH_BRIDGE_TOKEN"] = server.game_token
    classpath = os.pathsep.join((str(HERE / "lilith-bridge.jar"), str(game)))
    page = "settings" if show_settings else "engine"
    browser = start_browser(f"{ORIGIN}/{page}#{server.auth_token}",
                            data / "engine-profile", show_settings)
    try:
        process = subprocess.Popen(
            [str(java), "-Dbuild.type=exe64", "-Dprism.order=sw", "-XX:TieredStopAtLevel=1",
             "-cp", classpath, "lilith.Launch"],
            cwd=game.parent, env=env,
        )
        result = process.wait()
        if result:
            raise ValueError(f"Lilith’s Throne exited with Windows status {result}.")
        return result
    finally:
        if browser.poll() is None:
            browser.terminate()
            browser.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description="Lilith's Throne Translator")
    parser.add_argument("game", nargs="?", help="Path to the original v0.4.11.9 LT.exe")
    parser.add_argument("--settings", action="store_true", help="Open the optional advanced settings window")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise ValueError("Run this launcher in Windows.")
    local = Path(os.environ["LOCALAPPDATA"])
    data = local / "VN Revival" / "Liliths Throne Translator"
    data.mkdir(parents=True, exist_ok=True)
    game = find_game(args.game, local, data)
    if game is None:
        return 0
    game = game.resolve(strict=True)
    java = validate_game(game)
    service = TranslationService(data, credential_id="liliths-throne")
    with server_for(PORT, service, HERE / "web") as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            (data / "game-path.txt").write_text(str(game), encoding="utf-8")
            return launch(game, java, server, data, args.settings)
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
