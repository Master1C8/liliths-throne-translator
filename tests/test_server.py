import json
import os
import subprocess
import tempfile
import threading
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile

from server import BridgeError, Mirror, TranslationService, find_game, java_command, parse_views, server_for, validate_game

PREFIX = "main-11111111-1111-1111-1111-111111111111:"
GROUP = PREFIX + "1"
NODE = PREFIX + "2"


def scene(node=NODE, source="Open the door."):
    return {"views": [{"role": "main", "groups": [
        {"id": GROUP, "kind": "story", "parts": [[node, source]]}
    ]}]}


class LauncherTests(unittest.TestCase):
    def test_old_exe_and_renamed_jar_are_identified_by_the_game_entry_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "res").mkdir()
            exe = root / "LT.exe"
            exe.write_bytes(b"MZ" + bytes(62))
            jar = root / "Lilith-updated.jar"
            for file, kind in ((exe, "exe64"), (jar, "jar")):
                with ZipFile(file, "a") as archive:
                    archive.writestr("com/lilithsthrone/main/Main.class", b"test class")
                self.assertEqual(validate_game(file), kind)
            self.assertEqual(find_game(root, root, root), exe)
            (root / "game-path.txt").write_text(str(exe))
            self.assertEqual(find_game(None, root, root), exe)
            with patch("server.powershell", return_value=str(jar)):
                self.assertEqual(find_game(None, root, root, select_game=True), jar)
            other = root / "other.jar"
            with ZipFile(other, "w") as archive:
                archive.writestr("NotLilith.class", b"test class")
            with self.assertRaisesRegex(ValueError, "Java entry point"):
                validate_game(other)

    def test_jar_tries_a_separate_javafx_sdk_only_when_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            java = root / "java.exe"
            java.touch()
            javaw = root / "javaw.exe"
            javaw.touch()
            javafx = root / "javafx" / "lib"
            javafx.mkdir(parents=True)
            game = root / "Lilith.jar"
            no_fx = subprocess.CompletedProcess([], 1, b"", b"JavaFX is not present")
            compatible = subprocess.CompletedProcess([], 0, b"LILITH_BRIDGE_COMPATIBLE\n", b"")
            with patch.dict(os.environ, {"JAVAFX_HOME": str(javafx.parent)}), \
                    patch("server.subprocess.CREATE_NO_WINDOW", 0, create=True), \
                    patch("server.subprocess.run", side_effect=[no_fx, compatible]) as run:
                command = java_command(game, "jar", java)
            self.assertEqual(command[0], str(javaw.resolve()))
            self.assertIn("-Dbuild.type=jar", command)
            self.assertIn(str(javafx.resolve()), command)
            self.assertNotIn("--module-path", run.call_args_list[0].args[0])
            self.assertEqual(run.call_args.args[0][-1], "--check-compatibility")


class MirrorTests(unittest.TestCase):
    def test_game_version_comes_from_the_current_bridge_session(self):
        mirror = Mirror()
        mirror.exchange(scene() | {"game_version": "0.5.0-test"})
        self.assertEqual(mirror.read()["game_version"], "0.5.0-test")
        mirror.exchange(scene() | {"game_version": "invalid value"})
        self.assertEqual(mirror.read()["game_version"], "")
    def test_only_current_node_ids_receive_translations(self):
        mirror = Mirror()
        self.assertEqual(mirror.exchange(scene())[0], {})
        mirror.patch({"text": {NODE: "Откройте дверь.", PREFIX + "99": "Unseen"}})
        self.assertEqual(mirror.exchange(scene())[0], {NODE: "Откройте дверь."})
        next_scene = scene(PREFIX + "3", "Open the window.")
        self.assertEqual(mirror.exchange(next_scene)[0], {})
        self.assertTrue(mirror.read()["ready"])
        mirror.patch({"text": {NODE: "Stale response"}})
        self.assertEqual(mirror.exchange(next_scene)[0], {})

    def test_shortcut_is_visible_but_cannot_receive_a_patch(self):
        mirror = Mirror()
        shortcut = PREFIX + "3"
        payload = scene()
        group = payload["views"][0]["groups"][0]
        group["kind"] = "control"
        group["parts"].insert(0, [shortcut, "Shift + 1", "shortcut"])
        mirror.exchange(payload)
        self.assertEqual(mirror.read()["views"], payload["views"])
        mirror.patch({"text": {shortcut: "Сдвиг + 1", NODE: "Откройте дверь."}})
        self.assertEqual(mirror.exchange(payload)[0], {NODE: "Откройте дверь."})

    def test_native_language_change_drops_previous_browser_output(self):
        mirror = Mirror()
        mirror.exchange(scene())
        mirror.patch({"text": {NODE: "Traducción anterior"}, "language": "es", "revision": 0})
        translations, headers = mirror.exchange(scene())
        self.assertEqual(translations, {NODE: "Traducción anterior"})
        self.assertEqual(headers["X-Lilith-Language"], "es")
        translations, headers = mirror.exchange(scene() | {"language": "ru"})
        self.assertEqual(translations, {})
        self.assertEqual(mirror.read()["language"], "ru")
        self.assertEqual(headers["X-Lilith-Language"], "ru")
        mirror.patch({"text": {NODE: "Stale"}, "language": "es", "revision": 0})
        mirror.patch({"text": {NODE: "Wrong language"}, "language": "es", "revision": 1})
        self.assertEqual(mirror.exchange(scene())[0], {})
        mirror.patch({"text": {NODE: "Новый перевод"}, "language": "ru", "revision": 1})
        translations, headers = mirror.exchange(scene())
        self.assertEqual(translations, {NODE: "Новый перевод"})
        self.assertIsNone(mirror.read()["language"])
        self.assertEqual(headers["X-Lilith-Language"], "ru")

    def test_native_actions_are_acknowledged_without_changing_language(self):
        mirror = Mirror()
        mirror.exchange(scene())
        mirror.patch({"text": {NODE: "Перевод"}, "language": "ru"})
        source_action = {"sequence": 1, "name": "original"}
        self.assertEqual(mirror.exchange(scene() | {"action": source_action})[0], {})
        mirror.exchange(scene() | {"action": source_action})
        self.assertEqual(mirror.read()["actions"], [source_action])
        mirror.patch({"text": {NODE: "Перевод"}, "revision": 1, "acknowledged": 1,
                      "language": "ru", "mode": "source", "auto": False})
        translations, headers = mirror.exchange(scene())
        self.assertEqual(translations, {})
        self.assertEqual(mirror.read()["actions"], [])
        self.assertEqual(headers["X-Lilith-Language"], "ru")
        self.assertEqual(headers["X-Lilith-Mode"], "source")
        self.assertEqual(headers["X-Lilith-Auto"], "false")

    def test_embedded_settings_exchange_only_while_drawer_is_open(self):
        mirror = Mirror()
        with patch("server.time.monotonic", return_value=10):
            with self.assertRaisesRegex(ValueError, "session is unavailable"):
                mirror.embedded_event({"target": 3, "action": "click"})
            self.assertEqual(mirror.read_embedded(), {"html": "", "notice": None})
            self.assertTrue(mirror.read()["embedded"])
            mirror.embedded_event({"target": 3, "action": "change", "value": "example"})
            result = mirror.publish_embedded({"html": "<button>Example</button>"})
            self.assertEqual(result["events"][0]["value"], "example")
            self.assertEqual(mirror.publish_embedded({"html": "<button>Example</button>"}), {"events": []})
            self.assertEqual(mirror.read_embedded()["html"], "<button>Example</button>")
        with patch("server.time.monotonic", return_value=16):
            self.assertFalse(mirror.read()["embedded"])
            self.assertEqual(mirror.publish_embedded({"html": "Ignored"}), {"events": []})

    def test_expired_panel_restores_original(self):
        mirror = Mirror()
        with patch("server.time.monotonic", return_value=10):
            mirror.exchange(scene())
            mirror.patch({"text": {NODE: "Translation"}})
            self.assertEqual(mirror.exchange(scene())[0], {NODE: "Translation"})
        with patch("server.time.monotonic", return_value=16):
            self.assertFalse(mirror.read()["ready"])
            self.assertEqual(mirror.read()["views"], [])
            self.assertEqual(mirror.exchange(scene())[0], {})

    def test_reject_duplicate_and_malformed_views(self):
        duplicate = scene()
        duplicate["views"][0]["groups"][0]["parts"].append([NODE, "Duplicate"])
        with self.assertRaisesRegex(ValueError, "Invalid text part"):
            parse_views(duplicate)
        self.assertEqual(parse_views(scene())[1], {NODE})

    def test_astra_model_is_blocked_before_inherited_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            service = TranslationService(Path(folder))
            with patch("server.LocalServiceBridge.openai_translate", return_value={}) as parent:
                with self.assertRaises(BridgeError) as blocked:
                    service.openai_translate("ru", "Russian", "Synthetic", "provider/GPT-6-ASTRA")
                self.assertEqual(blocked.exception.code, "unsupported_model")
                parent.assert_not_called()
                service.openai_translate("ru", "Russian", "Synthetic", "gpt-6.2-sol")
                parent.assert_called_once()


class GlossaryTests(unittest.TestCase):
    def test_vnrevival_glossary_preserves_language_and_region_codes(self):
        glossary = {"total": 1, "entries": [{
            "id": "museum", "term": "Museum", "translation": {"term": "Museo"},
        }]}
        with tempfile.TemporaryDirectory() as folder:
            service = TranslationService(Path(folder))
            for locale in ("es", "pt-BR", "zh-TW", "es-419"):
                with self.subTest(locale=locale), patch("local_service.open_url") as request:
                    request.return_value = BytesIO(json.dumps(glossary).encode())
                    result = service.site_translation_config("liliths-throne", locale)
                    request.assert_called_once()
                    url = urlsplit(request.call_args.args[0].full_url)
                    self.assertEqual(url.path, "/games/liliths-throne/glossary")
                    self.assertEqual(parse_qs(url.query)["locale"], [locale])
                    self.assertEqual(result["glossary"], "Museum = Museo")
            with patch("local_service.open_url") as request:
                with self.assertRaisesRegex(BridgeError, "VN Revival locale is invalid"):
                    service.site_translation_config("liliths-throne", "es-41")
                request.assert_not_called()


class EndpointTests(unittest.TestCase):
    def test_separate_tokens_and_rebinding_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            service = TranslationService(root / "data")
            with server_for(0, service, root) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                origin = "http://127.0.0.1:" + str(server.server_address[1])

                def request(route, token, data=None, **headers):
                    headers["X-VNRevival-Token"] = token
                    body = json.dumps(data).encode() if data is not None else None
                    with urlopen(Request(origin + route, body, headers), timeout=5) as response:
                        return json.load(response)

                try:
                    for route, token, payload in (
                        ("/lilith/game", server.auth_token, scene()),
                        ("/lilith/state", server.game_token, None),
                        ("/lilith/patch", server.game_token, {"text": {}}),
                        ("/lilith/embedded", server.auth_token, None),
                        ("/lilith/embedded-event", server.auth_token, {"target": 1, "action": "click"}),
                        ("/lilith/panel-sync", server.game_token, {"html": ""}),
                    ):
                        with self.subTest(route=route), self.assertRaises(HTTPError) as error:
                            request(route, token, payload)
                        self.assertEqual(error.exception.code, 401)
                        error.exception.close()
                    with self.assertRaises(HTTPError) as error:
                        request("/lilith/state", server.auth_token, Origin="https://untrusted.invalid")
                    self.assertEqual(error.exception.code, 403)
                    error.exception.close()
                    with self.assertRaises(HTTPError) as error:
                        request("/lilith/state", server.auth_token, Host="untrusted.invalid")
                    self.assertEqual(error.exception.code, 403)
                    error.exception.close()
                    self.assertEqual(request("/lilith/game", server.game_token, scene()), {})
                    self.assertEqual(request("/lilith/state", server.auth_token)["views"], scene()["views"])
                    request("/lilith/patch", server.auth_token, {"text": {NODE: "Translated"}})
                    self.assertEqual(request("/lilith/game", server.game_token, scene()), {NODE: "Translated"})
                finally:
                    server.shutdown()
                    worker.join(timeout=5)
